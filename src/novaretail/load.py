"""Carga idempotente de la capa gold al warehouse en la nube. Responsable: Dani.

    uv run novaretail load

Requisitos del guion (Entrega 2):
- Lee credenciales desde `.env` (nunca en Git).
- Rechaza la carga si `data/gold` se generó con la clave de seudonimización de desarrollo (`dev`).
- Carga idempotente (re-ejecutable sin duplicar filas, deduplicando por `KEY` de cada tabla).
- Soporta Snowflake y BigQuery (configurable vía `WAREHOUSE_PROVIDER` en `.env`).
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pandas as pd

from novaretail import gold, pseudonymize
from novaretail.config import DATA, ROOT
from novaretail.pseudonymize import _read_dotenv

GOLD = DATA / "gold"


class LoadError(RuntimeError):
    """Error controlado durante la carga al warehouse."""


def _load_env() -> dict[str, str]:
    env = _read_dotenv(ROOT / ".env")
    for k, v in os.environ.items():
        env.setdefault(k, v)
    return env


def _validate_security_and_files() -> list:
    origin = pseudonymize.key_origin(GOLD)
    if origin is None:
        raise LoadError(
            "No existe data/gold/_pseudo_key.json. Ejecuta antes: uv run novaretail pipeline"
        )
    if origin != "env":
        raise LoadError(
            "CARGA BLOQUEADA: la capa gold se generó con la clave de desarrollo ('dev'). "
            "Define NOVARETAIL_PSEUDO_KEY en .env y vuelve a ejecutar `uv run novaretail pipeline`."
        )

    mods = gold.modules()
    if not mods:
        raise LoadError("No hay módulos definidos en src/novaretail/gold/.")

    missing = [m.NAME for m in mods if not (GOLD / f"{m.NAME}.parquet").exists()]
    if missing:
        raise LoadError(
            f"Faltan tablas gold en data/gold: {missing}. Ejecuta antes: uv run novaretail pipeline"
        )
    return mods


def _load_snowflake(tables: list[tuple[str, list[str], pd.DataFrame]], env: dict[str, str]) -> list[dict]:
    required = [
        "SNOWFLAKE_ACCOUNT", "SNOWFLAKE_USER", "SNOWFLAKE_PASSWORD",
        "SNOWFLAKE_WAREHOUSE", "SNOWFLAKE_DATABASE", "SNOWFLAKE_SCHEMA",
    ]
    missing = [k for k in required if not env.get(k)]
    if missing:
        raise LoadError(f"Faltan credenciales de Snowflake en .env: {missing}")

    try:
        import snowflake.connector
        from snowflake.connector.pandas_tools import write_pandas
    except ImportError as exc:
        raise LoadError(
            "Falta el conector de Snowflake. Añade `snowflake-connector-python[pandas]` con `uv add`."
        ) from exc

    conn = snowflake.connector.connect(
        account=env["SNOWFLAKE_ACCOUNT"],
        user=env["SNOWFLAKE_USER"],
        password=env["SNOWFLAKE_PASSWORD"],
        warehouse=env["SNOWFLAKE_WAREHOUSE"],
        database=env["SNOWFLAKE_DATABASE"],
        schema=env["SNOWFLAKE_SCHEMA"],
        role=env.get("SNOWFLAKE_ROLE", "DATA_ENGINEER"),
    )
    summary = []
    try:
        cur = conn.cursor()
        for name, keys, df in tables:
            # Snowflake no admite nombres como WH-BCN sin comillas: se normalizan a WH_BCN
            df = df.rename(columns=lambda c: re.sub(r"[^0-9A-Za-z_]", "_", str(c)))
            keys = [re.sub(r"[^0-9A-Za-z_]", "_", k) for k in keys]
            tbl = name.upper()
            stg = f"STG_{tbl}"
            write_pandas(conn, df, stg, auto_create_table=True, overwrite=True, quote_identifiers=False)
            cur.execute(f"CREATE TABLE IF NOT EXISTS {tbl} LIKE {stg}")
            on_clause = " AND ".join(f"t.{k.upper()} = s.{k.upper()}" for k in keys)
            cols = [c.upper() for c in df.columns]
            non_keys = [c for c in cols if c not in [k.upper() for k in keys]]
            if non_keys:
                upd = ", ".join(f"t.{c} = s.{c}" for c in non_keys)
                when_matched = f"WHEN MATCHED THEN UPDATE SET {upd}"
            else:
                when_matched = ""
            ins_cols = ", ".join(cols)
            ins_vals = ", ".join(f"s.{c}" for c in cols)
            merge_sql = f"""
                MERGE INTO {tbl} t
                USING {stg} s
                ON {on_clause}
                {when_matched}
                WHEN NOT MATCHED THEN INSERT ({ins_cols}) VALUES ({ins_vals})
            """
            cur.execute(merge_sql)
            cur.execute(f"DROP TABLE IF EXISTS {stg}")
            cur.execute(f"SELECT COUNT(*) FROM {tbl}")
            total_rows = int(cur.fetchone()[0])
            summary.append({"table": name, "rows_input": len(df), "rows_in_warehouse": total_rows})
    finally:
        conn.close()
    return summary


def _load_bigquery(tables: list[tuple[str, list[str], pd.DataFrame]], env: dict[str, str]) -> list[dict]:
    project = env.get("BIGQUERY_PROJECT") or env.get("GOOGLE_CLOUD_PROJECT")
    dataset = env.get("BIGQUERY_DATASET", "novaretail_gold")
    location = env.get("WAREHOUSE_REGION", "europe-west1")
    if not project:
        raise LoadError("Falta BIGQUERY_PROJECT en .env.")

    try:
        from google.cloud import bigquery
    except ImportError as exc:
        raise LoadError(
            "Falta el cliente de BigQuery. Añade `google-cloud-bigquery` con `uv add`."
        ) from exc

    client = bigquery.Client(project=project, location=location)
    dataset_ref = bigquery.Dataset(f"{project}.{dataset}")
    dataset_ref.location = location
    client.create_dataset(dataset_ref, exists_ok=True)

    summary = []
    for name, keys, df in tables:
        target_id = f"{project}.{dataset}.{name}"
        stg_id = f"{project}.{dataset}._stg_{name}"
        job_cfg = bigquery.LoadJobConfig(write_disposition="WRITE_TRUNCATE")
        client.load_table_from_dataframe(df, stg_id, job_config=job_cfg).result()

        create_sql = f"CREATE TABLE IF NOT EXISTS `{target_id}` AS SELECT * FROM `{stg_id}` WHERE FALSE"
        client.query(create_sql).result()

        on_clause = " AND ".join(f"t.{k} = s.{k}" for k in keys)
        cols = list(df.columns)
        non_keys = [c for c in cols if c not in keys]
        when_matched = (
            f"WHEN MATCHED THEN UPDATE SET {', '.join(f't.{c} = s.{c}' for c in non_keys)}"
            if non_keys else ""
        )
        ins_cols = ", ".join(cols)
        ins_vals = ", ".join(f"s.{c}" for c in cols)
        merge_sql = f"""
            MERGE `{target_id}` t
            USING `{stg_id}` s
            ON {on_clause}
            {when_matched}
            WHEN NOT MATCHED THEN INSERT ({ins_cols}) VALUES ({ins_vals})
        """
        client.query(merge_sql).result()
        client.delete_table(stg_id, not_found_ok=True)
        total_rows = int(client.get_table(target_id).num_rows)
        summary.append({"table": name, "rows_input": len(df), "rows_in_warehouse": total_rows})
    return summary


def _load_duckdb_local(tables: list[tuple[str, list[str], pd.DataFrame]], db_path: Path) -> list[dict]:
    """Simulador local idempotente en DuckDB para verificar MERGE y generar evidencias sin nube."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path))
    summary = []
    try:
        for name, keys, df in tables:
            con.register("incoming_df", df)
            con.execute(f"CREATE TABLE IF NOT EXISTS {name} AS SELECT * FROM incoming_df WHERE FALSE")
            on_clause = " AND ".join(f"{name}.{k} = incoming_df.{k}" for k in keys)
            con.execute(f"DELETE FROM {name} USING incoming_df WHERE {on_clause}")
            con.execute(f"INSERT INTO {name} SELECT * FROM incoming_df")
            total_rows = int(con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0])
            summary.append({"table": name, "rows_input": len(df), "rows_in_warehouse": total_rows})
    finally:
        con.close()
    return summary


