"""Capa gold. Cada tabla es un módulo de este paquete con NAME, KEY, SOURCES y build(silver), y TOTALS opcional.

El pipeline encuentra los módulos solo: para añadir una tabla basta con crear su fichero.
Ver la sección «Cómo se construye una tabla gold» de docs/silver_esquema.md.
"""
from __future__ import annotations

import importlib
import pkgutil
from types import ModuleType

import pandas as pd

from novaretail.silver import SILVER_TABLES, Silver

REQUIRED = ("NAME", "KEY", "SOURCES", "build")


def modules() -> list[ModuleType]:
    """Todos los módulos gold, ordenados por nombre. Falla si a alguno le falta algo obligatorio."""
    found = []
    for info in sorted(pkgutil.iter_modules(__path__), key=lambda m: m.name):
        if info.name.startswith("_"):
            continue
        mod = importlib.import_module(f"{__name__}.{info.name}")
        missing = [a for a in REQUIRED if not hasattr(mod, a)]
        if missing:
            raise AttributeError(f"gold/{info.name}.py: falta {missing}")
        totals = getattr(mod, "TOTALS", {})
        bad_totals = [t for _, (t, _c) in totals.items() if t not in mod.SOURCES]
        if bad_totals:
            raise ValueError(f"gold/{info.name}.py: TOTALS usa tablas que no están en SOURCES: {bad_totals}")
        bad = [s for s in mod.SOURCES if s not in SILVER_TABLES]
        if bad:
            raise ValueError(f"gold/{info.name}.py: SOURCES con tablas que no existen en silver: {bad}")
        found.append(mod)
    names = [m.NAME for m in found]
    dup = {n for n in names if names.count(n) > 1}
    if dup:
        raise ValueError(f"Hay tablas gold con el mismo NAME: {dup}")
    return found


def build_all(silver: Silver) -> dict[str, pd.DataFrame]:
    """Construye todas las tablas gold a partir de silver."""
    out = {}
    for mod in modules():
        df = mod.build(silver)
        if not isinstance(df, pd.DataFrame):
            raise TypeError(f"gold/{mod.NAME}: build() debe devolver un DataFrame")
        out[mod.NAME] = df
    return out
