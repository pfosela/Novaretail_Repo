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

# tabla de silver -> de qué fichero(s) de bronze (data/raw) sale y qué la procesa (para el linaje)
SILVER_LINEAGE: dict[str, tuple[str, str]] = {
    "orders": ("orders.csv", "contracts.clean_orders (concilia con sales) + seudonimización"),
    "sales": ("sales.parquet", "contracts.clean_sales + seudonimización"),
    "fulfilment_events": ("fulfilment_events.csv", "contracts.clean_events"),
    "inventory_weekly": ("inventory_weekly.parquet", "contracts.clean_inventory"),
    "products": ("products.csv", "copia"),
    "stores": ("stores.csv", "tipos de fecha"),
    "customers": ("customers.csv", "pseudonymize.minimize_customers"),
    "tickets": ("tickets.json (+ customers.csv y orders.csv para reconocer datos personales)",
                "privacy.mask_tickets + seudonimización"),
    "catalog": ("catalog/page_*.html", "ingest.load_catalog (BeautifulSoup)"),
    "invoices": ("invoices/*.pdf", "ingest.load_invoices (pdfplumber)"),
    "external_weather": ("API Open-Meteo (o respuesta guardada en data/snapshots)",
                         "external_api.load_weather (pydantic + pandera)"),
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


def lineage_markdown() -> str:
    """Tablas de linaje en Markdown (bronze -> silver y silver -> gold), para pegar en el README."""
    from novaretail import gold

    lines = ["| Tabla silver | Clave | Sale de (bronze) | Proceso |", "|---|---|---|---|"]
    for name, (src, proc) in SILVER_LINEAGE.items():
        lines.append(f"| {name} | {', '.join(SILVER_TABLES[name])} | {src} | {proc} |")
    lines += ["", "| Tabla gold | Clave | Sale de (silver) | Totales que cuadran con silver |", "|---|---|---|---|"]
    for mod in gold.modules():
        totals = ", ".join(f"{g} = {t}.{c}" for g, (t, c) in getattr(mod, "TOTALS", {}).items()) or "—"
        lines.append(f"| {mod.NAME} | {', '.join(mod.KEY)} | {', '.join(mod.SOURCES)} | {totals} |")
    return "\n".join(lines)
