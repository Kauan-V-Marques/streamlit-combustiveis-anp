"""Analytical queries used by the dashboard (DuckDB SQL over the ``precos`` view)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import duckdb
import pandas as pd

from .geo import states_frame


@dataclass(frozen=True)
class Filters:
    produto: str
    ufs: tuple[str, ...] = ()
    municipios: tuple[str, ...] = ()
    start: date | None = None
    end: date | None = None

    def where(self) -> tuple[str, list]:
        """SQL WHERE clause and its parameters (always parameterized)."""
        clauses, params = ["produto = ?"], [self.produto]
        if self.ufs:
            clauses.append(f"uf IN ({', '.join('?' * len(self.ufs))})")
            params += list(self.ufs)
        if self.municipios:
            clauses.append(f"municipio IN ({', '.join('?' * len(self.municipios))})")
            params += list(self.municipios)
        if self.start:
            clauses.append("data_coleta >= ?")
            params.append(self.start)
        if self.end:
            clauses.append("data_coleta <= ?")
            params.append(self.end)
        return " AND ".join(clauses), params


def _q(con: duckdb.DuckDBPyConnection, sql: str, params: list | None = None) -> pd.DataFrame:
    return con.execute(sql, params or []).df()


def options(con: duckdb.DuckDBPyConnection) -> dict:
    """Values for the sidebar filters."""
    bounds = con.execute("SELECT min(data_coleta), max(data_coleta) FROM precos").fetchone()
    return {
        "produtos": _q(con, "SELECT DISTINCT produto FROM precos ORDER BY 1")["produto"].tolist(),
        "ufs": _q(con, "SELECT DISTINCT uf FROM precos ORDER BY 1")["uf"].tolist(),
        "min_date": bounds[0],
        "max_date": bounds[1],
    }


def municipios(con: duckdb.DuckDBPyConnection, ufs: tuple[str, ...]) -> list[str]:
    if not ufs:
        return _q(con, "SELECT DISTINCT municipio FROM precos ORDER BY 1")["municipio"].tolist()
    marks = ", ".join("?" * len(ufs))
    sql = f"SELECT DISTINCT municipio FROM precos WHERE uf IN ({marks}) ORDER BY 1"
    return _q(con, sql, list(ufs))["municipio"].tolist()


def kpis(con: duckdb.DuckDBPyConnection, f: Filters) -> dict:
    """Headline numbers plus the change between the first and last month of the selection."""
    where, params = f.where()
    row = _q(
        con,
        f"""
        SELECT avg(valor_venda) AS media, median(valor_venda) AS mediana,
               min(valor_venda) AS minimo, max(valor_venda) AS maximo,
               count(DISTINCT cnpj) AS postos, count(*) AS coletas,
               any_value(unidade) AS unidade
        FROM precos WHERE {where}
        """,
        params,
    ).iloc[0]
    monthly = price_trend(con, f, freq="month")
    change = pct_change(monthly["preco_medio"]) if len(monthly) > 1 else None
    return {**row.to_dict(), "variacao_pct": change}


def pct_change(series: pd.Series) -> float:
    """Percent change between the first and last value of a series."""
    first, last = float(series.iloc[0]), float(series.iloc[-1])
    return (last / first - 1) * 100 if first else float("nan")


def price_trend(con: duckdb.DuckDBPyConnection, f: Filters, freq: str = "week", by: str | None = None) -> pd.DataFrame:
    """Average sale price per week/month, optionally split by ``uf``, ``regiao`` or ``municipio``."""
    if freq not in {"week", "month"}:
        raise ValueError("freq must be 'week' or 'month'")
    if by not in {None, "uf", "regiao", "municipio"}:
        raise ValueError("invalid breakdown")
    where, params = f.where()
    group = f", {by}" if by else ""
    sql = f"""
        SELECT date_trunc('{freq}', data_coleta) AS periodo{group},
               avg(valor_venda) AS preco_medio, count(*) AS coletas
        FROM precos WHERE {where}
        GROUP BY ALL ORDER BY periodo{group}
    """
    return _q(con, sql, params)


def regional_comparison(con: duckdb.DuckDBPyConnection, f: Filters) -> pd.DataFrame:
    """Average price by state compared with the average of the whole selection."""
    where, params = f.where()
    df = _q(
        con,
        f"""
        SELECT uf, any_value(regiao) AS regiao, avg(valor_venda) AS preco_medio,
               median(valor_venda) AS mediana, count(DISTINCT cnpj) AS postos, count(*) AS coletas
        FROM precos WHERE {where} GROUP BY uf ORDER BY preco_medio
        """,
        params,
    )
    if df.empty:
        return df
    overall = _q(con, f"SELECT avg(valor_venda) AS m FROM precos WHERE {where}", params)["m"].iloc[0]
    df["vs_media_pct"] = (df["preco_medio"] / overall - 1) * 100
    return df.merge(states_frame()[["uf", "estado", "lat", "lon"]], on="uf", how="left")


def region_summary(con: duckdb.DuckDBPyConnection, f: Filters) -> pd.DataFrame:
    where, params = f.where()
    return _q(
        con,
        f"""
        SELECT regiao, avg(valor_venda) AS preco_medio, min(valor_venda) AS minimo,
               max(valor_venda) AS maximo, count(*) AS coletas
        FROM precos WHERE {where} GROUP BY regiao ORDER BY preco_medio
        """,
        params,
    )


def dispersion(con: duckdb.DuckDBPyConnection, f: Filters, min_stations: int = 2) -> pd.DataFrame:
    """Price spread between stations of the same city in the latest month of the selection.

    Using a single month keeps the time trend out of the spread. ``amplitude`` is
    max - min, ``p90_p10`` is robust to outliers and ``cv_pct`` is the coefficient
    of variation.
    """
    where, params = f.where()
    return _q(
        con,
        f"""
        WITH sel AS (SELECT * FROM precos WHERE {where}),
        last_month AS (SELECT date_trunc('month', max(data_coleta)) AS m FROM sel),
        station AS (  -- one price per station: its average in the month
            SELECT uf, municipio, cnpj, avg(valor_venda) AS preco
            FROM sel, last_month WHERE date_trunc('month', data_coleta) = last_month.m
            GROUP BY ALL
        )
        SELECT uf, municipio, count(*) AS postos,
               min(preco) AS minimo, quantile_cont(preco, 0.1) AS p10, median(preco) AS mediana,
               quantile_cont(preco, 0.9) AS p90, max(preco) AS maximo,
               max(preco) - min(preco) AS amplitude,
               quantile_cont(preco, 0.9) - quantile_cont(preco, 0.1) AS p90_p10,
               100 * stddev_samp(preco) / avg(preco) AS cv_pct
        FROM station GROUP BY uf, municipio HAVING count(*) >= {int(min_stations)}
        ORDER BY amplitude DESC
        """,
        params,
    )


def gross_margin(con: duckdb.DuckDBPyConnection, f: Filters) -> pd.DataFrame:
    """Monthly average gap between sale and purchase price (only rows that report both)."""
    where, params = f.where()
    return _q(
        con,
        f"""
        SELECT date_trunc('month', data_coleta) AS periodo,
               avg(valor_venda - valor_compra) AS margem_bruta,
               avg((valor_venda - valor_compra) / valor_venda) * 100 AS margem_pct,
               count(*) AS coletas
        FROM precos WHERE {where} AND valor_compra > 0
        GROUP BY 1 ORDER BY 1
        """,
        params,
    )


def brand_comparison(con: duckdb.DuckDBPyConnection, f: Filters) -> pd.DataFrame:
    where, params = f.where()
    return _q(
        con,
        f"""
        SELECT coalesce(bandeira, 'N/I') AS bandeira, avg(valor_venda) AS preco_medio,
               count(DISTINCT cnpj) AS postos
        FROM precos WHERE {where} GROUP BY 1 ORDER BY preco_medio
        """,
        params,
    )


def station_prices(con: duckdb.DuckDBPyConnection, f: Filters, limit: int = 5000) -> pd.DataFrame:
    """Latest collections of the selection, for the data table / CSV download."""
    where, params = f.where()
    return _q(
        con,
        f"""
        SELECT data_coleta, regiao, uf, municipio, revenda, bandeira, produto, valor_venda, valor_compra, unidade
        FROM precos WHERE {where} ORDER BY data_coleta DESC, uf, municipio LIMIT {int(limit)}
        """,
        params,
    )
