"""Tunn klient mot JEV (Typesafe AI) med svarscache.

API-nyckeln läses från miljövariabeln JEV_API_KEY (eller en lokal .env-fil)
och committas aldrig. Alla svar cachas i cache/jev_svar.jsonl så att
demon kan köras om utan nya API-anrop.

OBS: Själva HTTP-anropet i `_anropa_jev` är en STUBB tills vi har
JEV:s API-dokumentation. Fram till dess kan `--mock` användas, som ger
deterministiska låtsassvar så att hela kedjan går att demonstrera.
"""
import hashlib
import json
import os
import random
from dataclasses import dataclass, asdict

CACHE_FIL = os.path.join(os.path.dirname(__file__), "..", "cache", "jev_svar.jsonl")


def _las_env():
    """Läs .env i repots rot om den finns (utan extra beroenden)."""
    env = os.path.join(os.path.dirname(__file__), "..", ".env")
    if os.path.exists(env):
        for rad in open(env, encoding="utf-8"):
            rad = rad.strip()
            if rad and not rad.startswith("#") and "=" in rad:
                k, v = rad.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


@dataclass
class JevSvar:
    fraga_typ: str        # "noul" (sant/falskt) eller "score" (1-5)
    varde: object         # bool för noul, int för score
    konfidens: float      # 0-1, hur säker JEV är
    motivering: str = ""
    kalla: str = "jev"    # "jev" eller "mock"


class JevKlient:
    def __init__(self, mock: bool = False):
        _las_env()
        self.mock = mock
        self.api_nyckel = os.environ.get("JEV_API_KEY", "")
        self.api_url = os.environ.get("JEV_API_URL", "")
        if not mock and not self.api_nyckel:
            raise SystemExit("JEV_API_KEY saknas. Lägg den i .env (se .env.example) eller kör med --mock.")
        self.cache = self._las_cache()

    # ---------- cache ----------
    def _las_cache(self) -> dict:
        cache = {}
        if os.path.exists(CACHE_FIL):
            for rad in open(CACHE_FIL, encoding="utf-8"):
                if rad.strip():
                    post = json.loads(rad)
                    cache[post["nyckel"]] = post["svar"]
        return cache

    def _spara(self, nyckel: str, svar: JevSvar):
        os.makedirs(os.path.dirname(CACHE_FIL), exist_ok=True)
        with open(CACHE_FIL, "a", encoding="utf-8") as f:
            f.write(json.dumps({"nyckel": nyckel, "svar": asdict(svar)}, ensure_ascii=False) + "\n")
        self.cache[nyckel] = asdict(svar)

    @staticmethod
    def _nyckel(fraga_typ: str, fraga: str, mock: bool) -> str:
        return ("mock:" if mock else "") + fraga_typ + ":" + hashlib.sha256(fraga.encode()).hexdigest()[:16]

    # ---------- publika metoder ----------
    def noul(self, fraga: str) -> JevSvar:
        """Sant/falskt-fråga med konfidens."""
        return self._fraga("noul", fraga)

    def score(self, fraga: str) -> JevSvar:
        """Poäng 1-5 med konfidens."""
        return self._fraga("score", fraga)

    def _fraga(self, typ: str, fraga: str) -> JevSvar:
        nyckel = self._nyckel(typ, fraga, self.mock)
        if nyckel in self.cache:
            return JevSvar(**self.cache[nyckel])
        svar = self._mock(typ, fraga) if self.mock else self._anropa_jev(typ, fraga)
        self._spara(nyckel, svar)
        return svar

    # ---------- backend ----------
    def _anropa_jev(self, typ: str, fraga: str) -> JevSvar:
        # TODO: implementera när JEV:s API-dokumentation finns.
        # Förväntat: POST till self.api_url med Authorization: Bearer <nyckel>,
        # ett svar med värde (bool / 1-5) och konfidens.
        raise NotImplementedError("JEV-anropet är inte kopplat ännu. Kör med --mock tills vidare.")

    @staticmethod
    def _mock(typ: str, fraga: str) -> JevSvar:
        r = random.Random(fraga)  # deterministiskt per fråga
        konf = round(r.uniform(0.4, 0.99), 2)
        if typ == "noul":
            return JevSvar(typ, r.random() > 0.15, konf, "låtsassvar", "mock")
        return JevSvar(typ, r.choices([1, 2, 3, 4, 5], weights=[45, 25, 15, 10, 5])[0], konf, "låtsassvar", "mock")
