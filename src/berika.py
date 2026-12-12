"""Steg 2c: Berika leverantörer med verksamhetsbeskrivning och fråga Jev igen.

1. För varje leverantör i fördjupningen (flaggade + osäkra kombinationer)
   letar en LLM med webbsök (via OpenRouter) upp leverantörens hemsida och
   beskriver verksamheten i 1–2 meningar. Cachas i cache/leverantorer.jsonl.
2. SNI-kod läses från data/sni.csv (orgnr;sni;sni_text) om filen finns, t.ex.
   exporterad från SCB:s företagsregister. SCB:s API kräver eget avtal.
3. Jev får samma två frågor som i analysera.py, nu med verksamheten (och SNI)
   i kontexten. Före/efter sparas i data/jamforelse.csv.

Användning:
    python src/berika.py
"""
import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

from aggregera import las_in
from analysera import FRAGOR, kontext
from jev_client import ROT, JevKlient

CACHE = os.path.join(ROT, "cache", "leverantorer.jsonl")
LLM = os.environ.get("BERIKA_MODEL", "anthropic/claude-haiku-5.5")
PROMPT = ("Leverantör till Södertälje kommun: '{namn}', organisationsnummer {orgnr}. Hitta företagets egen "
          "hemsida och beskriv utifrån den vad företaget säljer eller gör. Svara ENDAST med JSON: "
          '{{"hemsida": url eller null, "beskrivning": en till två meningar på svenska, '
          '"kalla": url du byggde beskrivningen på, "saker": true om du är säker på att det är rätt bolag}}')


def las_cache() -> dict:
    if not os.path.exists(CACHE):
        return {}
    return {d["orgnr"]: d for d in map(json.loads, open(CACHE, encoding="utf-8")) if d}


def beskriv(namn: str, orgnr: str) -> dict:
    p = {"model": LLM, "plugins": [{"id": "web", "max_results": 3}],
         "messages": [{"role": "user", "content": PROMPT.format(namn=namn, orgnr=f"{orgnr[:6]}-{orgnr[6:]}")}],
         "response_format": {"type": "json_object"}}
    nyckel = os.environ.get("OPENROUTER_API_KEY", "")
    r = requests.post("https://openrouter.ai/api/v1/chat/completions", json=p, timeout=180,
                      headers={"Authorization": f"Bearer {nyckel}", "X-Title": "Felkonteringsdetektiven"})
    r.raise_for_status()
    j = r.json()
    txt = j["choices"][0]["message"]["content"].strip()
    txt = txt[txt.find("{"): txt.rfind("}") + 1]
    d = json.loads(txt)
    return {"orgnr": orgnr, "namn": namn, "hemsida": d.get("hemsida"), "beskrivning": d.get("beskrivning", ""),
            "kalla": d.get("kalla"), "saker": bool(d.get("saker")), "kostnad": (j.get("usage") or {}).get("cost", 0)}


def kontext_berikad(r, info: dict, sni: dict) -> list:
    st = kontext(r)
    if info and info.get("beskrivning") and info.get("saker"):
        st.insert(2, f"Leverantörens verksamhet enligt dess hemsida ({info.get('hemsida')}): {info['beskrivning']}")
    if sni:
        st.insert(2, f"Leverantörens branschkod (SNI) enligt SCB: {sni['sni']} {sni['sni_text']}")
    return st


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--rad", default="data/raw")
    p.add_argument("--resultat", default="data/resultat.csv")
    p.add_argument("--fordjupning", default="data/fordjupning.json")
    p.add_argument("--sni", default="data/sni.csv")
    p.add_argument("--utdata", default="data/jamforelse.csv")
    a = p.parse_args()

    res = pd.read_csv(a.resultat)
    ids = [int(k) for k in json.load(open(a.fordjupning, encoding="utf-8"))]
    urval = res[res.id.isin(ids)]
    rad = las_in(a.rad)
    orgnr = rad.drop_duplicates("leverantor").set_index("leverantor")["leverantor_id"]

    # 1. Webbeskrivningar
    cache = las_cache()
    att_gora = [(n, str(orgnr.get(n, ""))) for n in urval.leverantor.unique()]
    att_gora = [(n, o) for n, o in att_gora if o and o != "nan" and o not in cache
                and not n.startswith("[Kan inneh")]  # maskerade enskilda firmor slås inte upp
    print(f"Slår upp {len(att_gora)} leverantörer på webben ({len(cache)} redan cachade)")

    def jobb(x):
        try:
            return beskriv(*x)
        except Exception as e:  # noqa: BLE001
            print(f"  misslyckades: {x[0]}: {e}")
            return None

    with ThreadPoolExecutor(6) as ex, open(CACHE, "a", encoding="utf-8") as f:
        for d in ex.map(jobb, att_gora):
            if d:
                f.write(json.dumps(d, ensure_ascii=False) + "\n")
                f.flush()
                cache[d["orgnr"]] = d
    print(f"Webbsök klart, kostnad {sum(d.get('kostnad', 0) for d in cache.values()):.2f} USD totalt")

    # 2. SNI (valfritt)
    sni = {}
    if os.path.exists(a.sni):
        s = pd.read_csv(a.sni, sep=";", dtype=str)
        sni = {r.orgnr: {"sni": r.sni, "sni_text": r.sni_text} for r in s.itertuples()}

    # 3. Fråga Jev igen
    jev = JevKlient()
    rader = []
    for r in urval.itertuples():
        o = str(orgnr.get(r.leverantor, ""))
        info, s = cache.get(o), sni.get(o)
        if not ((info and info.get("saker")) or s):
            continue
        svar = jev.bedom(kontext_berikad(r, info, s), FRAGOR)
        pr = float(svar["rimlig"].get("noul", 0.5))
        sc = svar["misstanke"]
        konf = min(svar["rimlig"].get("confidence", abs(2 * pr - 1)), float(sc.get("confidence", 0)))
        rader.append({"id": r.id, "misstanke_fore": r.misstanke, "misstanke_efter": round(float(sc.get("score", 0)) + 1, 2),
                      "rimlig_fore": r.rimlig_sannolikhet, "rimlig_efter": round(pr, 3),
                      "konfidens_fore": r.konfidens, "konfidens_efter": round(konf, 3)})
    pd.DataFrame(rader).to_csv(a.utdata, index=False)

    lev = {o: {k: d[k] for k in ("hemsida", "beskrivning", "kalla", "saker")} for o, d in cache.items()}
    for o, s in sni.items():
        lev.setdefault(o, {}).update(s)
    json.dump({"orgnr": {n: str(o) for n, o in orgnr.items() if n in set(urval.leverantor)}, "info": lev},
              open("data/leverantorer.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"Skrev {a.utdata} ({len(rader)} kombinationer) och data/leverantorer.json, Jev-kostnad {jev.kostnad:.4f} USD")


if __name__ == "__main__":
    main()
