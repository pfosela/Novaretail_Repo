"""Valor diario de cada KPI frente a su objetivo, con racha y alerta. Responsable: Marcos de Andrés Torrejón.

Alerta = el KPI incumple su objetivo `dias_alerta` días seguidos (total de la empresa).
Lógica en _negocio.py; columnas en docs/gold_tablas.md.
"""
from novaretail.gold import _negocio

NAME = "kpi_alertas_diario"
KEY = ["fecha", "kpi"]
SOURCES = ["orders", "sales", "products", "stores"]


def build(silver):
    return _negocio.build_kpi_alertas_diario(silver)
