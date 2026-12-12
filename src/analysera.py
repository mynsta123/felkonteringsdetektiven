"""Steg 2: Fråga JEV om varje kombination (leverantör, konto, förvaltning).

För varje rad i data/kombinationer_top1000.csv ställs två frågor i ett anrop:
  noul : "Är det rimligt att leverantören fakturerar på detta konto?" (sannolikhet)
  score: "Hur sannolik är en felkontering?" (5 nivåer, visas som 1-5)
Svaren (inkl. konfidens) cachas och sammanställs i data/resultat.csv.

Användning:
    python src/analysera.py --mock            # utan API-nyckel
    python src/analysera.py --antal 50        # riktiga anrop, första 50
"""
import argparse

import pandas as pd

from jev_client import JevKlient


SCORE_KRITERIER = [
    "Helt normal kontering: leverantörens verksamhet passar kontot väl",
    "Troligen korrekt, men kontot är lite ovanligt för leverantören",
    "Osäkert: kan vara rätt eller fel konto",
    "Troligen felkonterat: kontot passar dåligt för leverantören",
    "Nästan säkert felkonterat: kontot passar inte alls för leverantören",
]


def kontext(r) -> list:
    return [
        "Leverantörsfakturor i Södertälje kommun, aggregerat 2023-01 till 2026-09.",
        f"Leverantör: {r.leverantor}",
        f"Konto: {r.konto_nr} {r.konto_text}",
        f"Förvaltning: {r.forvaltning}",
        f"Totalbelopp: {r.totalbelopp:,.0f} kr över {r.antal_fakturor} fakturor",
        f"Leverantören bokförs på {r.leverantor_antal_konton} olika konton; detta konto står för "
        f"{r.andel_av_leverantor:.0%} av leverantörens totala belopp.",
    ]


FRAGOR = {
    "rimlig": {
        "type": "noul",
        "instructions": "Är det rimligt att denna leverantör fakturerar under detta konto?",
        "criteria": {
            "true": "Leverantörens verksamhet passar ihop med kontots innebörd för denna förvaltning.",
            "false": "Leverantörens verksamhet passar inte med kontot; fakturan borde troligen bokförts på ett annat konto.",
        },
    },
    "misstanke": {
        "type": "score",
        "instructions": "Hur sannolikt är det att detta är en felkontering?",
        "criteria": SCORE_KRITERIER,
    },
}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--indata", default="data/kombinationer_top1000.csv")
    p.add_argument("--utdata", default="data/resultat.csv")
    p.add_argument("--antal", type=int, default=None, help="begränsa antal kombinationer")
    p.add_argument("--mock", action="store_true", help="låtsassvar istället för JEV")
    a = p.parse_args()

    df = pd.read_csv(a.indata)
    if a.antal:
        df = df.head(a.antal)
    jev = JevKlient(mock=a.mock)
    rader = []
    for i, r in enumerate(df.itertuples(), 1):
        svar = jev.bedom(kontext(r), FRAGOR)
        p = float(svar["rimlig"].get("noul", 0.5))
        sc = svar["misstanke"]
        rader.append({
            "rimlig_sannolikhet": round(p, 3),
            "rimlig": p >= 0.5,
            # noul ger ingen egen konfidens alltid; avstånd från 50/50 används då
            "rimlig_konfidens": round(svar["rimlig"].get("confidence", abs(2 * p - 1)), 3),
            "misstanke": round(float(sc.get("score", 0)) + 1, 2),  # skala 0-4 -> 1-5
            "misstanke_konfidens": round(float(sc.get("confidence", 0)), 3),
            "kalla": svar.get("_kalla"),
        })
        if i % 50 == 0:
            print(f"  {i}/{len(df)}  (kostnad hittills {jev.kostnad:.4f} USD)")
    ut = pd.concat([df.reset_index(drop=True), pd.DataFrame(rader)], axis=1)
    ut["konfidens"] = ut[["rimlig_konfidens", "misstanke_konfidens"]].min(axis=1)
    ut.to_csv(a.utdata, index=False, encoding="utf-8")
    print(f"Skrev {a.utdata} ({len(ut)} kombinationer), kostnad denna körning {jev.kostnad:.4f} USD")


if __name__ == "__main__":
    main()
