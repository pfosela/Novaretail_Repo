"""Lógica común de las tablas gold de negocio. Responsable: Marcos de Andrés Torrejón.

El guion bajo del nombre hace que ``gold.modules()`` no lo trate como tabla. Cada tabla es un módulo
de este paquete con NAME, KEY, SOURCES, TOTALS y ``build(silver)`` (convención de Pablo en
docs/silver_esquema.md) que llama a una función de aquí:

* ``kpi_pedidos_diario``      fecha x canal x región x nivel de descuento. Volumen, ingresos, margen,
                              devoluciones y cancelaciones. Solo columnas sumables.
* ``entregas_diario``         fecha de entrega x canal x región (con filas 'TODOS'). Puntualidad y
                              P50/P90 de las horas hasta la entrega, solo pedidos online.
* ``margen_descuento_diario`` fecha x canal x región x % de descuento (líneas de venta). Margen bruto.
* ``kpi_objetivos``           un KPI por fila: objetivo, sentido y regla de alerta.
* ``kpi_alertas_diario``      fecha x KPI: valor del día, objetivo, racha de incumplimiento y alerta.

Definiciones iguales a las de la Entrega 1 (``novaretail.kpis``): se reutiliza ``prepare_orders`` para
que el dashboard y la memoria den las mismas cifras.

Decisiones:

* Las tablas de pedidos y de margen solo guardan sumas y recuentos: así se pueden agregar por cualquier
  combinación de canal, región o semana sin errores. Las tasas se calculan después (numerador / denominador).
* Los importes no se redondean: la regla crítica TOTALS del pipeline compara la suma de gold con la de
  silver al céntimo, y redondear 28.000 filas la descuadraría. Se redondea al mostrar (dashboard).
* Los percentiles no se pueden sumar, por eso ``entregas_diario`` los guarda ya calculados para el
  total del día, por canal y por región (filas 'TODOS').
* Las entregas se fechan por el día de entrega, no por el de creación: así el P90 de un día no cambia
  después y no está sesgado por los pedidos que aún no han llegado.
* El canal tienda se excluye de los KPI de entrega: su entrega es inmediata (0 h) y maquillaría el P90.
"""
from __future__ import annotations

from collections.abc import Mapping

import numpy as np
import pandas as pd

from novaretail.kpis import prepare_orders

TODOS = "TODOS"
CANAL_TIENDA = "tienda"
ESTADOS_NETOS_EXCLUIDOS = ["returned", "cancelled"]
ESTADOS_EN_CURSO = ["shipped", "processing", "pending"]
NIVELES_DESCUENTO = ["0%", "5-15%", "20%", "30-50%"]   # la Entrega 1 mostró margen nulo o negativo desde el 30 %
SIN_LINEAS = "sin_lineas"

# Objetivos de cada KPI. Propuestos por el grupo a partir de la Entrega 1 y del compromiso de entrega
# (72 h en web y app, 96 h en marketplace); a validar con cada responsable antes del dashboard (sesión 11).
# Calibrados con los datos de 2025-2026 para que la alerta avise de problemas sostenidos y no salte a diario:
# puntualidad 85 % (hoy 84 %; la meta a medio plazo es 90 %), margen 20 % (media anual 20,8 %, cae en
# rebajas) y descuento alto 15 % (3 % fuera de rebajas, 16-20 % en enero y julio).
# sentido = "min": el valor debe ser >= objetivo · "max": el valor debe ser <= objetivo.
OBJETIVOS = [
    dict(kpi="puntualidad_online", descripcion="Entregas online dentro de la fecha prometida / entregas online",
         tipo="leading", proceso="Entrega", responsable="Operaciones", unidad="ratio",
         objetivo=0.85, sentido="min", dias_alerta=3, tabla_gold="entregas_diario"),
    dict(kpi="p90_entrega_horas", descripcion="Percentil 90 de horas entre creación y entrega (online)",
         tipo="leading", proceso="Entrega", responsable="Operaciones", unidad="horas",
         objetivo=96.0, sentido="max", dias_alerta=3, tabla_gold="entregas_diario"),
    dict(kpi="tasa_cancelacion", descripcion="Pedidos cancelados / pedidos creados",
         tipo="leading", proceso="Pedido", responsable="Operaciones", unidad="ratio",
         objetivo=0.025, sentido="max", dias_alerta=3, tabla_gold="kpi_pedidos_diario"),
    dict(kpi="peso_descuento_alto", descripcion="Ingresos de líneas con descuento >= 30 % / ingresos de líneas",
         tipo="guardrail", proceso="Pedido", responsable="Comercial", unidad="ratio",
         objetivo=0.15, sentido="max", dias_alerta=7, tabla_gold="margen_descuento_diario"),
    dict(kpi="tasa_devolucion", descripcion="Pedidos devueltos / (entregados + devueltos)",
         tipo="guardrail", proceso="Entrega", responsable="Comercial / Operaciones", unidad="ratio",
         objetivo=0.12, sentido="max", dias_alerta=7, tabla_gold="kpi_pedidos_diario"),
    dict(kpi="margen_contribucion_pct", descripcion="Margen de contribución neto / ingresos netos",
         tipo="lagging", proceso="Pedido", responsable="Dirección / Finanzas", unidad="ratio",
         objetivo=0.20, sentido="min", dias_alerta=7, tabla_gold="kpi_pedidos_diario"),
]


