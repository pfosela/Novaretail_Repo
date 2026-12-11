"""Fuente externa vía API con contrato de datos. Responsables: Persona 2 (Entrega 1) y Marcos (Entrega 2).

Fuente: Open-Meteo Historical Weather API (https://open-meteo.com), gratuita y sin clave.
Variable: temperatura máxima/mínima y precipitación diarias en las 12 ciudades con tienda.
Para qué: explicar y prever la demanda por región (lluvia y calor cambian el tráfico en tienda
y el peso del canal online) en el modelo de la Entrega 3.

Contrato de datos (dos niveles, como el resto del pipeline):

* **Por registro** (`DailyWeather`, pydantic): tipos y rangos físicos. Un registro imposible
  (p. ej. 80 °C) se descarta y se cuenta; no contamina el análisis.
* **Por dataset** (`WEATHER_SCHEMA`, pandera, y `critical_issues`): clave única (ciudad, día), las
  12 ciudades presentes y el calendario completo. Si falla, el dataset no es utilizable y el
  pipeline debe pararse.

Orden de lectura (`load_weather`):

1. API de Open-Meteo (con reintentos).
2. Si la API no responde: la **respuesta guardada en el repositorio** (`SNAPSHOT`), para que un clon
   limpio, la GitHub Action y el profesor puedan ejecutar el pipeline sin red.
3. Si tampoco existe la respuesta guardada: error claro.

La respuesta guardada se crea o actualiza a propósito, nunca de forma automática, con
`uv run novaretail external --update-snapshot`, y se sube a Git (pesa unos cientos de KB).
"""
from __future__ import annotations

import json
import time
from datetime import date, datetime, timezone

import pandas as pd
import pandera.pandas as pa
import requests
from pydantic import BaseModel, Field, ValidationError

from novaretail.config import DATA_END, RAW, ROOT

API_URL = "https://archive-api.open-meteo.com/v1/archive"
CACHE = RAW / "external_weather.parquet"                      # bronze: copia tabular de la última lectura
RAW_RESPONSE = RAW / "external_weather_response.json"         # bronze: respuesta tal cual llegó
SNAPSHOT = ROOT / "data" / "snapshots" / "open_meteo_archive.json"   # en Git: respuesta guardada
START = date(2025, 1, 1)
END = pd.Timestamp(DATA_END).date()
DAILY_VARS = "temperature_2m_max,temperature_2m_min,precipitation_sum"

# ciudades con tienda (stores.csv) -> coordenadas
CITIES = {
    "Bilbao": (43.263, -2.935), "Santander": (43.462, -3.810), "Oviedo": (43.361, -5.849),
    "Sevilla": (37.389, -5.984), "Málaga": (36.721, -4.421), "Granada": (37.177, -3.599),
    "Barcelona": (41.388, 2.170), "Valencia": (39.470, -0.376), "Zaragoza": (41.649, -0.889),
    "Madrid": (40.417, -3.704), "Toledo": (39.863, -4.027), "Valladolid": (41.652, -4.724),
}


class DailyWeather(BaseModel):
    """Contrato de un registro diario."""
    city: str
    day: date
    temp_max_c: float = Field(ge=-30, le=55)
    temp_min_c: float = Field(ge=-40, le=45)
    precipitation_mm: float = Field(ge=0, le=500)


# Contrato del dataset completo (silver)
WEATHER_SCHEMA = pa.DataFrameSchema(
    {
        "city": pa.Column(str, pa.Check.isin(list(CITIES))),
        "day": pa.Column("datetime64[ns]"),
        "temp_max_c": pa.Column(float),
        "temp_min_c": pa.Column(float),
        "precipitation_mm": pa.Column(float, pa.Check.ge(0)),
    },
    checks=[pa.Check(lambda d: d["temp_max_c"] >= d["temp_min_c"], name="max_mayor_o_igual_que_min")],
    unique=["city", "day"],
    strict=True,
    coerce=True,
)


class ExternalSourceError(RuntimeError):
    pass


def _get(params: dict, retries: int = 3, timeout: int = 20) -> dict:
    last = None
    for attempt in range(retries):
        try:
            r = requests.get(API_URL, params=params, timeout=timeout)
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError) as exc:
            last = exc
            time.sleep(2 ** attempt)
    raise ExternalSourceError(f"Open-Meteo no responde tras {retries} intentos: {last}")


def parse_response(city: str, payload: dict) -> tuple[list[DailyWeather], int]:
    """Convierte la respuesta de la API en registros validados. Devuelve (válidos, nº rechazados)."""
    try:
        d = payload["daily"]
        days, tmax, tmin, prec = d["time"], d["temperature_2m_max"], d["temperature_2m_min"], d["precipitation_sum"]
    except (KeyError, TypeError) as exc:
        raise ExternalSourceError(f"La API ha cambiado de formato: falta {exc}") from exc
    ok, rejected = [], 0
    for t, hi, lo, pr in zip(days, tmax, tmin, prec):
        try:
            ok.append(DailyWeather(city=city, day=t, temp_max_c=hi, temp_min_c=lo, precipitation_mm=pr))
        except ValidationError:
            rejected += 1
    return ok, rejected


