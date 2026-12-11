"""Acceso a la capa silver (data/clean). Responsable: Persona 2.

El esquema de cada tabla está en docs/silver_esquema.md.
"""
from __future__ import annotations

import pandas as pd

from novaretail.config import CLEAN

# tabla de silver -> clave
SILVER_TABLES: dict[str, list[str]] = {
    "orders": ["order_id"],
    "sales": ["sale_id"],
    "fulfilment_events": ["order_id", "activity", "event_ts"],
    "inventory_weekly": ["store_id", "product_id", "week"],
    "products": ["product_id"],
    "stores": ["store_id"],
    "customers": ["customer_id"],
    "tickets": ["ticket_id"],
    "catalog": ["product_id"],
    "invoices": ["invoice_number"],
    "external_weather": ["city", "day"],
}

Silver = dict[str, pd.DataFrame]


def load(names: list[str] | None = None) -> Silver:
    """Carga las tablas de silver pedidas (por defecto, todas)."""
    names = names or list(SILVER_TABLES)
    unknown = [n for n in names if n not in SILVER_TABLES]
    if unknown:
        raise KeyError(f"Tablas que no existen en silver: {unknown}. Ver docs/silver_esquema.md")
    missing = [n for n in names if not (CLEAN / f"{n}.parquet").exists()]
    if missing:
        raise FileNotFoundError(
            f"Faltan tablas de silver en data/clean: {missing}. Ejecuta antes: uv run novaretail pipeline")
    return {n: pd.read_parquet(CLEAN / f"{n}.parquet") for n in names}