# Utilidades

def nivel_descuento(pct: pd.Series) -> pd.Series:
    """% de descuento -> nivel: 0 %, 5-15 %, 20 %, 30-50 %. Sin dato -> 'sin_lineas'."""
    bins = pd.cut(pct, bins=[-0.5, 0.5, 15.5, 25.5, 100.5], labels=NIVELES_DESCUENTO)
    return bins.astype("string").fillna(SIN_LINEAS)


def _orders(silver: Mapping[str, pd.DataFrame], with_discount: bool = True) -> pd.DataFrame:
    """Pedidos de silver con región, fecha y nivel de descuento del pedido (el máximo de sus líneas)."""
    o = prepare_orders(silver["orders"], silver["stores"])
    if with_discount:
        max_disc = silver["sales"].groupby("order_id")["discount_pct"].max()
        o["nivel_descuento"] = nivel_descuento(o["order_id"].map(max_disc))
    o["fecha"] = o["created_ts"].dt.normalize()
    return o.rename(columns={"channel": "canal"})


def _online_deliveries(silver: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    o = _orders(silver, with_discount=False)
    d = o[(o["canal"] != CANAL_TIENDA) & o["delivered_ts"].notna()].copy()
    d["horas_entrega"] = (d["delivered_ts"] - d["created_ts"]).dt.total_seconds() / 3600
    d["a_tiempo"] = d["delivered_ts"] <= d["promised_ts"]
    d["fecha_entrega"] = d["delivered_ts"].dt.normalize()
    return d


# Tablas gold

def build_kpi_pedidos_diario(silver: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    """Una fila por fecha de creación x canal x región x nivel de descuento. Solo sumas y recuentos."""
    o = _orders(silver)
    neto = ~o["status"].isin(ESTADOS_NETOS_EXCLUIDOS)
    o = o.assign(
        ingresos_netos_eur=o["revenue_eur"].where(neto, 0.0),
        margen_neto_eur=o["margin_eur"].where(neto, 0.0),
        pedidos_entregados=(o["status"] == "delivered").astype(int),
        pedidos_devueltos=(o["status"] == "returned").astype(int),
        pedidos_cancelados=(o["status"] == "cancelled").astype(int),
        pedidos_en_curso=o["status"].isin(ESTADOS_EN_CURSO).astype(int),
    )
    g = (o.groupby(["fecha", "canal", "region", "nivel_descuento"], observed=True)
         .agg(pedidos=("order_id", "nunique"),
              ingresos_eur=("revenue_eur", "sum"),
              ingresos_netos_eur=("ingresos_netos_eur", "sum"),
              coste_variable_eur=("variable_cost_eur", "sum"),
              margen_contribucion_eur=("margin_eur", "sum"),
              margen_neto_eur=("margen_neto_eur", "sum"),
              pedidos_entregados=("pedidos_entregados", "sum"),
              pedidos_devueltos=("pedidos_devueltos", "sum"),
              pedidos_cancelados=("pedidos_cancelados", "sum"),
              pedidos_en_curso=("pedidos_en_curso", "sum"))
         .reset_index())
    return g


def _delivery_stats(d: pd.DataFrame) -> pd.Series:
    h = d["horas_entrega"]
    return pd.Series({
        "entregas": len(d),
        "entregas_a_tiempo": int(d["a_tiempo"].sum()),
        "puntualidad": d["a_tiempo"].mean(),
        "p50_horas": h.quantile(0.50),
        "p90_horas": h.quantile(0.90),
    })


def build_entregas_diario(silver: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    """Puntualidad y P50/P90 de entrega (online) por día de entrega: total, por canal y por región."""
    d = _online_deliveries(silver)
    parts = []
    for keys in (["fecha_entrega"], ["fecha_entrega", "canal"], ["fecha_entrega", "region"]):
        p = d.groupby(keys).apply(_delivery_stats, include_groups=False).reset_index()
        for col in ("canal", "region"):
            if col not in p.columns:
                p[col] = TODOS
        parts.append(p)
    out = pd.concat(parts, ignore_index=True)[["fecha_entrega", "canal", "region", "entregas",
                                               "entregas_a_tiempo", "puntualidad", "p50_horas", "p90_horas"]]
    out[["entregas", "entregas_a_tiempo"]] = out[["entregas", "entregas_a_tiempo"]].astype(int)
    out[["puntualidad"]] = out[["puntualidad"]].round(4)
    out[["p50_horas", "p90_horas"]] = out[["p50_horas", "p90_horas"]].round(2)
    return out.sort_values(["fecha_entrega", "canal", "region"]).reset_index(drop=True)


def build_margen_descuento_diario(silver: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    """Margen bruto (antes de logística) por fecha x canal x región x % de descuento, a nivel de línea.

    Misma fórmula que ``kpis.margin_by_discount`` de la Entrega 1.
    """
    s = silver["sales"].merge(silver["products"][["product_id", "unit_cost_eur"]], on="product_id", how="left")
    s = s.merge(silver["stores"][["store_id", "region"]], on="store_id", how="left")
    s["region"] = s["region"].fillna("(sin región)")
    s["fecha"] = pd.to_datetime(s["sale_ts"]).dt.normalize()
    s["ingreso_eur"] = s["unit_price_eur"] * s["units"] * (1 - s["discount_pct"] / 100)
    s["coste_producto_eur"] = s["unit_cost_eur"] * s["units"]
    g = (s.rename(columns={"channel": "canal", "discount_pct": "descuento_pct"})
         .groupby(["fecha", "canal", "region", "descuento_pct"])
         .agg(lineas=("sale_id", "size"), unidades=("units", "sum"),
              ingreso_eur=("ingreso_eur", "sum"), coste_producto_eur=("coste_producto_eur", "sum"))
         .reset_index())
    g["margen_bruto_eur"] = g["ingreso_eur"] - g["coste_producto_eur"]
    g.insert(4, "nivel_descuento", nivel_descuento(g["descuento_pct"]))
    return g


def build_kpi_objetivos(silver: Mapping[str, pd.DataFrame] | None = None) -> pd.DataFrame:
    """Tabla de objetivos (no depende de los datos; recibe silver solo para seguir la interfaz común)."""
    return pd.DataFrame(OBJETIVOS)


def _daily_values(silver: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    """Valor diario de cada KPI con alerta, para el total de la empresa. Formato largo: fecha, kpi, valor."""
    ped = build_kpi_pedidos_diario(silver).groupby("fecha").sum(numeric_only=True)
    ent = build_entregas_diario(silver)
    ent = ent[(ent["canal"] == TODOS) & (ent["region"] == TODOS)].set_index("fecha_entrega")
    mar = build_margen_descuento_diario(silver)
    alto = mar[mar["nivel_descuento"] == "30-50%"].groupby("fecha")["ingreso_eur"].sum()
    total = mar.groupby("fecha")["ingreso_eur"].sum()

    def safe(num, den):
        return (num / den.replace(0, np.nan)).astype(float)

    series = {
        "puntualidad_online": ent["puntualidad"],
        "p90_entrega_horas": ent["p90_horas"],
        "tasa_cancelacion": safe(ped["pedidos_cancelados"], ped["pedidos"]),
        "peso_descuento_alto": safe(alto.reindex(total.index, fill_value=0.0), total),
        "tasa_devolucion": safe(ped["pedidos_devueltos"], ped["pedidos_entregados"] + ped["pedidos_devueltos"]),
        "margen_contribucion_pct": safe(ped["margen_neto_eur"], ped["ingresos_netos_eur"]),
    }
    frames = []
    for kpi, s in series.items():
        f = s.rename("valor").rename_axis("fecha").reset_index()
        f["kpi"] = kpi
        frames.append(f)
    return pd.concat(frames, ignore_index=True)


def _streak(fails: pd.Series) -> pd.Series:
    """Días consecutivos incumpliendo, contando el actual (0 si el día cumple)."""
    block = (~fails).cumsum()
    return fails.astype(int).groupby(block).cumsum()


def build_kpi_alertas_diario(silver: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    """Una fila por fecha x KPI: valor, objetivo, si cumple, racha de días incumpliendo y si salta la alerta.

    Regla de alerta: el KPI incumple su objetivo ``dias_alerta`` días seguidos (p. ej. P90 > 96 h tres días).
    La racha cuenta días con dato: los domingos no hay entregas y no rompen ni alargan la racha.
    """
    v = _daily_values(silver).merge(build_kpi_objetivos(), on="kpi", how="left")
    v = v.dropna(subset=["valor"]).sort_values(["kpi", "fecha"]).reset_index(drop=True)
    v["cumple"] = np.where(v["sentido"] == "min", v["valor"] >= v["objetivo"], v["valor"] <= v["objetivo"])
    v["racha_incumplimiento"] = v.groupby("kpi", group_keys=False)["cumple"].apply(lambda c: _streak(~c))
    v["alerta"] = v["racha_incumplimiento"] >= v["dias_alerta"]
    v["valor"] = v["valor"].round(4)
    cols = ["fecha", "kpi", "valor", "objetivo", "sentido", "cumple", "racha_incumplimiento", "dias_alerta",
            "alerta", "tipo", "responsable"]
    return v[cols]
