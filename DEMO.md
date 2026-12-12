# Demomanus (ca 5 min)

1. **Problemet (30 s)** – Kommunen betalar ~9 miljarder kr per år till leverantörer, fördelat på hundratals konton. Felkonteringar ger fel uppföljning och budget, men ingen hinner granska 630 000 rader.
2. **Datan (30 s)** – Visa en rad ur CSV:n: leverantör, konto, belopp, förvaltning.
3. **Aggregering (1 min)** – Kör `python src/aggregera.py`. 630 000 rader → 24 000 kombinationer → topp 1 000 som täcker 92 % av beloppet.
4. **JEV (1,5 min)** – Visa de två frågorna i `src/analysera.py`. Poängen: JEV ger inte bara ett svar utan också **konfidens**. Kör några live: `python src/analysera.py --antal 5`.
5. **Rapporten (1,5 min)** – Öppna GitHub Pages-sidan.
   - *Högst sannolik felkontering*: plocka ett tydligt exempel.
   - *Mest osäkra fall*: här vet AI:n att den inte vet → människa i loopen.
6. **Nästa steg (30 s)** – Köra löpande på nya fakturor, larma vid ny ovanlig kombination, återkoppla ekonomernas bedömningar.
