"""Retención de clientes por cohorte de alta y canal de adquisición. Responsable: Dani."""
from __future__ import annotations

import pandas as pd

from novaretail import cohorts
from novaretail.silver import Silver

NAME = "cohorts_retention"
KEY = ["acquisition_channel", "cohort_month", "month_offset"]
SOURCES = ["orders", "customers"]


def build(silver: Silver) -> pd.DataFrame:
    orders = silver["orders"]
    customers = silver["customers"]

    mat = cohorts.retention_matrix(orders, customers, by="acquisition_channel")
    long_df = (
        mat.stack(future_stack=True)
        .rename("retention_pct")
        .reset_index()
    )
    long_df["month_offset"] = long_df["month_offset"].astype(int)

    cust = customers.copy()
    cust["cohort_month"] = pd.to_datetime(cust["signup_date"]).dt.to_period("M").astype(str)
    sizes = (
        cust.groupby(["acquisition_channel", "cohort_month"])["customer_id"]
        .nunique()
        .rename("cohort_size")
        .reset_index()
    )

    out = long_df.merge(sizes, on=["acquisition_channel", "cohort_month"], how="left")
    cols = ["acquisition_channel", "cohort_month", "cohort_size", "month_offset", "retention_pct"]
    return out[cols].sort_values(["acquisition_channel", "cohort_month", "month_offset"]).reset_index(drop=True)
