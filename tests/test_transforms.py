from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from combustiveis import transforms
from combustiveis.transforms import Filters


def test_where_clause_is_parameterized():
    where, params = Filters("GASOLINA", ufs=("SP", "RJ"), start=date(2024, 1, 1)).where()
    assert where == "produto = ? AND uf IN (?, ?) AND data_coleta >= ?"
    assert params == ["GASOLINA", "SP", "RJ", date(2024, 1, 1)]


def test_kpis_on_known_data(tiny_con):
    k = transforms.kpis(tiny_con, Filters("GASOLINA"))
    assert k["coletas"] == 3
    assert k["postos"] == 3
    assert k["media"] == pytest.approx((5.79 + 5.99 + 6.19) / 3)
    assert k["minimo"] == pytest.approx(5.79)
    assert k["variacao_pct"] is None  # single month


def test_state_filter(tiny_con):
    k = transforms.kpis(tiny_con, Filters("GASOLINA", ufs=("RJ",)))
    assert k["coletas"] == 1 and k["media"] == pytest.approx(6.19)


def test_pct_change():
    assert transforms.pct_change(pd.Series([5.0, 5.5])) == pytest.approx(10.0)


def test_price_trend_monthly_by_region(con):
    df = transforms.price_trend(con, Filters("GASOLINA"), freq="month", by="regiao")
    assert set(df["regiao"]) == {"N", "NE", "CO", "SE", "S"}
    assert df["periodo"].nunique() == 24
    # synthetic trend rises over the two years
    national = transforms.price_trend(con, Filters("GASOLINA"), freq="month")
    assert national["preco_medio"].iloc[-1] > national["preco_medio"].iloc[0]


def test_price_trend_rejects_bad_args(con):
    with pytest.raises(ValueError):
        transforms.price_trend(con, Filters("GASOLINA"), freq="day")
    with pytest.raises(ValueError):
        transforms.price_trend(con, Filters("GASOLINA"), by="cnpj; DROP TABLE x")


def test_regional_comparison(con):
    df = transforms.regional_comparison(con, Filters("ETANOL"))
    assert len(df) == 27
    assert df["preco_medio"].is_monotonic_increasing
    # ethanol is cheaper in producer states in the sample
    assert df.iloc[0]["uf"] in {"SP", "GO", "MT", "MG", "MS", "PR"}
    weighted = (df["vs_media_pct"] * df["coletas"]).sum() / df["coletas"].sum()
    assert abs(weighted) < 0.5
    assert df["lat"].notna().all()


def test_dispersion_uses_latest_month(tiny_con):
    df = transforms.dispersion(tiny_con, Filters("GASOLINA"))
    sp = df[df["uf"] == "SP"].iloc[0]
    assert sp["postos"] == 2
    assert sp["amplitude"] == pytest.approx(0.20)
    assert sp["minimo"] == pytest.approx(5.79) and sp["maximo"] == pytest.approx(5.99)
    assert "RJ" not in df["uf"].tolist()  # a single station is not enough


def test_dispersion_on_sample(con):
    df = transforms.dispersion(con, Filters("GASOLINA"))
    assert not df.empty
    assert (df["amplitude"] >= df["p90_p10"]).all()
    assert (df["minimo"] <= df["mediana"]).all() and (df["mediana"] <= df["maximo"]).all()


def test_gross_margin_only_rows_with_purchase_price(tiny_con):
    df = transforms.gross_margin(tiny_con, Filters("GASOLINA"))
    assert len(df) == 1
    assert df.loc[0, "margem_bruta"] == pytest.approx(0.89)
    assert df.loc[0, "coletas"] == 1


def test_options_and_municipios(con):
    opts = transforms.options(con)
    assert "GASOLINA" in opts["produtos"] and len(opts["ufs"]) == 27
    assert opts["min_date"] < opts["max_date"]
    assert "CAMPINAS" in transforms.municipios(con, ("SP",))
    assert "CAMPINAS" not in transforms.municipios(con, ("RJ",))


def test_brand_and_station_prices(con):
    brands = transforms.brand_comparison(con, Filters("GASOLINA"))
    assert "BRANCA" in brands["bandeira"].tolist()
    rows = transforms.station_prices(con, Filters("GASOLINA", ufs=("SP",)), limit=10)
    assert len(rows) == 10 and set(rows["uf"]) == {"SP"}


def test_tile_map_has_every_state(con):
    from combustiveis import charts
    from combustiveis.geo import STATES, TILE_GRID

    assert set(TILE_GRID) == set(STATES)
    assert len(set(TILE_GRID.values())) == len(TILE_GRID)  # no overlapping tiles
    reg = transforms.regional_comparison(con, Filters("GASOLINA", ufs=("SP", "RJ")))
    fig = charts.tile_map(reg)
    grey, coloured = fig.data
    assert len(coloured.x) == 2 and len(grey.x) == 25
