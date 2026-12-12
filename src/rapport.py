"""Steg 3: Bygg HTML-rapporten docs/index.html (publiceras via GitHub Pages).

Innehåll:
  * Nyckeltal i kronor: sannolikt felkonterat, att granska manuellt, bedömt rimligt.
  * Kalibreringsbild: misstanke mot konfidens för alla 1000 kombinationer.
  * Växling: Jev med bara namnet, eller även leverantörens verksamhet (berika.py).
  * Två listor (högst sannolik felkontering, mest osäkra) där varje rad kan
    fällas ut till Jevs motivering och de underliggande fakturaraderna.
  * "i"-knappar som förklarar varje del.

All data bäddas in i sidan, så den fungerar både på GitHub Pages och som lokal fil.
"""
import argparse
import json
import os
from datetime import date

import pandas as pd

# Gränser för nivåerna (förklaras också i rapportens i-texter)
GRANS_FLAGGA = 3.0        # misstanke från och med detta flaggas
GRANS_SANNOLIK = 3.5      # misstanke för "sannolikt felkonterat"
GRANS_KONFIDENS = 0.25    # under detta: för osäkert, granska manuellt


def niva(df: pd.DataFrame) -> pd.Series:
    orimlig = df["rimlig"].astype(str).str.lower() != "true"
    flaggad = (df["misstanke"] >= GRANS_FLAGGA) | orimlig
    sannolik = flaggad & (df["konfidens"] >= GRANS_KONFIDENS) & ((df["misstanke"] >= GRANS_SANNOLIK) | orimlig)
    return pd.Series(["ok"] * len(df), index=df.index).mask(flaggad, "granska").mask(sannolik, "fel")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--indata", default="data/resultat.csv")
    p.add_argument("--fordjupning", default="data/fordjupning.json")
    p.add_argument("--utdata", default="docs/index.html")
    p.add_argument("--om-datan", dest="om_datan", default="data/om_datan.json")
    p.add_argument("--jamforelse", default="data/jamforelse.csv")
    p.add_argument("--leverantorer", default="data/leverantorer.json")
    a = p.parse_args()

    df = pd.read_csv(a.indata)
    # Källdatan maskerar enskilda firmor med en text vars "å" blivit "?"
    df["leverantor"] = df["leverantor"].str.replace("[Kan inneh?lla personuppgifter]",
                                                    "[Kan innehålla personuppgifter]", regex=False)
    df["niva"] = niva(df)
    df["orimlig"] = df["rimlig"].astype(str).str.lower() != "true"
    df["prio"] = (df["misstanke"] + 2 * df["orimlig"]) * df["konfidens"] * df["totalbelopp"].abs()
    fordj = json.load(open(a.fordjupning, encoding="utf-8")) if os.path.exists(a.fordjupning) else {}


    jamf = pd.read_csv(a.jamforelse).set_index("id") if os.path.exists(a.jamforelse) else pd.DataFrame()
    lev = json.load(open(a.leverantorer, encoding="utf-8")) if os.path.exists(a.leverantorer) else {"orgnr": {}, "info": {}}
    lev["orgnr"] = {k.replace("[Kan inneh?lla", "[Kan innehålla"): v for k, v in lev["orgnr"].items()}

    def efter(i):
        if i not in jamf.index:
            return [None, None, None]
        j = jamf.loc[i]
        return [round(j.misstanke_efter, 2), round(j.konfidens_efter, 3), round(j.rimlig_efter, 3)]

    # [id, lev, konto, text, förv, belopp, fakturor, m, konf, rimlig, p, m2, konf2, p2]
    komb = [[int(r.id), r.leverantor, int(r.konto_nr), r.konto_text, r.forvaltning, round(r.totalbelopp),
             int(r.antal_fakturor), round(r.misstanke, 2), round(r.konfidens, 3), bool(not r.orimlig),
             round(r.rimlig_sannolikhet, 3), *efter(r.id)] for r in df.itertuples()]
    om = json.load(open(a.om_datan, encoding="utf-8")) if os.path.exists(a.om_datan) else None
    data = {"om": om, "komb": komb, "fordj": fordj, "lev": lev,
            "total": float(df.totalbelopp.sum()), "mock": bool((df.get("kalla") == "mock").any()),
            "datum": str(date.today()),
            "granser": [GRANS_FLAGGA, GRANS_SANNOLIK, GRANS_KONFIDENS]}
    json_txt = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    mall = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "rapport_mall.html"), encoding="utf-8").read()
    sida = mall.replace("/*DATA*/", json_txt)
    os.makedirs(os.path.dirname(a.utdata), exist_ok=True)
    open(a.utdata, "w", encoding="utf-8").write(sida)
    print(f"Skrev {a.utdata} ({len(sida) / 1e3:.0f} kB)")


if __name__ == "__main__":
    main()
