"""Seudonimización y minimización de datos personales para la capa silver. Responsable: Persona 2.

- `customer_id` se sustituye por un seudónimo HMAC-SHA256 con una clave secreta (`NOVARETAIL_PSEUDO_KEY`).
  Sin la clave no se puede volver al identificador original; con ella, sí. Por eso esto es
  SEUDONIMIZACIÓN y no anonimización: según el RGPD (art. 4.5 y considerando 26), los datos
  seudonimizados siguen siendo datos personales.
- La clave real va en `.env` (que no se sube a Git). Si no existe, se usa una clave de desarrollo
  para que el pipeline funcione en un clon limpio; esa clave está en el repositorio, así que los datos
  generados con ella NO se pueden cargar al warehouse (ver `key_origin` y `load`).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from pathlib import Path

import pandas as pd

from novaretail.config import DATA_END, ROOT

ENV_VAR = "NOVARETAIL_PSEUDO_KEY"
DEV_KEY = "clave-de-desarrollo-no-usar-en-el-warehouse"
KEY_MARKER = "_pseudo_key.json"     # se escribe en data/clean y data/gold: {"key": "env" | "dev"}
AGE_BANDS = [(18, 24), (25, 34), (35, 44), (45, 54), (55, 64), (65, 200)]


def _read_dotenv(path: Path) -> dict[str, str]:
    """Lector mínimo de .env (CLAVE=valor por línea, # para comentarios)."""
    out = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def get_key() -> tuple[bytes, str]:
    """Devuelve (clave, origen). Origen 'env' si viene del entorno o de .env; 'dev' si es la de desarrollo."""
    key = os.environ.get(ENV_VAR) or _read_dotenv(ROOT / ".env").get(ENV_VAR)
    if key:
        return key.encode("utf-8"), "env"
    return DEV_KEY.encode("utf-8"), "dev"


def pseudonym(value: str, key: bytes) -> str:
    """Seudónimo estable: el mismo valor y la misma clave dan siempre el mismo resultado."""
    return "CP" + hmac.new(key, str(value).encode("utf-8"), hashlib.sha256).hexdigest()[:16].upper()


def pseudonymize_column(s: pd.Series, key: bytes) -> pd.Series:
    """Seudonimiza una columna de identificadores. Los nulos siguen siendo nulos."""
    uniques = s.dropna().unique()
    mapping = {v: pseudonym(v, key) for v in uniques}
    return s.map(mapping).astype("string").astype(object).where(s.notna(), None)


def age_band(birth_year: pd.Series, ref_year: int | None = None) -> pd.Series:
    ref_year = ref_year or pd.Timestamp(DATA_END).year
    age = ref_year - pd.to_numeric(birth_year, errors="coerce")
    out = pd.Series(pd.NA, index=birth_year.index, dtype="string")
    for lo, hi in AGE_BANDS:
        label = f"{lo}+" if hi >= 200 else f"{lo}-{hi}"
        out[(age >= lo) & (age <= hi)] = label
    return out.astype(object).where(out.notna(), None)


def minimize_customers(customers: pd.DataFrame, key: bytes) -> pd.DataFrame:
    """customers de bronze -> silver: sin datos identificativos directos y con cuasi-identificadores reducidos."""
    out = pd.DataFrame({
        "customer_id": pseudonymize_column(customers["customer_id"], key),
        "age_band": age_band(customers["birth_year"]),
        "province_code": customers["postal_code"].astype("string").str.zfill(5).str[:2].astype(object),
        "region": customers["region"],
        "segment": customers["segment"],
        "acquisition_channel": customers["acquisition_channel"],
        "signup_date": pd.to_datetime(customers["signup_date"], errors="coerce"),
    })
    return out


def write_key_marker(folder: Path, origin: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / KEY_MARKER).write_text(json.dumps({"key": origin}), encoding="utf-8")


def key_origin(folder: Path) -> str | None:
    """Qué clave se usó para los datos de esa carpeta: 'env', 'dev' o None si no hay marca."""
    f = folder / KEY_MARKER
    return json.loads(f.read_text(encoding="utf-8"))["key"] if f.exists() else None
