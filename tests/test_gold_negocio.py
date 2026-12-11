"""Tests unitarios de las tablas gold de negocio y de clima (Marcos). Usan datos mínimos inventados:
no necesitan ejecutar el pipeline ni conectarse al warehouse."""
import pandas as pd
import pytest

from novaretail import gold, kpis
from novaretail.gold import _negocio as negocio
from novaretail.gold import clima_region_diario as clima


@pytest.fixture
def silver():
    orders = pd.DataFrame({
        "order_id": ["A", "B", "C", "D", "E"],
        "customer_id": ["C1"] * 5,
        "store": ["S001", "S001", "S002", "S002", "S001"],
        "channel": ["web", "web", "tienda", "app", "marketplace"],
        "created_ts": pd.to_datetime(["2025-03-03 10:00", "2025-03-03 12:00", "2025-03-03 13:00",
                                      "2025-03-04 09:00", "2025-03-04 10:00"]),
        "promised_ts": pd.to_datetime(["2025-03-06 10:00", "2025-03-06 12:00", "2025-03-03 13:00",
                                       "2025-03-07 09:00", "2025-03-08 10:00"]),
        "delivered_ts": pd.to_datetime(["2025-03-05 10:00", "2025-03-07 12:00", "2025-03-03 13:00", None,
                                        "2025-03-07 10:00"]),
        "status": ["delivered", "returned", "delivered", "cancelled", "delivered"],
        "revenue_eur": [100.0, 50.0, 20.0, 30.0, 80.0],
        "variable_cost_eur": [70.0, 40.0, 10.0, 3.0, 60.0],
    })
    sales = pd.DataFrame({
        "sale_id": ["L1", "L2", "L3", "L4", "L5", "L6"],
        "order_id": ["A", "A", "B", "C", "D", "E"],
        "sale_ts": pd.to_datetime(["2025-03-03 10:00"] * 4 + ["2025-03-04 09:00", "2025-03-04 10:00"]),
        "product_id": ["P1"] * 6,
        "store_id": ["S001", "S001", "S001", "S002", "S002", "S001"],
        "customer_id": ["C1"] * 6,
        "channel": ["web", "web", "web", "tienda", "app", "marketplace"],
        "units": [1, 1, 1, 1, 1, 2],
        "unit_price_eur": [50.0, 50.0, 50.0, 20.0, 30.0, 40.0],
        "discount_pct": [0, 10, 20, 0, 40, 0],
    })
    products = pd.DataFrame({"product_id": ["P1"], "unit_cost_eur": [15.0]})
    stores = pd.DataFrame({"store_id": ["S001", "S002"], "region": ["Norte", "Sur"],
                           "city": ["Bilbao", "Sevilla"]})
    weather = pd.DataFrame({
        "city": ["Bilbao", "Sevilla", "Bilbao", "Sevilla"],
        "day": pd.to_datetime(["2025-03-03", "2025-03-03", "2025-03-04", "2025-03-04"]),
        "temp_max_c": [14.0, 33.0, 15.0, 25.0], "temp_min_c": [8.0, 18.0, 9.0, 12.0],
        "precipitation_mm": [6.0, 0.0, 0.2, 0.0],
    })
    return {"orders": orders, "sales": sales, "products": products, "stores": stores, "external_weather": weather}


def test_nivel_descuento():
    s = negocio.nivel_descuento(pd.Series([0, 5, 15, 20, 30, 50, None]))
    assert s.tolist() == ["0%", "5-15%", "5-15%", "20%", "30-50%", "30-50%", "sin_lineas"]


def test_kpi_pedidos_cuadra_con_silver(silver):
    g = negocio.build_kpi_pedidos_diario(silver)
    assert g["pedidos"].sum() == len(silver["orders"])
    assert g["ingresos_eur"].sum() == pytest.approx(silver["orders"]["revenue_eur"].sum())
    assert g["ingresos_netos_eur"].sum() == pytest.approx(200.0)          # sin el devuelto ni el cancelado
    assert not g.duplicated(["fecha", "canal", "region", "nivel_descuento"]).any()


