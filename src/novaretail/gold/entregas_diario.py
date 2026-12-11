"""Puntualidad y P50/P90 de entrega online por día de entrega. Responsable: Marcos de Andrés Torrejón.

Filas 'TODOS' = total del día, por canal o por región (los percentiles no se pueden sumar).
Sin TOTALS: solo entran los pedidos online entregados.
Lógica en _negocio.py; columnas en docs/gold_tablas.md.
"""
from novaretail.gold import _negocio

NAME = "entregas_diario"
KEY = ["fecha_entrega", "canal", "region"]
SOURCES = ["orders", "stores"]


def build(silver):
    return _negocio.build_entregas_diario(silver)
