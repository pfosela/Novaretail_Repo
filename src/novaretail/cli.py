"""Puntos de entrada reproducibles.

    uv run novaretail generate      # genera data/raw (semilla del grupo)
    uv run novaretail validate      # bronze -> silver: data/clean + data/quarantine + informe
    uv run novaretail external      # fuente externa (Open-Meteo); sin red usa la respuesta guardada
    uv run novaretail external --update-snapshot   # guarda la respuesta de la API en data/snapshots (subir a Git)
    uv run novaretail all           # todo lo anterior (Entrega 1)
    uv run novaretail pipeline      # Entrega 2: generador -> bronze -> silver -> gold
    uv run novaretail lineage       # imprime las tablas de linaje para el README
"""
import argparse
import json
import subprocess
import sys

from novaretail import contracts, ingest
from novaretail.config import CLEAN, DATA, QUARANTINE, ROOT, SEED


def generate(seed: int = SEED, scale: float = 1.0) -> None:
    script = ROOT / "scripts" / "generate_data.py"
    subprocess.run([sys.executable, str(script), "--seed", str(seed), "--scale", str(scale), "--out", str(DATA)],
                   check=True)


def _save(name: str, valid, quarantine) -> None:
    valid.to_parquet(CLEAN / f"{name}.parquet", index=False)
    q = quarantine.copy()
    for c in q.columns:  # la cuarentena guarda el dato tal cual llegó: todo a texto para no fallar al escribir
        if q[c].dtype == object:
            q[c] = q[c].astype("string")
    q.to_parquet(QUARANTINE / f"{name}.parquet", index=False)


def validate() -> int:
    """Valida todos los datasets. Devuelve 1 (y el pipeline se para) si falla alguna regla crítica."""
    CLEAN.mkdir(parents=True, exist_ok=True)
    QUARANTINE.mkdir(parents=True, exist_ok=True)
    products = ingest.load_products()

    # sales primero: sus líneas válidas sirven para conciliar el importe de los pedidos
    sales, sales_q, r_sales = contracts.clean_sales(ingest.load_sales(), products)
    orders, orders_q, r_orders = contracts.clean_orders(ingest.load_orders(), sales, sales_q)
    events, events_q, r_events = contracts.clean_events(ingest.load_events())
    inv, inv_q, r_inv = contracts.clean_inventory(ingest.load_inventory())

    reports = [r_orders, r_sales, r_events, r_inv]
    for name, v, q in [("orders", orders, orders_q), ("sales", sales, sales_q),
                       ("fulfilment_events", events, events_q), ("inventory_weekly", inv, inv_q)]:
        _save(name, v, q)
    # dimensiones: se copian a silver tal cual (no tienen errores inyectados)
    products.to_parquet(CLEAN / "products.parquet", index=False)
    ingest.load_stores().to_parquet(CLEAN / "stores.parquet", index=False)
    ingest.load_customers().to_parquet(CLEAN / "customers.parquet", index=False)

    (CLEAN / "quality_report.json").write_text(
        json.dumps([r.to_dict() for r in reports], ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"{'dataset':<20}{'entrada':>10}{'válidas':>10}{'cuarentena':>12}{'%':>7}")
    for r in reports:
        print(f"{r.dataset:<20}{r.rows_in:>10}{r.rows_valid:>10}{r.rows_quarantined:>12}{r.quarantine_rate:>7.1%}")
    critical = [(r.dataset, c) for r in reports for c in r.critical]
    if critical:
        for ds, c in critical:
            print(f"[CRÍTICO] {ds}: {c}", file=sys.stderr)
        print("Pipeline detenido: hay reglas críticas incumplidas.", file=sys.stderr)
        return 1
    print("Informe completo en data/clean/quality_report.json")
    return 0


def external(update_snapshot: bool = False) -> int:
    from novaretail.external_api import SNAPSHOT, ExternalSourceError, load_weather, save_snapshot
    if update_snapshot:
        try:
            bundle = save_snapshot()
        except ExternalSourceError as exc:
            print(f"[error] {exc}", file=sys.stderr)
            return 1
        print(f"Respuesta guardada en {SNAPSHOT.relative_to(ROOT)} ({len(bundle['cities'])} ciudades, "
              f"{bundle['start_date']} a {bundle['end_date']}). Subidla a Git.")
        return 0
    try:
        df, origin = load_weather()
    except ExternalSourceError as exc:
        print(f"[aviso] fuente externa no disponible: {exc}", file=sys.stderr)
        return 0  # no es crítica para el resto del pipeline
    print(f"meteorología: {len(df)} registros ({origin})")
    return 0


def main() -> None:
    ap = argparse.ArgumentParser(prog="novaretail")
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate")
    g.add_argument("--seed", type=int, default=SEED)
    g.add_argument("--scale", type=float, default=1.0)
    sub.add_parser("validate")
    e = sub.add_parser("external")
    e.add_argument("--update-snapshot", action="store_true",
                   help="descarga de la API y guarda la respuesta en data/snapshots (para usar sin red)")
    sub.add_parser("all")
    p = sub.add_parser("pipeline")
    p.add_argument("--no-generate", action="store_true", help="no regenera los datos (usa los de data/raw)")
    sub.add_parser("lineage")
    ld = sub.add_parser("load")
    ld.add_argument("--dry-run", action="store_true", help="prueba carga idempotente en DuckDB local")
    args = ap.parse_args()
    if args.cmd == "generate":
        generate(args.seed, args.scale)
    elif args.cmd == "validate":
        sys.exit(validate())
    elif args.cmd == "external":
        sys.exit(external(args.update_snapshot))
    elif args.cmd == "pipeline":
        from novaretail.pipeline import run
        sys.exit(run(regenerate=not args.no_generate))
    elif args.cmd == "lineage":
        from novaretail.silver import lineage_markdown
        print(lineage_markdown())
    elif args.cmd == "load":
        from novaretail.load import run as run_load
        sys.exit(run_load(dry_run=args.dry_run))
    elif args.cmd == "all":
        generate()
        code = validate()
        if code:
            sys.exit(code)
        sys.exit(external())


if __name__ == "__main__":
    main()
