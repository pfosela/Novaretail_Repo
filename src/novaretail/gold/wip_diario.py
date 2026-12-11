"""WIP diario de pedidos activos (excluyendo cancelados). Responsable: Dani."""
from __future__ import annotations

import pandas as pd

from novaretail import flow
from novaretail.silver import Silver

NAME = "wip_diario"
KEY = ["day"]
SOURCES = ["fulfilment_events", "orders"]


def build(silver: Silver) -> pd.DataFrame:
    wip = flow.daily_wip(silver["fulfilment_events"], orders=silver["orders"])
    wip = wip.rename(columns={"date": "day"})
    return wip.sort_values("day").reset_index(drop=True)
