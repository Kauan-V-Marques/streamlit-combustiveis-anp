"""Parquet storage (one file per source file) queried through DuckDB views."""

from __future__ import annotations

import logging
from pathlib import Path

import duckdb
import pandas as pd

from .parsing import read_anp_csv

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PARQUET_DIR = DATA_DIR / "parquet"
DB_PATH = DATA_DIR / "anp.duckdb"
SAMPLE_PREFIX = "ca-amostra"


def source_stem(path: Path) -> str:
    """``ca-2024-01.csv.gz`` -> ``ca-2024-01``."""
    name = path.name
    for suffix in (".gz", ".zip", ".csv", ".txt"):
        name = name.removesuffix(suffix)
    return name


def ingest_file(path: Path, parquet_dir: Path = PARQUET_DIR) -> tuple[Path, int, int]:
    """Parse one raw file and (re)write its Parquet file. Returns (parquet path, rows, rejected)."""
    df = read_anp_csv(path)
    parquet_dir.mkdir(parents=True, exist_ok=True)
    target = parquet_dir / f"{source_stem(path)}.parquet"
    df.to_parquet(target, index=False, compression="zstd")
    log.info("%s: %d rows (%d rejected) -> %s", path.name, len(df), df.attrs.get("rejected", 0), target.name)
    return target, len(df), int(df.attrs.get("rejected", 0))


def parquet_files(parquet_dir: Path = PARQUET_DIR) -> list[Path]:
    return sorted(parquet_dir.glob("*.parquet")) if parquet_dir.exists() else []


def is_sample_only(parquet_dir: Path = PARQUET_DIR) -> bool:
    files = parquet_files(parquet_dir)
    return bool(files) and all(f.name.startswith(SAMPLE_PREFIX) for f in files)


def active_files(parquet_dir: Path = PARQUET_DIR) -> list[Path]:
    """Files the ``precos`` view reads: the synthetic sample is left out once real files exist.

    The app ingests the sample on its first run, so without this rule a later ``download``
    would silently average generated prices together with the official survey.
    """
    files = parquet_files(parquet_dir)
    real = [f for f in files if not f.name.startswith(SAMPLE_PREFIX)]
    if real and len(real) < len(files):
        log.info("real data found: ignoring the synthetic sample")
    return real or files


VIEW_SQL = """
CREATE OR REPLACE VIEW precos AS
SELECT
    CAST(data_coleta AS DATE) AS data_coleta,
    CAST(regiao AS VARCHAR) AS regiao,
    CAST(uf AS VARCHAR) AS uf,
    municipio, revenda, cnpj, bairro, cep,
    CAST(produto AS VARCHAR) AS produto,
    bandeira, valor_venda, valor_compra, unidade
FROM read_parquet({files}, union_by_name = true)
"""


def connect(parquet_dir: Path = PARQUET_DIR, database: str | Path = ":memory:") -> duckdb.DuckDBPyConnection:
    """DuckDB connection with a ``precos`` view over the active Parquet files."""
    files = active_files(parquet_dir)
    if not files:
        raise FileNotFoundError(f"no Parquet files in {parquet_dir}; run the ingestion first")
    con = duckdb.connect(str(database))
    file_list = "[" + ", ".join(f"'{f.as_posix()}'" for f in files) + "]"
    con.execute(VIEW_SQL.format(files=file_list))
    return con


def connect_frame(df: pd.DataFrame) -> duckdb.DuckDBPyConnection:
    """DuckDB connection with a ``precos`` view over an in-memory DataFrame (used by tests)."""
    con = duckdb.connect()
    con.register("precos_df", df)
    con.execute(
        "CREATE OR REPLACE VIEW precos AS SELECT * REPLACE ("
        "CAST(data_coleta AS DATE) AS data_coleta, CAST(uf AS VARCHAR) AS uf, "
        "CAST(regiao AS VARCHAR) AS regiao, CAST(produto AS VARCHAR) AS produto) FROM precos_df"
    )
    return con


def build_database(parquet_dir: Path = PARQUET_DIR, db_path: Path = DB_PATH) -> Path:
    """Persist a DuckDB file with the ``precos`` view and a weekly aggregate table for ad-hoc SQL."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = connect(parquet_dir, db_path)
    con.execute(
        """
        CREATE OR REPLACE TABLE precos_semanais AS
        SELECT date_trunc('week', data_coleta) AS semana, produto, regiao, uf,
               avg(valor_venda) AS preco_medio, count(*) AS coletas
        FROM precos GROUP BY ALL
        """
    )
    con.close()
    return db_path
