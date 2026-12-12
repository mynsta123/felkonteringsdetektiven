"""Steg 3: Bygg HTML-rapporten docs/index.html (publiceras via GitHub Pages).

Två listor:
  * Högst sannolik felkontering: JEV tycker inte att kombinationen är rimlig
    och/eller ger hög misstankepoäng, sorterat på misstanke x belopp.
  * Mest osäkra fall: lägst konfidens, dvs där en människa bör titta.
"""
import argparse
import html
import os
from datetime import date

import pandas as pd

KOLUMNER = [("leverantor", "Leverantör"), ("konto", "Konto"), ("forvaltning", "Förvaltning"),
            ("belopp", "Belopp"), ("misstanke", "Misstanke 1–5"), ("rimlig", "Rimlig?"), ("konfidens", "Konfidens")]


def kr(x: float) -> str:
    return f"{x:,.0f} kr".replace(",", " ")


def tabell(df: pd.DataFrame) -> str:
    head = "".join(f"<th>{t}</th>" for _, t in KOLUMNER)
    body = []
    for r in df.itertuples():
        body.append(
            "<tr>"
            f"<td>{html.escape(r.leverantor)}</td>"
            f"<td>{r.konto_nr} {html.escape(r.konto_text)}</td>"
            f"<td>{html.escape(r.forvaltning)}</td>"
            f"<td class=num>{kr(r.totalbelopp)}</td>"
            f"<td class='num m{round(r.misstanke)}'>{r.misstanke:.1f}</td>"
            f"<td>{'Ja' if str(r.rimlig).lower() == 'true' else '<b>Nej</b>'}</td>"
            f"<td class=num>{r.konfidens:.0%}</td>"
            "</tr>"
        )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--indata", default="data/resultat.csv")
    p.add_argument("--utdata", default="docs/index.html")
    p.add_argument("--antal", type=int, default=25)
    a = p.parse_args()

    df = pd.read_csv(a.indata)
    df["orimlig"] = df["rimlig"].astype(str).str.lower() != "true"
    df["prio"] = (df["misstanke"] + 2 * df["orimlig"]) * df["konfidens"] * df["totalbelopp"].abs()
    misstankta = df[(df["misstanke"] >= 4) | df["orimlig"]].sort_values("prio", ascending=False).head(a.antal)
    osakra = df.sort_values("konfidens").head(a.antal)
    mock = (df.get("kalla") == "mock").any()

    sida = f"""<!DOCTYPE html>
<html lang="sv"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Felkonteringsdetektiven</title>
<style>
body{{font-family:system-ui,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem;color:#1d1d1f}}
h1{{margin-bottom:.2rem}} .sub{{color:#666;margin-top:0}}
.kpi{{display:flex;gap:1rem;margin:1.5rem 0}} .kpi div{{background:#f4f4f6;border-radius:8px;padding:.8rem 1rem;flex:1}}
.kpi b{{display:block;font-size:1.5rem}}
table{{border-collapse:collapse;width:100%;font-size:.9rem;margin-bottom:2rem}}
th,td{{text-align:left;padding:.4rem .5rem;border-bottom:1px solid #e5e5e5}} th{{background:#fafafa}}
.num{{text-align:right;font-variant-numeric:tabular-nums}}
.m5{{background:#f8d0d0}} .m4{{background:#fbe3c8}}
.varning{{background:#fff4ce;padding:.6rem 1rem;border-radius:6px}}
</style></head><body>
<h1>🔎 Felkonteringsdetektiven</h1>
<p class=sub>Leverantörsfakturor Södertälje kommun, analyserade med JEV (Typesafe AI). Genererad {date.today()}.</p>
{"<p class=varning>Obs: rapporten bygger på låtsassvar (mock), inte riktiga JEV-svar.</p>" if mock else ""}
<div class=kpi>
<div><b>{len(df)}</b>analyserade kombinationer</div>
<div><b>{int(df['orimlig'].sum())}</b>bedömda som orimliga</div>
<div><b>{int((df['misstanke'] >= 4).sum())}</b>med misstanke 4–5</div>
<div><b>{kr(df['totalbelopp'].sum())}</b>analyserat belopp</div>
</div>
<h2>Högst sannolik felkontering</h2>
<p>Kombinationer av leverantör, konto och förvaltning som JEV bedömer som orimliga eller misstänkta, viktat med belopp och konfidens.</p>
{tabell(misstankta)}
<h2>Mest osäkra fall</h2>
<p>Här är JEV minst säker. Det är de fall där en ekonom bör titta manuellt.</p>
{tabell(osakra)}
</body></html>"""
    os.makedirs(os.path.dirname(a.utdata), exist_ok=True)
    open(a.utdata, "w", encoding="utf-8").write(sida)
    print(f"Skrev {a.utdata}")


if __name__ == "__main__":
    main()
