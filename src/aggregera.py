"""Steg 1: Läs in leverantörsfakturor, ta bort dubbletter och aggregera.

Läser alla CSV-filer (semikolonseparerade, decimalkomma) i en mapp,
tar bort exakta dubbletter och summerar per kombination av
(leverantör, konto, förvaltning). De N största kombinationerna
(efter totalbelopp) skrivs till data/kombinationer_top1000.csv.

Användning:
    python src/aggregera.py --indata data/raw --topp 1000
"""
import argparse
import glob
import os
import sys

import pandas as pd

NYCKEL = ["leverantor", "konto_nr", "konto_text", "forvaltning"]


def las_in(mapp: str) -> pd.DataFrame:
    filer = sorted(glob.glob(os.path.join(mapp, "*.csv")))
    if not filer:
        sys.exit(f"Hittade inga CSV-filer i {mapp}")
    delar = []
    for f in filer:
        d = pd.read_csv(f, sep=";", dtype=str, encoding="utf-8-sig")
        print(f"  {os.path.basename(f)}: {len(d):,} rader")
        delar.append(d)
    df = pd.concat(delar, ignore_index=True)
    df["belopp"] = df["belopp"].str.replace(",", ".", regex=False).astype(float)
    df["forvaltning"] = df["forvaltning"].str.split().str.join(" ")  # normalisera mellanslag
    return df


def aggregera(df: pd.DataFrame, topp: int) -> pd.DataFrame:
    agg = (
        df.groupby(NYCKEL, dropna=False)
        .agg(
            totalbelopp=("belopp", "sum"),
            antal_rader=("belopp", "size"),
            antal_fakturor=("fakturanummer", "nunique"),
            forsta_datum=("datum", "min"),
            sista_datum=("datum", "max"),
        )
        .reset_index()
    )
    # Hur stor andel av leverantörens totala belopp hamnar på detta konto?
    lev_total = df.groupby("leverantor")["belopp"].sum()
    agg["andel_av_leverantor"] = (agg["totalbelopp"] / agg["leverantor"].map(lev_total)).round(4)
    # Hur många olika konton använder leverantören?
    agg["leverantor_antal_konton"] = agg["leverantor"].map(df.groupby("leverantor")["konto_nr"].nunique())
    agg = agg.sort_values("totalbelopp", ascending=False).head(topp).reset_index(drop=True)
    agg.insert(0, "id", range(1, len(agg) + 1))
    agg["totalbelopp"] = agg["totalbelopp"].round(2)
    return agg


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--indata", default="data/raw", help="mapp med CSV-filer")
    p.add_argument("--utdata", default="data/kombinationer_top1000.csv")
    p.add_argument("--topp", type=int, default=1000)
    p.add_argument("--behall-dubbletter", action="store_true", help="ta inte bort exakta dubbletter")
    a = p.parse_args()

    print("Läser in...")
    df = las_in(a.indata)
    print(f"Totalt {len(df):,} rader, {df['belopp'].sum():,.0f} kr")
    if not a.behall_dubbletter:
        fore = len(df)
        df = df.drop_duplicates()
        print(f"Tog bort {fore - len(df):,} exakta dubbletter -> {len(df):,} rader")
    agg = aggregera(df, a.topp)
    n_komb = df.groupby(NYCKEL).ngroups
    print(f"{n_komb:,} unika kombinationer (leverantör, konto, förvaltning); sparar topp {len(agg)}")
    print(f"Topp {len(agg)} täcker {agg['totalbelopp'].sum() / df['belopp'].sum():.1%} av totalbeloppet")
    os.makedirs(os.path.dirname(a.utdata) or ".", exist_ok=True)
    agg.to_csv(a.utdata, index=False, encoding="utf-8")
    print(f"Skrev {a.utdata}")


if __name__ == "__main__":
    main()
