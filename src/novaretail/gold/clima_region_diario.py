"""Gold de la fuente externa: clima diario por región unido a la demanda. Responsable: Marcos de Andrés Torrejón.

``clima_region_diario``: una fila por fecha x región con el clima medio de las ciudades con tienda de
esa región (Open-Meteo, ya validado por el contrato de ``external_api``) y los pedidos e ingresos del día.
Es la tabla de entrada del modelo de demanda de la Entrega 3: ¿cuánto cambian los pedidos en tienda y
online un día de lluvia o de calor en cada región?

Necesita en silver: ``external_weather`` (city, day, temp_max_c, temp_min_c, precipitation_mm),
``stores`` (city -> region) y ``orders``.
"""
from __future__ import annotations

from collections.abc import Mapping

import pandas as pd

from novaretail.kpis import prepare_orders

NAME = "clima_region_diario"
KEY = ["fecha", "region"]
SOURCES = ["external_weather", "stores", "orders"]
# Sin TOTALS: solo entran los días y regiones con clima, así que no reparte todo silver.

DIA_LLUVIA_MM = 1.0   # umbral habitual de "día de lluvia" en climatología (>= 1 mm)
DIA_CALOR_C = 32.0    # temperatura máxima a partir de la cual se marca "día de calor" (supuesto del grupo)


def build(silver: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    w = silver["external_weather"].copy()
    w["fecha"] = pd.to_datetime(w["day"]).dt.normalize()
    city_region = silver["stores"][["city", "region"]].drop_duplicates()
    w = w.merge(city_region, left_on="city", right_on="city", how="inner")
    w["llueve"] = w["precipitation_mm"] >= DIA_LLUVIA_MM
    clima = (w.groupby(["fecha", "region"])
             .agg(ciudades=("city", "nunique"),
                  temp_max_media_c=("temp_max_c", "mean"),
                  temp_min_media_c=("temp_min_c", "mean"),
                  precipitacion_media_mm=("precipitation_mm", "mean"),
                  ciudades_con_lluvia=("llueve", "sum"))
             .reset_index())
    clima["dia_lluvia"] = clima["ciudades_con_lluvia"] * 2 >= clima["ciudades"]   # llueve en la mitad o más
    clima["dia_calor"] = clima["temp_max_media_c"] >= DIA_CALOR_C

    o = prepare_orders(silver["orders"], silver["stores"])
    o["fecha"] = o["created_ts"].dt.normalize()
    o["online"] = o["channel"] != "tienda"
    dem = (o.groupby(["fecha", "region"])
           .agg(pedidos=("order_id", "nunique"),
                pedidos_tienda=("online", lambda s: int((~s).sum())),
                pedidos_online=("online", "sum"),
                ingresos_eur=("revenue_eur", "sum"))
           .reset_index())

    out = clima.merge(dem, on=["fecha", "region"], how="left")
    for c in ["pedidos", "pedidos_tienda", "pedidos_online"]:
        out[c] = out[c].fillna(0).astype(int)
    out["ingresos_eur"] = out["ingresos_eur"].fillna(0.0)
    for c in ["temp_max_media_c", "temp_min_media_c", "precipitacion_media_mm"]:
        out[c] = out[c].round(2)
    out["ciudades_con_lluvia"] = out["ciudades_con_lluvia"].astype(int)
    return out.sort_values(["fecha", "region"]).reset_index(drop=True)
