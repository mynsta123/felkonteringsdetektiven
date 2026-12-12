"""Steg 2: Fråga JEV om varje kombination (leverantör, konto, förvaltning).

För varje rad i data/kombinationer_top1000.csv ställs två frågor:
  noul : "Är det rimligt att leverantören fakturerar på detta konto?" (sant/falskt)
  score: "Hur misstänkt är en felkontering, 1-5?"
Svaren (inkl. konfidens) cachas och sammanställs i data/resultat.csv.

Användning:
    python src/analysera.py --mock            # utan API-nyckel
    python src/analysera.py --antal 50        # riktiga anrop, första 50
"""
import argparse

import pandas as pd

from jev_client import JevKlient


def fraga_noul(r) -> str:
    return (
        f"Södertälje kommun, förvaltning '{r.forvaltning}', har bokfört fakturor från leverantören "
        f"'{r.leverantor}' på kontot {r.konto_nr} '{r.konto_text}' (totalt {r.totalbelopp:,.0f} kr). "
        f"Är det rimligt att denna leverantör fakturerar under detta konto?"
    )


def fraga_score(r) -> str:
    return (
        f"Leverantör: '{r.leverantor}'. Konto: {r.konto_nr} '{r.konto_text}'. Förvaltning: '{r.forvaltning}'. "
        f"Belopp: {r.totalbelopp:,.0f} kr över {r.antal_fakturor} fakturor. "
        f"Leverantören använder {r.leverantor_antal_konton} olika konton och detta konto står för "
        f"{r.andel_av_leverantor:.0%} av leverantörens belopp. "
        f"Hur sannolikt är det att detta är en felkontering? Svara 1 (inte alls) till 5 (mycket sannolikt)."
    )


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
        n = jev.noul(fraga_noul(r))
        s = jev.score(fraga_score(r))
        rader.append({
            "rimlig": n.varde, "rimlig_konfidens": n.konfidens,
            "misstanke": s.varde, "misstanke_konfidens": s.konfidens,
            "motivering": s.motivering or n.motivering, "kalla": s.kalla,
        })
        if i % 100 == 0:
            print(f"  {i}/{len(df)}")
    ut = pd.concat([df.reset_index(drop=True), pd.DataFrame(rader)], axis=1)
    ut["konfidens"] = ut[["rimlig_konfidens", "misstanke_konfidens"]].min(axis=1)
    ut.to_csv(a.utdata, index=False, encoding="utf-8")
    print(f"Skrev {a.utdata} ({len(ut)} kombinationer)")


if __name__ == "__main__":
    main()