def test_nivel_descuento_del_pedido_es_el_maximo_de_sus_lineas(silver):
    g = negocio.build_kpi_pedidos_diario(silver).set_index("canal")
    assert g.loc["web"].set_index("nivel_descuento")["pedidos"].to_dict() == {"5-15%": 1, "20%": 1}
    assert g.loc["app", "nivel_descuento"] == "30-50%"


def test_entregas_excluye_tienda_y_calcula_puntualidad(silver):
    e = negocio.build_entregas_diario(silver)
    assert "tienda" not in set(e["canal"])
    total = e[(e["canal"] == "TODOS") & (e["region"] == "TODOS")]
    assert total["entregas"].sum() == 3                                    # A, B y E (D cancelado, C tienda)
    assert total["entregas_a_tiempo"].sum() == 2                           # B llega un día tarde
    dia = total.set_index("fecha_entrega").loc[pd.Timestamp("2025-03-07")]
    assert dia["p50_horas"] == pytest.approx((96 + 72) / 2)               # B: 96 h, E: 72 h


def test_margen_descuento_igual_que_entrega_1(silver):
    g = negocio.build_margen_descuento_diario(silver)
    ref = kpis.margin_by_discount(silver["sales"], silver["products"])
    assert g["ingreso_eur"].sum() == pytest.approx(ref["ingreso"].sum())
    assert g["margen_bruto_eur"].sum() == pytest.approx((ref["ingreso"] - ref["coste"]).sum())
    assert set(g["nivel_descuento"]) <= set(negocio.NIVELES_DESCUENTO)


def test_racha_de_incumplimiento():
    fails = pd.Series([False, True, True, False, True, True, True])
    assert negocio._streak(fails).tolist() == [0, 1, 2, 0, 1, 2, 3]


def test_alertas_tienen_objetivo_y_regla(silver):
    a = negocio.build_kpi_alertas_diario(silver)
    assert set(a["kpi"]) <= {o["kpi"] for o in negocio.OBJETIVOS}
    assert a["objetivo"].notna().all()
    assert (a["alerta"] == (a["racha_incumplimiento"] >= a["dias_alerta"])).all()
    canc = a[a["kpi"] == "tasa_cancelacion"].set_index("fecha")["valor"]
    assert canc.loc[pd.Timestamp("2025-03-04")] == pytest.approx(0.5)     # D cancelado de 2 pedidos


def test_clima_region_une_clima_y_demanda(silver):
    c = clima.build(silver).set_index(["fecha", "region"])
    norte = c.loc[(pd.Timestamp("2025-03-03"), "Norte")]
    assert bool(norte["dia_lluvia"]) and norte["pedidos"] == 2 and norte["pedidos_online"] == 2
    sur = c.loc[(pd.Timestamp("2025-03-03"), "Sur")]
    assert bool(sur["dia_calor"]) and sur["pedidos_tienda"] == 1
    assert c["pedidos"].sum() == len(silver["orders"])


MIS_TABLAS = {"kpi_pedidos_diario", "entregas_diario", "margen_descuento_diario", "kpi_objetivos",
              "kpi_alertas_diario", "clima_region_diario"}


def test_mis_tablas_siguen_la_convencion_de_gold(silver):
    """Cada módulo construye su tabla con la clave única y los TOTALS que declara (como hace el pipeline)."""
    mods = {m.NAME: m for m in gold.modules() if m.NAME in MIS_TABLAS}
    assert set(mods) == MIS_TABLAS
    for name, mod in mods.items():
        df = mod.build(silver)
        assert len(df) > 0, name
        assert not df.duplicated(subset=list(mod.KEY)).any(), f"{name}: clave duplicada"
        assert not df[list(mod.KEY)].isna().any().any(), f"{name}: clave nula"
        for gcol, (stable, scol) in getattr(mod, "TOTALS", {}).items():
            assert df[gcol].sum() == pytest.approx(silver[stable][scol].sum(), abs=0.01), f"{name}.{gcol}"
