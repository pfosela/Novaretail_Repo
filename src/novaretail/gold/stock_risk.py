"""Riesgo de rotura de stock por tienda y producto priorizado por margen. Responsable: Dani."""
from __future__ import annotations

import pandas as pd

from novaretail import stock
from novaretail.silver import Silver

NAME = "stock_risk"
KEY = ["store_id", "product_id"]
SOURCES = ["inventory_weekly", "sales", "products"]


def build(silver: Silver) -> pd.DataFrame:
    df = stock.stockout_risk(
        inventory=silver["inventory_weekly"],
        sales=silver["sales"],
        products=silver["products"],
    )
    return df.sort_values(["margin_at_risk_eur", "store_id", "product_id"], ascending=[False, True, True]).reset_index(drop=True)
