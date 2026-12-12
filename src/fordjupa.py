"""Steg 2b: Fördjupning av flaggade och osäkra kombinationer.

Jev skriver ingen fritext, så motiveringen byggs av två Choice-frågor:
  orsak        : om det är fel, vilken typ av fel det troligen är
  battre_konto : vilket av leverantörens andra konton som passar bäst
Svaren sätts ihop till en mening per kombination. Dessutom hämtas de
underliggande fakturaraderna (verifikation, faktura, datum, belopp) så att
granskaren kan gå ner på radnivå.

Resultat: data/fordjupning.json (läses av rapport.py).

Användning:
    python src/fordjupa.py            # riktiga anrop (cachas)
    python src/fordjupa.py --mock
"""
import argparse
import json

import pandas as pd

from aggregera import las_in
from analysera import kontext
from jev_client import JevKlient

ORSAKER = {
    "bransch": "Leverantörens verksamhet passar inte med vad kontot avser.",
    "investering_drift": "Gränsen mellan investering och driftkostnad verkar fel: kontot är en investering men inköpet ser ut som drift, eller tvärtom.",
    "narliggande": "Kostnaden är rätt sorts kostnad, men ett närliggande konto med en mer exakt beskrivning hade passat bättre.",
    "intern": "Kontot är avsett för interna eller personalrelaterade kostnader (t.ex. representation, avgångsvederlag) och passar dåligt för denna leverantör.",
}
ORSAK_TEXT = {
    "bransch": "leverantörens verksamhet inte passar kontot",
    "investering_drift": "investering och drift verkar sammanblandade",
    "narliggande": "ett närliggande, mer exakt konto hade passat bättre",
    "intern": "kontot är avsett för interna kostnader, inte för en extern leverantör som denna",
}
MAX_RADER = 100  # fakturarader per kombination i rapporten


def valj_kombinationer(res: pd.DataFrame, antal_osakra: int) -> pd.DataFrame:
    flaggade = (res["misstanke"] >= 3) | (res["rimlig"].astype(str).str.lower() != "true")
    osakra = res.sort_values("konfidens").head(antal_osakra).index
    return res[flaggade | res.index.isin(osakra)]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--rad", default="data/raw")
    p.add_argument("--resultat", default="data/resultat.csv")
    p.add_argument("--utdata", default="data/fordjupning.json")
    p.add_argument("--osakra", type=int, default=25)
    p.add_argument("--mock", action="store_true")
    a = p.parse_args()

    res = pd.read_csv(a.resultat)
    urval = valj_kombinationer(res, a.osakra)
    print(f"Fördjupar {len(urval)} kombinationer")

    rad = las_in(a.rad).drop_duplicates()
    rad["konto_nr"] = rad["konto_nr"].astype(int)
    # Leverantörens konton, störst belopp först
    lev_konton = (rad.groupby(["leverantor", "konto_nr", "konto_text"])["belopp"].sum()
                  .reset_index().sort_values("belopp", ascending=False))
    lev_total = rad.groupby("leverantor")["belopp"].sum()

    jev = JevKlient(mock=a.mock)
    ut = {}
    for r in urval.itertuples():
        konton = lev_konton[lev_konton.leverantor == r.leverantor].head(7)
        alternativ = {f"k{k.konto_nr}": f"konto {k.konto_nr} {k.konto_text}" for k in konton.itertuples()}
        alternativ.setdefault(f"k{r.konto_nr}", f"konto {r.konto_nr} {r.konto_text}")
        fragor = {
            "orsak": {"type": "choice",
                      "instructions": "Anta att detta är en felkontering. Vilken förklaring stämmer då bäst?",
                      "criteria": ORSAKER},
        }
        svar = jev.bedom(kontext(r), fragor)
        # Blind fråga: kontot vi granskar nämns inte, så Jev inte ankras av det.
        blind = [f"Leverantör: {r.leverantor}", f"Förvaltning i Södertälje kommun: {r.forvaltning}",
                 "Vilket konto ska leverantörens fakturor till denna förvaltning normalt bokföras på?"]
        svar.update(jev.bedom(blind, {"battre_konto": {
            "type": "choice",
            "instructions": "Vilket konto passar bäst för leverantörens fakturor till denna förvaltning?",
            "criteria": alternativ}}))
        orsak, orsak_p = _topp(svar["orsak"])
        konto, konto_p = _topp(svar["battre_konto"])

        mening = f"Om konteringen är fel är den troligaste förklaringen att {ORSAK_TEXT.get(orsak, orsak)} ({orsak_p:.0%})."
        if len(alternativ) == 1:
            mening += " Leverantören bokförs bara på detta konto, så det finns inget eget alternativ att jämföra med."
        elif konto and konto != f"k{r.konto_nr}":
            andel = konton.loc[konton.konto_nr == int(konto[1:]), "belopp"].sum() / lev_total[r.leverantor]
            andel_txt = "under 1 %" if andel < 0.01 else f"{andel:.0%}"
            mening += (f" Tillfrågad utan att se nuvarande konto väljer Jev i stället {alternativ[konto]} "
                       f"({konto_p:.0%}); där ligger {andel_txt} av leverantörens belopp.")
        elif konto:
            mening += f" Tillfrågad utan att se nuvarande konto väljer Jev ändå samma konto bland leverantörens {len(alternativ)} vanligaste ({konto_p:.0%})."

        mening = mening.replace("%", " %").replace("  %", " %")
        mask = ((rad.leverantor == r.leverantor) & (rad.konto_nr == r.konto_nr)
                & (rad.forvaltning == r.forvaltning))
        fr = rad.loc[mask, ["verifikationsnummer", "fakturanummer", "datum", "belopp"]]
        fr = fr.sort_values("belopp", ascending=False, key=abs)
        ut[str(r.id)] = {
            "orsak": orsak, "orsak_p": round(orsak_p, 3),
            "forslag": konto, "forslag_text": alternativ.get(konto, ""), "forslag_p": round(konto_p, 3),
            "motivering": mening,
            "rader_totalt": int(len(fr)),
            "rader": [[str(x.verifikationsnummer), str(x.fakturanummer), x.datum, round(x.belopp, 2)]
                      for x in fr.head(MAX_RADER).itertuples()],
        }
    json.dump(ut, open(a.utdata, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"Skrev {a.utdata}, kostnad denna körning {jev.kostnad:.4f} USD")


def _topp(s: dict):
    """Plocka valt alternativ och dess sannolikhet ur ett Choice-svar."""
    p = s.get("probabilities") or {}
    val = s.get("choice") or s.get("selected") or (max(p, key=p.get) if p else None)
    return val, float(p.get(val, s.get("confidence", 0)) if val else 0)


if __name__ == "__main__":
    main()