def _params(lat: float, lon: float, start: date, end: date) -> dict:
    return {"latitude": lat, "longitude": lon, "start_date": start.isoformat(), "end_date": end.isoformat(),
            "daily": DAILY_VARS, "timezone": "Europe/Madrid"}


def fetch_weather(city: str, lat: float, lon: float, start: date = START, end: date = END) -> tuple[list[DailyWeather], int]:
    return parse_response(city, _get(_params(lat, lon, start, end)))


def fetch_payloads(start: date = START, end: date = END) -> dict:
    """Descarga la respuesta en bruto de todas las ciudades. Es lo que se guarda en bronze y en el snapshot."""
    return {
        "source": API_URL,
        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "daily": DAILY_VARS,
        "cities": {city: _get(_params(lat, lon, start, end)) for city, (lat, lon) in CITIES.items()},
    }


def payloads_to_frame(bundle: dict) -> pd.DataFrame:
    """Aplica el contrato por registro a todas las ciudades. `df.attrs['rejected']` = registros descartados."""
    records, rejected = [], 0
    for city, payload in bundle["cities"].items():
        ok, bad = parse_response(city, payload)
        records += ok
        rejected += bad
    df = pd.DataFrame([r.model_dump() for r in records])
    df["day"] = pd.to_datetime(df["day"])
    df = df.sort_values(["city", "day"]).reset_index(drop=True)
    df.attrs["rejected"] = rejected
    return df


def critical_issues(df: pd.DataFrame, start: date = START, end: date = END) -> list[str]:
    """Reglas críticas del dataset: si devuelve algo, el pipeline debe pararse."""
    issues = []
    try:
        WEATHER_SCHEMA.validate(df, lazy=True)
    except pa.errors.SchemaErrors as err:
        checks = sorted(set(err.failure_cases["check"].astype(str)))
        issues.append(f"contrato del dataset incumplido: {checks}")
        return issues
    missing_cities = sorted(set(CITIES) - set(df["city"]))
    if missing_cities:
        issues.append(f"faltan ciudades: {missing_cities}")
    expected_days = len(pd.date_range(start, end, freq="D"))
    short = df.groupby("city")["day"].nunique()
    short = short[short < expected_days]
    if len(short):
        issues.append(f"calendario incompleto ({expected_days} días esperados): {short.to_dict()}")
    return issues


def save_snapshot(bundle: dict | None = None) -> dict:
    """Guarda la respuesta de la API en el repositorio. Solo se llama a propósito (--update-snapshot)."""
    bundle = bundle or fetch_payloads()
    df = payloads_to_frame(bundle)
    issues = critical_issues(df)
    if issues:
        raise ExternalSourceError(f"No se guarda el snapshot: {issues}")
    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT.write_text(json.dumps(bundle, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return bundle


def load_snapshot() -> dict:
    if not SNAPSHOT.exists():
        raise ExternalSourceError(f"No hay respuesta guardada en {SNAPSHOT.as_posix()}. "
                                  "Ejecutad con conexión: uv run novaretail external --update-snapshot")
    return json.loads(SNAPSHOT.read_text(encoding="utf-8"))


def load_weather_bundle(refresh: bool = True) -> tuple[dict, str]:
    """Devuelve (respuesta en bruto, origen). Origen = 'api' o 'snapshot'."""
    if refresh:
        try:
            return fetch_payloads(), "api"
        except ExternalSourceError as exc:
            print(f"[aviso] {exc}. Se usa la respuesta guardada en el repositorio.")
    return load_snapshot(), "snapshot"


def load_weather(refresh: bool = True) -> tuple[pd.DataFrame, str]:
    """Bronze + contrato: devuelve (datos validados, origen) y deja copia en data/raw.

    Mantiene la firma de la Entrega 1 (el notebook 02 la usa). Lanza ExternalSourceError si no hay
    ni API ni respuesta guardada, o si el dataset incumple una regla crítica.
    """
    bundle, origin = load_weather_bundle(refresh)
    RAW.mkdir(parents=True, exist_ok=True)
    RAW_RESPONSE.write_text(json.dumps(bundle, ensure_ascii=False), encoding="utf-8")
    df = payloads_to_frame(bundle)
    issues = critical_issues(df, pd.Timestamp(bundle["start_date"]).date(), pd.Timestamp(bundle["end_date"]).date())
    if issues:
        raise ExternalSourceError("; ".join(issues))
    df.attrs["origin"] = origin
    df.to_parquet(CACHE, index=False)
    return df, origin
