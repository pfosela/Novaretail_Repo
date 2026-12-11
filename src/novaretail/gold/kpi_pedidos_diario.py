"""KPIs diarios de pedidos por canal, región y nivel de descuento. Responsable: Marcos de Andrés Torrejón.

Volumen, ingresos, margen de contribución, devoluciones y cancelaciones.
Solo columnas sumables: las tasas se calculan en el dashboard (numerador / denominador).
Lógica en _negocio.py; columnas en docs/gold_tablas.md.
"""
from novaretail.gold import _negocio

NAME = "kpi_pedidos_diario"
KEY = ["fecha", "canal", "region", "nivel_descuento"]
SOURCES = ["orders", "sales", "stores"]
TOTALS = {"ingresos_eur": ("orders", "revenue_eur"), "coste_variable_eur": ("orders", "variable_cost_eur")}


def build(silver):
    return _negocio.build_kpi_pedidos_diario(silver)
