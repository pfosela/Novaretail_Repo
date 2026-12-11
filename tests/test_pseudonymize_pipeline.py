"""Tests unitarios de la seudonimización y de las reglas críticas del pipeline (sin datos reales)."""
import pandas as pd
import pytest

from novaretail import pseudonymize as p
from novaretail.pipeline import PipelineError, check_tables

KEY = b"clave-de-prueba"


def test_seudonimo_estable_y_con_formato():
    a = p.pseudonym("C000001", KEY)
    assert a == p.pseudonym("C000001", KEY)
    assert a.startswith("CP") and len(a) == 18


def test_otra_clave_da_otro_seudonimo():
    assert p.pseudonym("C000001", KEY) != p.pseudonym("C000001", b"otra")


def test_columna_respeta_nulos_y_repetidos():
    out = p.pseudonymize_column(pd.Series(["C1", None, "C1", "C2"]), KEY)
    assert out[0] == out[2] and out[0] != out[3] and out[1] is None


def test_clave_de_desarrollo_si_no_hay_env(monkeypatch, tmp_path):
    monkeypatch.delenv(p.ENV_VAR, raising=False)
    monkeypatch.setattr(p, "ROOT", tmp_path)
    assert p.get_key()[1] == "dev"
    monkeypatch.setenv(p.ENV_VAR, "secreta")
    assert p.get_key() == (b"secreta", "env")


def test_clave_desde_fichero_env(monkeypatch, tmp_path):
    monkeypatch.delenv(p.ENV_VAR, raising=False)
    (tmp_path / ".env").write_text(f"# comentario\n{p.ENV_VAR}=desde-fichero\n", encoding="utf-8")
    monkeypatch.setattr(p, "ROOT", tmp_path)
    assert p.get_key() == (b"desde-fichero", "env")


def test_minimizar_clientes_quita_identificadores():
    raw = pd.DataFrame([{"customer_id": "C1", "first_name": "Ana", "last_name": "Ruiz", "email": "a@b.es",
                         "phone": "612345678", "birth_year": 1990, "postal_code": "28013", "region": "Centro",
                         "segment": "premium", "acquisition_channel": "web", "signup_date": "2025-01-10"}])
    out = p.minimize_customers(raw, KEY)
    assert not {"first_name", "last_name", "email", "phone", "birth_year", "postal_code"} & set(out.columns)
    assert out.loc[0, "age_band"] == "35-44" and out.loc[0, "province_code"] == "28"
    assert out.loc[0, "customer_id"] == p.pseudonym("C1", KEY)


@pytest.mark.parametrize("year,band", [(2008, "18-24"), (2001, "25-34"), (1961, "65+"), (2015, None)])
def test_tramos_de_edad(year, band):
    assert p.age_band(pd.Series([year]), ref_year=2026)[0] == band


def test_regla_critica_clave_duplicada():
    with pytest.raises(PipelineError, match="duplicadas"):
        check_tables({"t": pd.DataFrame({"id": [1, 1]})}, {"t": ["id"]}, "gold")


def test_regla_critica_columna_personal():
    with pytest.raises(PipelineError, match="datos personales"):
        check_tables({"t": pd.DataFrame({"id": [1], "email": ["a@b.es"]})}, {"t": ["id"]}, "silver")


def test_regla_critica_tabla_que_falta():
    with pytest.raises(PipelineError, match="falta la tabla"):
        check_tables({}, {"t": ["id"]}, "silver")