def run(dry_run: bool = False) -> int:
    try:
        env = _load_env()
        mods = _validate_security_and_files()
        tables = [(m.NAME, list(m.KEY), pd.read_parquet(GOLD / f"{m.NAME}.parquet")) for m in mods]

        provider = env.get("WAREHOUSE_PROVIDER", "").strip().lower()
        region = env.get("WAREHOUSE_REGION", "eu-west-1")

        if dry_run:
            target = DATA / "warehouse_local.duckdb"
            summary = _load_duckdb_local(tables, target)
            dest_label = f"duckdb-local ({target.name})"
        elif provider == "snowflake":
            summary = _load_snowflake(tables, env)
            dest_label = f"Snowflake ({region})"
        elif provider == "bigquery":
            summary = _load_bigquery(tables, env)
            dest_label = f"BigQuery ({region})"
        else:
            raise LoadError(
                "Define WAREHOUSE_PROVIDER=snowflake o WAREHOUSE_PROVIDER=bigquery en .env "
                "(o usa `uv run novaretail load --dry-run` para probar la carga idempotente en local)."
            )

        print(f"Carga idempotente completada en {dest_label} ({datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}):")
        print(f"{'tabla':<24}{'filas_entrada':>15}{'filas_warehouse':>17}")
        for row in summary:
            print(f"{row['table']:<24}{row['rows_input']:>15}{row['rows_in_warehouse']:>17}")

        report_path = GOLD / "load_report.json"
        report_path.write_text(
            json.dumps({"destination": dest_label, "tables": summary}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return 0
    except LoadError as exc:
        print(f"[ERROR DE CARGA] {exc}", file=sys.stderr)
        return 1