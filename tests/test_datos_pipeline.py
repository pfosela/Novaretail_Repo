"""Tests de datos sobre la salida del pipeline (data/clean y data/gold). Responsable: Persona 2.

Leen los ficheros locales y NO se conectan al warehouse. Necesitan que antes se haya ejecutado:

    uv run novaretail pipeline

Las tablas gold se comprueban solas: cada módulo nuevo de src/novaretail/gold/ entra en estos
tests sin tocar este fichero.
"""
import json
import re

import pandas as pd
import pytest

from novaretail import gold, privacy, pseudonymize
from novaretail.config import CLEAN
from novaretail.contracts import MAX_QUARANTINE_RATE
from novaretail.pipeline import FORBIDDEN_COLUMNS, GOLD
from novaretail.silver import SILVER_TABLES

PSEUDONYM = re.compile(r"^CP[0-9A-F]{16}$")
GOLD_MODULES = gold.modules()
SIN_DATOS = "No hay datos en {}. Ejecuta antes: uv run novaretail pipeline"


@pytest.fixture(scope="session")
def silver():
    missing = [n for n in SILVER_TABLES if not (CLEAN / f"{n}.parquet").exists()]
    if missing:
        pytest.fail(SIN_DATOS.format(f"data/clean (faltan {missing})"), pytrace=False)
    return {n: pd.read_parquet(CLEAN / f"{n}.parquet") for n in SILVER_TABLES}


@pytest.fixture(scope="session")
def gold_tables():
    missing = [m.NAME for m in GOLD_MODULES if not (GOLD / f"{m.NAME}.parquet").exists()]
    if missing:
        pytest.fail(SIN_DATOS.format(f"data/gold (faltan {missing})"), pytrace=False)
    return {m.NAME: pd.read_parquet(GOLD / f"{m.NAME}.parquet") for m in GOLD_MODULES}


def _all_tables(silver, gold_tables):
    yield from (("silver", n, df) for n, df in silver.items())
    yield from (("gold", n, df) for n, df in gold_tables.items())


# claves únicas
@pytest.mark.parametrize("name", list(SILVER_TABLES))
def test_silver_clave_unica_y_completa(silver, name):
    df, key = silver[name], SILVER_TABLES[name]
    assert len(df) > 0, f"silver.{name} está vacía"
    assert not df[key].isna().any().any(), f"silver.{name}: claves nulas en {key}"
    assert not df.duplicated(subset=key).any(), f"silver.{name}: {int(df.duplicated(subset=key).sum())} claves duplicadas"


@pytest.mark.parametrize("mod", GOLD_MODULES, ids=[m.NAME for m in GOLD_MODULES])
def test_gold_clave_unica_y_completa(gold_tables, mod):
    df, key = gold_tables[mod.NAME], list(mod.KEY)
    assert len(df) > 0, f"gold.{mod.NAME} está vacía"
    assert not df[key].isna().any().any(), f"gold.{mod.NAME}: claves nulas en {key}"
    assert not df.duplicated(subset=key).any(), f"gold.{mod.NAME}: claves duplicadas en {key}"


# integridad referencial
# (hija, columna) -> (madre, columna). Las líneas de venta y los eventos de pedidos que están en
# cuarentena se quedan en silver a propósito (unos 5 %), así que sales.order_id y
# fulfilment_events.order_id no se comprueban contra orders.
REFERENCES = [
    ("orders", "store", "stores", "store_id"),
    ("orders", "customer_id", "customers", "customer_id"),
    ("sales", "product_id", "products", "product_id"),
    ("sales", "store_id", "stores", "store_id"),
    ("sales", "customer_id", "customers", "customer_id"),
    ("inventory_weekly", "store_id", "stores", "store_id"),
    ("inventory_weekly", "product_id", "products", "product_id"),
    ("catalog", "product_id", "products", "product_id"),
    ("tickets", "customer_id", "customers", "customer_id"),
    ("external_weather", "city", "stores", "city"),
]


@pytest.mark.parametrize("child,ccol,parent,pcol", REFERENCES, ids=[f"{c}.{cc}" for c, cc, _, _ in REFERENCES])
def test_integridad_referencial(silver, child, ccol, parent, pcol):
    values = silver[child][ccol].dropna()
    orphans = values[~values.isin(silver[parent][pcol])]
    assert orphans.empty, f"{child}.{ccol}: {len(orphans)} valores sin {parent}.{pcol} (p. ej. {orphans.iloc[0]})"


def test_fuente_externa_cubre_todas_las_ciudades(silver):
    missing = set(silver["stores"]["city"]) - set(silver["external_weather"]["city"])
    assert not missing, f"Ciudades con tienda sin datos de la fuente externa: {sorted(missing)}"


# totales gold = silver
TOTALS = [(m, g, t, c) for m in GOLD_MODULES for g, (t, c) in getattr(m, "TOTALS", {}).items()]


@pytest.mark.parametrize("mod,gcol,stable,scol", TOTALS, ids=[f"{m.NAME}.{g}" for m, g, _, _ in TOTALS])
def test_totales_gold_cuadran_con_silver(silver, gold_tables, mod, gcol, stable, scol):
    g, s = gold_tables[mod.NAME][gcol].sum(), silver[stable][scol].sum()
    assert g == pytest.approx(s, abs=0.01), f"gold.{mod.NAME}.{gcol} = {g:,.2f} y silver.{stable}.{scol} = {s:,.2f}"


# datos personales
def test_ninguna_tabla_tiene_columnas_personales(silver, gold_tables):
    leaks = [f"{layer}.{n}: {sorted(FORBIDDEN_COLUMNS & set(df.columns))}"
             for layer, n, df in _all_tables(silver, gold_tables) if FORBIDDEN_COLUMNS & set(df.columns)]
    assert not leaks, f"Columnas con datos personales: {leaks}"


def test_customer_id_siempre_seudonimizado(silver, gold_tables):
    bad = []
    for layer, n, df in _all_tables(silver, gold_tables):
        if "customer_id" in df.columns:
            ids = df["customer_id"].dropna().astype(str)
            wrong = ids[~ids.str.match(PSEUDONYM)]
            if len(wrong):
                bad.append(f"{layer}.{n}: {len(wrong)} sin seudonimizar (p. ej. {wrong.iloc[0]})")
    assert not bad, "; ".join(bad)


def test_ningun_texto_lleva_emails_ni_telefonos(silver, gold_tables):
    bad = []
    for layer, n, df in _all_tables(silver, gold_tables):
        # customer_id se comprueba en el test anterior: un seudónimo puede llevar 9 cifras seguidas
        # y parecer un teléfono
        for col in df.select_dtypes(include=["object", "string"]).columns.drop("customer_id", errors="ignore"):
            text = df[col].dropna().astype(str)
            for label in ("EMAIL", "TELEFONO"):
                hits = text[text.str.contains(privacy.PATTERNS[label])]
                if len(hits):
                    bad.append(f"{layer}.{n}.{col}: {len(hits)} filas con {label}")
    assert not bad, "; ".join(bad)


def test_marca_de_clave_de_seudonimizacion(silver):
    assert pseudonymize.key_origin(CLEAN) in {"env", "dev"}, "Falta data/clean/_pseudo_key.json"


# calidad
def test_cuarentena_por_debajo_del_umbral(silver):
    reports = json.loads((CLEAN / "quality_report.json").read_text(encoding="utf-8"))
    over = {r["dataset"]: r["quarantine_rate"] for r in reports if r["quarantine_rate"] > MAX_QUARANTINE_RATE}
    assert not over, f"Cuarentena por encima del {MAX_QUARANTINE_RATE:.0%}: {over}"
