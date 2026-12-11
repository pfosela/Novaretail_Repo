"""Fuente externa: contrato del dataset y respuesta guardada cuando la API no responde."""
import json
from datetime import date

import pandas as pd
import pytest

from novaretail import external_api as ea

START, END = date(2025, 1, 1), date(2025, 1, 3)


def _payload(n_days=3, tmax=12.0):
    days = [d.strftime("%Y-%m-%d") for d in pd.date_range(START, periods=n_days)]
    return {"daily": {"time": days, "temperature_2m_max": [tmax] * n_days,
                      "temperature_2m_min": [4.0] * n_days, "precipitation_sum": [0.5] * n_days}}


def _bundle(**kw):
    return {"source": "test", "retrieved_at": "2026-12-01T00:00:00+00:00", "start_date": START.isoformat(),
            "end_date": END.isoformat(), "daily": ea.DAILY_VARS,
            "cities": {c: _payload(**kw) for c in ea.CITIES}}


def test_bundle_valido_no_tiene_problemas_criticos():
    df = ea.payloads_to_frame(_bundle())
    assert len(df) == 3 * len(ea.CITIES)
    assert ea.critical_issues(df, START, END) == []


def test_falta_una_ciudad_es_critico():
    b = _bundle()
    del b["cities"]["Madrid"]
    issues = ea.critical_issues(ea.payloads_to_frame(b), START, END)
    assert any("Madrid" in i for i in issues)


def test_calendario_incompleto_es_critico():
    df = ea.payloads_to_frame(_bundle(n_days=2))
    assert any("calendario incompleto" in i for i in ea.critical_issues(df, START, END))


def test_clave_duplicada_incumple_el_contrato():
    df = ea.payloads_to_frame(_bundle())
    df = pd.concat([df, df.head(1)], ignore_index=True)
    assert any("contrato" in i for i in ea.critical_issues(df, START, END))


def test_sin_api_usa_la_respuesta_guardada(tmp_path, monkeypatch):
    snap = tmp_path / "open_meteo_archive.json"
    snap.write_text(json.dumps(_bundle()), encoding="utf-8")
    monkeypatch.setattr(ea, "SNAPSHOT", snap)
    monkeypatch.setattr(ea, "RAW", tmp_path / "raw")
    monkeypatch.setattr(ea, "RAW_RESPONSE", tmp_path / "raw" / "resp.json")
    monkeypatch.setattr(ea, "CACHE", tmp_path / "raw" / "weather.parquet")

    def no_network(*a, **k):
        raise ea.ExternalSourceError("sin red")

    monkeypatch.setattr(ea, "_get", no_network)
    df, origin = ea.load_weather()
    assert origin == "snapshot" and len(df) == 3 * len(ea.CITIES)
    assert (tmp_path / "raw" / "resp.json").exists()                    # bronze guarda la respuesta tal cual


def test_sin_api_y_sin_snapshot_da_error_claro(tmp_path, monkeypatch):
    monkeypatch.setattr(ea, "SNAPSHOT", tmp_path / "no_existe.json")
    monkeypatch.setattr(ea, "_get", lambda *a, **k: (_ for _ in ()).throw(ea.ExternalSourceError("sin red")))
    with pytest.raises(ea.ExternalSourceError, match="update-snapshot"):
        ea.load_weather()
