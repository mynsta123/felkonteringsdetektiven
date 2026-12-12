"""Klient mot JEV (Typesafe AI) via OpenRouters Decisions API, med svarscache.

Nyckeln läses från OPENROUTER_API_KEY (miljövariabel eller lokal .env) och
committas aldrig. Alla svar cachas i cache/jev_svar.jsonl så att demon kan
köras om utan nya API-anrop (och utan kostnad).

Docs: https://openrouter.ai/docs/guides/community/jev
      https://openrouter.ai/docs/api/api-reference/alphadecisions/submit-a-decisions-request

--mock ger deterministiska låtsassvar så att kedjan kan visas utan nyckel.
"""
import hashlib
import json
import os
import random

import requests

ROT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CACHE_FIL = os.path.join(ROT, "cache", "jev_svar.jsonl")
URL = "https://openrouter.ai/api/alpha/decisions"


def _las_env():
    """Läs .env i repots rot om den finns (utan extra beroenden)."""
    env = os.path.join(ROT, ".env")
    if os.path.exists(env):
        for rad in open(env, encoding="utf-8"):
            rad = rad.strip()
            if rad and not rad.startswith("#") and "=" in rad:
                k, v = rad.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


class JevKlient:
    def __init__(self, mock: bool = False):
        _las_env()
        self.mock = mock
        self.nyckel = os.environ.get("OPENROUTER_API_KEY", "")
        self.modell = os.environ.get("JEV_MODEL", "typesafe/jev-1.14")
        if not mock and not self.nyckel:
            raise SystemExit("OPENROUTER_API_KEY saknas. Lägg den i .env (se .env.example) eller kör med --mock.")
        self.cache = self._las_cache()
        self.kostnad = 0.0

    # ---------- cache ----------
    def _las_cache(self) -> dict:
        cache = {}
        if os.path.exists(CACHE_FIL):
            for rad in open(CACHE_FIL, encoding="utf-8"):
                if rad.strip():
                    post = json.loads(rad)
                    cache[post["nyckel"]] = post["svar"]
        return cache

    def _spara(self, nyckel: str, svar: dict):
        os.makedirs(os.path.dirname(CACHE_FIL), exist_ok=True)
        with open(CACHE_FIL, "a", encoding="utf-8") as f:
            f.write(json.dumps({"nyckel": nyckel, "svar": svar}, ensure_ascii=False) + "\n")
        self.cache[nyckel] = svar

    # ---------- publikt ----------
    def bedom(self, state: list, fragor: dict) -> dict:
        """Ställ en eller flera frågor om samma kontext i ETT anrop.

        state  : lista med textsträngar (kontexten)
        fragor : {"namn": {"type": "noul"|"score", "instructions": ..., "criteria": ...}}
        Returnerar {"namn": {...svar...}, "_kalla": "jev"|"mock", "_kostnad": float}
        """
        payload = {"model": self.modell, "state": state, "questions": fragor}
        nyckel = ("mock:" if self.mock else "") + hashlib.sha256(
            json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:20]
        if nyckel in self.cache:
            return self.cache[nyckel]
        svar = self._mock(fragor, nyckel) if self.mock else self._anropa(payload)
        self._spara(nyckel, svar)
        return svar

    # ---------- backend ----------
    def _anropa(self, payload: dict) -> dict:
        r = requests.post(URL, json=payload, timeout=120,
                          headers={"Authorization": f"Bearer {self.nyckel}",
                                   "X-Title": "Felkonteringsdetektiven"})
        if r.status_code != 200:
            raise RuntimeError(f"JEV svarade {r.status_code}: {r.text[:500]}")
        data = r.json()
        svar_del = data.get("answers", data)  # svaren ligger nycklade per frågenamn
        ut = {namn: svar_del.get(namn, {}) for namn in payload["questions"]}
        kostnad = (data.get("usage") or {}).get("cost", 0) or 0
        self.kostnad += kostnad
        ut["_kalla"], ut["_kostnad"] = "jev", kostnad
        return ut

    @staticmethod
    def _mock(fragor: dict, frö: str) -> dict:
        r = random.Random(frö)
        ut = {}
        for namn, q in fragor.items():
            if q["type"] == "choice":
                nycklar = list(q["criteria"])
                vikter = [r.random() for _ in nycklar]
                p = {k: round(v / sum(vikter), 3) for k, v in zip(nycklar, vikter)}
                ut[namn] = {"type": "choice", "choice": max(p, key=p.get), "probabilities": p,
                            "confidence": round(r.uniform(0.3, 0.9), 2)}
            elif q["type"] == "noul":
                ut[namn] = {"type": "noul", "noul": round(r.betavariate(5, 1.2), 3)}
            else:
                n = len(q["criteria"])
                ut[namn] = {"type": "score", "score": round(r.triangular(0, n - 1, 0), 2),
                            "confidence": round(r.uniform(0.4, 0.99), 2)}
        ut["_kalla"], ut["_kostnad"] = "mock", 0
        return ut
