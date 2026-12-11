"""Tickets de soporte clasificados por categoría y prioridad (datos personales seudonimizados). Responsable: Dani."""
from __future__ import annotations

import pandas as pd

from novaretail.silver import Silver

NAME = "tickets_support"
KEY = ["ticket_id"]
SOURCES = ["tickets"]


def _classify_category(text: str) -> str:
    t = text.lower()
    if any(k in t for k in ("retras", "lleg", "envío", "envio", "repart", "transport", "paquete", "entreg")):
        return "entrega_y_envio"
    if any(k in t for k in ("devol", "reembols", "abono", "cambi", "defect", "roto", "dañad")):
        return "devoluciones_y_reembolsos"
    if any(k in t for k in ("factur", "cobro", "cargo", "pag", "tarjeta", "precio", "descuent", "cupón", "cupon")):
        return "facturacion_y_pagos"
    if any(k in t for k in ("stock", "talla", "disponib", "agotad", "producto", "catálogo", "catalogo")):
        return "producto_y_stock"
    return "consulta_general"


def _classify_priority(text: str, category: str) -> str:
    t = text.lower()
    if any(k in t for k in ("urgente", "inmediat", "reclam", "denunci", "consumo", "doble cobro", "estafa", "roto", "dañad")):
        return "alta"
    if category in ("entrega_y_envio", "devoluciones_y_reembolsos", "facturacion_y_pagos"):
        return "media"
    return "baja"


def build(silver: Silver) -> pd.DataFrame:
    df = silver["tickets"].copy()
    texts = df["text_masked"].fillna("").astype(str)
    df["category"] = texts.map(_classify_category)
    df["priority"] = [
        _classify_priority(txt, cat) for txt, cat in zip(texts, df["category"])
    ]
    df["is_linked_customer"] = df["customer_id"].notna()
    cols = [
        "ticket_id", "created_ts", "channel", "customer_id",
        "is_linked_customer", "category", "priority", "text_masked",
    ]
    return df[cols].sort_values(["created_ts", "ticket_id"]).reset_index(drop=True)
