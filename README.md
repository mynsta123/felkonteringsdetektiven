# 🔎 Felkonteringsdetektiven

Ett hack (2 h) som visar hur **JEV** från Typesafe AI kan hitta troliga **felkonteringar** i leverantörsfakturor.

Underlag: Södertälje kommuns leverantörsutbetalningar 2023-01 till 2026-09 (~630 000 fakturarader).

**Slidedeck för business controllers:** [slides/felkonteringsdetektiven.pdf](slides/felkonteringsdetektiven.pdf) (även som [HTML](slides/felkonteringsdetektiven.html)).

## Idé

En faktura från en städfirma bokförd som *Datorer och IT-utrustning* ser konstig ut. En människa ser det direkt, men inte i 630 000 rader. Vi låter JEV göra bedömningen per kombination av **leverantör × konto × förvaltning**:

1. **Aggregera** – ta bort dubbletter, summera per kombination och välj de 1 000 största (≈ 92 % av beloppet).
2. **Fråga JEV** – två frågor per kombination:
   - *noul* (sant/falskt): "Är det rimligt att denna leverantör fakturerar under detta konto?"
   - *score* (1–5): "Hur sannolikt är det att detta är en felkontering?"
   Alla svar sparas med **konfidens** i `cache/jev_svar.jsonl`.
3. **Rapport** – `docs/index.html` med två listor:
   - **Högst sannolik felkontering** (orimlig/hög poäng, viktat med belopp och konfidens)
   - **Mest osäkra fall** (låg konfidens – här ska en människa titta)

## Kom igång

```bash
pip install -r requirements.txt
mkdir -p data/raw && cp /sökväg/till/Sodertalje_lev_*.csv data/raw/   # rådata committas inte
python src/aggregera.py                 # -> data/kombinationer_top1000.csv
cp .env.example .env                    # fyll i OPENROUTER_API_KEY
python src/analysera.py --antal 50      # eller --mock för låtsassvar utan nyckel
python src/fordjupa.py                  # motivering + fakturarader för flaggade (kräver data/raw)
python src/berika.py                    # verksamhet från hemsida (+ ev. SNI i data/sni.csv), frågar Jev igen
python src/rapport.py                   # -> docs/index.html
```

## Struktur

| Fil | Vad |
|---|---|
| `src/aggregera.py` | Läser CSV (semikolon, decimalkomma), tar bort dubbletter, aggregerar |
| `src/jev_client.py` | JEV-klient med cache. Anropar JEV via OpenRouter, nyckel från `OPENROUTER_API_KEY`, committas aldrig |
| `src/analysera.py` | Ställer noul- och score-frågorna, skriver `data/resultat.csv` |
| `src/fordjupa.py` | Två Choice-frågor (feltyp, bästa konto utan att se nuvarande) och fakturarader för flaggade och osäkra kombinationer, skriver `data/fordjupning.json` |
| `src/berika.py` | Hämtar leverantörens verksamhet från hemsidan (LLM med webbsök via OpenRouter), frågar Jev igen och skriver `data/jamforelse.csv` och `data/leverantorer.json` |
| `src/rapport.py` + `src/rapport_mall.html` | Bygger HTML-rapporten för GitHub Pages (nyckeltal i kronor, diagram, fakturavy, i-knappar) |
| `DEMO.md` | Manus för demon |
| `slides/` | Slidedeck för business controllers (PDF och HTML, 7 bilder) |

## Status

- [x] Aggregering fungerar på datan
- [x] Hela kedjan körbar med `--mock`
- [x] JEV kopplat via OpenRouters Decisions API (typesafe/jev-1.14)
- [ ] Köra mot riktiga JEV med nyckel
- [ ] Publicera rapporten via GitHub Pages

> Rådatan (CSV) ligger inte i repot. Bara aggregerade resultat publiceras.
