"""Pipeline de principio a fin: generador -> bronze -> silver -> gold. Responsable: Persona 2.

    uv run novaretail pipeline

1. Regenera los datos (bronze, data/raw) con el generador y la semilla del grupo.
2. bronze -> silver (data/clean): contratos de `contracts.py` con cuarentena, las fuentes nuevas
   (tickets, catálogo, facturas y fuente externa) y la seudonimización de los datos personales.
3. silver -> gold (data/gold): ejecuta todos los módulos de `novaretail.gold`.

Si falla una regla crítica, el pipeline se para con un error claro y código de salida 1.
No necesita credenciales: la carga al warehouse es un comando aparte (`novaretail load`).
"""
from __future__ import annotations

import json
import sys

import pandas as pd

from novaretail import contracts, gold, ingest, privacy, pseudonymize
from novaretail.config import CLEAN, DATA, QUARANTINE, RAW
from novaretail.silver import SILVER_TABLES

GOLD = DATA / "gold"
# columnas que nunca pueden llegar a silver ni a gold
FORBIDDEN_COLUMNS = {"first_name", "last_name", "email", "phone", "birth_year", "postal_code", "text"}


# las siete fuentes del enunciado en bronze (la fuente externa se comprueba aparte, tiene respuesta guardada)
BRONZE_FILES = ["orders.csv", "sales.parquet", "products.csv", "stores.csv", "customers.csv",
                "inventory_weekly.parquet", "fulfilment_events.csv", "tickets.json"]
BRONZE_FOLDERS = {"catalog": "page_*.html", "invoices": "*.pdf"}


class PipelineError(RuntimeError):
    """Regla crítica incumplida: el pipeline se detiene."""


def _save(folder, name: str, df: pd.DataFrame) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    df.to_parquet(folder / f"{name}.parquet", index=False)


def _save_quarantine(name: str, q: pd.DataFrame) -> None:
    q = q.copy()
    for c in q.columns:  # la cuarentena guarda el dato tal cual llegó: todo a texto para no fallar al escribir
        if q[c].dtype == object:
            q[c] = q[c].astype("string")
    _save(QUARANTINE, name, q)


# bronze -> silver
def _tickets_silver(raw_tickets: pd.DataFrame, raw_customers: pd.DataFrame, raw_orders: pd.DataFrame,
                    key: bytes) -> pd.DataFrame:
    """Enmascara el texto (privacy.py) y vincula el ticket con su cliente usando los datos de BRONZE,
    que son los únicos que tienen nombres, emails y teléfonos en claro para reconocerlos."""
    masked = privacy.mask_tickets(raw_tickets, raw_customers, raw_orders)
    _, emails, phones, order_ids = privacy._customer_index(raw_customers, raw_orders)
    linked = raw_tickets["text"].map(
        lambda t: privacy._linked_customer(t if isinstance(t, str) else "", emails, phones, order_ids))
    return pd.DataFrame({
        "ticket_id": masked["ticket_id"],
        "created_ts": contracts.parse_ts(masked["created_ts"]),
        "channel": masked["channel"],
        "customer_id": pseudonymize.pseudonymize_column(linked, key),
        "text_masked": masked["text_masked"],
    })


def _external_silver() -> pd.DataFrame:
    from novaretail.external_api import ExternalSourceError, load_weather
    try:
        df, origin = load_weather()
    except ExternalSourceError as exc:
        raise PipelineError(f"external_weather: no hay API ni respuesta guardada ({exc})") from exc
    print(f"external_weather: {len(df)} registros (origen: {origin})")
    return df[["city", "day", "temp_max_c", "temp_min_c", "precipitation_mm"]]


def check_bronze() -> None:
    """Regla crítica: están todos los ficheros de bronze."""
    missing = [f for f in BRONZE_FILES if not (RAW / f).exists()]
    missing += [f"{d}/{p}" for d, p in BRONZE_FOLDERS.items() if not any((RAW / d).glob(p))]
    if missing:
        raise PipelineError(f"bronze: faltan ficheros en data/raw: {missing}. "
                            "Ejecuta el pipeline sin --no-generate para regenerarlos")


