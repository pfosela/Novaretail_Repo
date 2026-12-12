"""Tiempos por etapa del fulfilment (P50 y P90 por almacén, transportista y mes). Responsable: Dani."""
from __future__ import annotations

import pandas as pd

from novaretail import flow
from novaretail.silver import Silver

NAME = "fulfilment_stages"
KEY = ["warehouse", "carrier", "month"]
SOURCES = ["fulfilment_events"]


def build(silver: Silver) -> pd.DataFrame:
    durations = flow.stage_durations(silver["fulfilment_events"])
    df = flow.percentiles(durations, by=["warehouse", "carrier", "month"])
    df["warehouse"] = df["warehouse"].fillna("UNKNOWN")
    df["carrier"] = df["carrier"].fillna("UNKNOWN")
    df["month"] = df["month"].fillna("UNKNOWN")
    return df.sort_values(["month", "warehouse", "carrier"]).reset_index(drop=True)
