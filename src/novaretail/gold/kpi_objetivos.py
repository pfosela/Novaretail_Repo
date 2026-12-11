"""Objetivo y regla de alerta de cada KPI. Responsable: Marcos de Andrés Torrejón.

No depende de los datos: los objetivos están en _negocio.OBJETIVOS.
Lógica en _negocio.py; columnas en docs/gold_tablas.md.
"""
from novaretail.gold import _negocio

NAME = "kpi_objetivos"
KEY = ["kpi"]
SOURCES = []


def build(silver):
    return _negocio.build_kpi_objetivos(silver)