def build_silver() -> dict:
    """bronze -> silver. Devuelve los informes de calidad. Lanza PipelineError si falla una regla crítica."""
    check_bronze()
    key, origin = pseudonymize.get_key()
    if origin == "dev":
        print("[aviso] Sin NOVARETAIL_PSEUDO_KEY en .env: se usa la clave de desarrollo. "
              "Estos datos no se pueden cargar al warehouse.", file=sys.stderr)

    # bronze
    products = ingest.load_products()
    raw_customers = ingest.load_customers()
    raw_orders = ingest.load_orders()

    # contratos de la Entrega 1 (con cuarentena)
    sales, sales_q, r_sales = contracts.clean_sales(ingest.load_sales(), products)
    orders, orders_q, r_orders = contracts.clean_orders(raw_orders, sales, sales_q)
    events, events_q, r_events = contracts.clean_events(ingest.load_events())
    inv, inv_q, r_inv = contracts.clean_inventory(ingest.load_inventory())
    reports = [r_orders, r_sales, r_events, r_inv]
    critical = [f"{r.dataset}: {c}" for r in reports for c in r.critical]
    if critical:
        raise PipelineError("; ".join(critical))
    for name, q in [("orders", orders_q), ("sales", sales_q), ("fulfilment_events", events_q),
                    ("inventory_weekly", inv_q)]:
        _save_quarantine(name, q)

    # fuentes nuevas (tickets antes de minimizar customers: necesita los datos en claro de bronze)
    tickets = _tickets_silver(ingest.load_tickets(), raw_customers, raw_orders, key)
    catalog = ingest.load_catalog()
    invoices = ingest.load_invoices()
    invoices["invoice_date"] = pd.to_datetime(invoices["invoice_date"])
    stores = ingest.load_stores()
    stores["opening_date"] = pd.to_datetime(stores["opening_date"], errors="coerce")

    # seudonimización y minimización
    orders["customer_id"] = pseudonymize.pseudonymize_column(orders["customer_id"], key)
    sales["customer_id"] = pseudonymize.pseudonymize_column(sales["customer_id"], key)
    customers = pseudonymize.minimize_customers(raw_customers, key)

    silver = {"orders": orders, "sales": sales, "fulfilment_events": events, "inventory_weekly": inv,
              "products": products, "stores": stores, "customers": customers, "tickets": tickets,
              "catalog": catalog, "invoices": invoices, "external_weather": _external_silver()}
    check_tables(silver, SILVER_TABLES, "silver")

    for name, df in silver.items():
        _save(CLEAN, name, df)
    pseudonymize.write_key_marker(CLEAN, origin)
    (CLEAN / "quality_report.json").write_text(
        json.dumps([r.to_dict() for r in reports], ensure_ascii=False, indent=2), encoding="utf-8")
    return {"reports": reports, "key": origin}


# reglas críticas de tabla
def check_tables(tables: dict[str, pd.DataFrame], keys: dict[str, list[str]], layer: str) -> None:
    """Reglas críticas sobre la salida de una capa: tablas presentes, no vacías, clave completa y única
    y sin columnas de datos personales. Si alguna falla, se detiene el pipeline."""
    errors = []
    for name, key in keys.items():
        df = tables.get(name)
        if df is None:
            errors.append(f"{layer}.{name}: falta la tabla")
            continue
        if df.empty:
            errors.append(f"{layer}.{name}: tabla vacía")
        missing = [c for c in key if c not in df.columns]
        if missing:
            errors.append(f"{layer}.{name}: faltan las columnas de la clave {missing}")
        elif df[key].isna().any().any():
            errors.append(f"{layer}.{name}: hay claves nulas en {key}")
        elif df.duplicated(subset=key).any():
            errors.append(f"{layer}.{name}: {int(df.duplicated(subset=key).sum())} claves duplicadas en {key}")
        leaked = FORBIDDEN_COLUMNS & set(df.columns)
        if leaked:
            errors.append(f"{layer}.{name}: columnas con datos personales {sorted(leaked)}")
    if errors:
        raise PipelineError("\n  ".join(errors))


def check_totals(tables: dict[str, pd.DataFrame], silver: dict[str, pd.DataFrame], tol: float = 0.01) -> None:
    """Regla crítica: los totales que declara cada tabla gold en TOTALS cuadran con silver.

    TOTALS = {"columna_gold": ("tabla_silver", "columna_silver")}: la suma de la columna de gold
    tiene que ser igual (±0,01) a la suma de la columna de silver.
    """
    errors = []
    for mod in gold.modules():
        for gcol, (stable, scol) in getattr(mod, "TOTALS", {}).items():
            g = tables[mod.NAME][gcol].sum()
            s = silver[stable][scol].sum()
            if abs(g - s) > tol:
                errors.append(f"gold.{mod.NAME}.{gcol} = {g:,.2f} no cuadra con silver.{stable}.{scol} = {s:,.2f}")
    if errors:
        raise PipelineError("\n  ".join(errors))


# silver -> gold
def build_gold() -> dict[str, pd.DataFrame]:
    from novaretail import silver as silver_mod
    s = silver_mod.load()
    tables = gold.build_all(s)
    check_tables(tables, {m.NAME: list(m.KEY) for m in gold.modules()}, "gold")
    check_totals(tables, s)
    for name, df in tables.items():
        _save(GOLD, name, df)
    pseudonymize.write_key_marker(GOLD, pseudonymize.key_origin(CLEAN) or "dev")
    return tables


def run(regenerate: bool = True) -> int:
    from novaretail.cli import generate
    try:
        if regenerate:
            generate()
        out = build_silver()
        print(f"{'dataset':<20}{'entrada':>10}{'válidas':>10}{'cuarentena':>12}{'%':>7}")
        for r in out["reports"]:
            print(f"{r.dataset:<20}{r.rows_in:>10}{r.rows_valid:>10}{r.rows_quarantined:>12}{r.quarantine_rate:>7.1%}")
        print(f"silver: {len(SILVER_TABLES)} tablas en data/clean (clave de seudonimización: {out['key']})")
        tables = build_gold()
        print(f"gold: {len(tables)} tablas en data/gold" + ("" if tables else " (todavía no hay módulos gold)"))
    except PipelineError as exc:
        print(f"[CRÍTICO] {exc}", file=sys.stderr)
        print("Pipeline detenido: hay reglas críticas incumplidas.", file=sys.stderr)
        return 1
    return 0
