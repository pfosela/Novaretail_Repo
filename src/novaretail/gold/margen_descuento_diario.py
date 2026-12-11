"""Margen bruto por día, canal, región y % de descuento. Responsable: Marcos de Andrés Torrejón.

A nivel de línea de venta, con la misma fórmula que kpis.margin_by_discount (Entrega 1).
Lógica en _negocio.py; columnas en docs/gold_tablas.md.
"""
from novaretail.gold import _negocio

NAME = "margen_descuento_diario"
KEY = ["fecha", "canal", "region", "descuento_pct"]
SOURCES = ["sales", "products", "stores"]
TOTALS = {"unidades": ("sales", "units")}


def build(silver):
    return _negocio.build_margen_descuento_diario(silver)
