"""Read and normalize raw ANP CSV files.

The official files have a few quirks that this module deals with:

* encoding: recent files are UTF-8 (sometimes with BOM), older ones Latin-1;
* separator: ``;`` in most releases, but some old ones are tab-separated;
* numbers use a decimal comma (``5,79``) and sometimes a thousands dot (``1.234,56``);
* dates are ``dd/mm/yyyy``;
* product names and headers changed spelling over the years.
"""

from __future__ import annotations

import gzip
import io
import logging
import zipfile
from pathlib import Path

import pandas as pd

from .schema import CANONICAL, COLUMN_MAP, PRODUCT_ALIASES, PRODUCT_UNITS, REQUIRED

log = logging.getLogger(__name__)

ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")


def read_bytes(source: str | Path | bytes) -> bytes:
    """Return the CSV bytes of a ``.csv``, ``.csv.gz`` or ``.zip`` file (or raw bytes)."""
    data = source if isinstance(source, bytes) else Path(source).read_bytes()
    if data[:2] == b"\x1f\x8b":  # gzip magic number
        return gzip.decompress(data)
    if data[:4] == b"PK\x03\x04":  # zip magic number
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            members = [n for n in zf.namelist() if n.lower().endswith((".csv", ".txt"))]
            if not members:
                raise ValueError("zip file has no CSV inside")
            return zf.read(members[0])
    return data


def decode(data: bytes) -> str:
    """Decode trying UTF-8 first (strict), then the Windows/Latin-1 code pages."""
    for encoding in ENCODINGS:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("could not decode file")  # pragma: no cover - latin-1 never fails


def sniff_separator(header_line: str) -> str:
    """Pick the separator that splits the header into the most fields."""
    return max([";", "\t", ","], key=header_line.count)


def parse_decimal(series: pd.Series) -> pd.Series:
    """Convert Brazilian formatted numbers (``1.234,56``) to floats; invalid -> NaN."""
    text = series.astype("string").str.strip()
    has_comma = text.str.contains(",", regex=False, na=False)
    # Only strip thousand dots when a decimal comma is present ("5.79" stays 5.79).
    text = text.where(~has_comma, text.str.replace(".", "", regex=False).str.replace(",", ".", regex=False))
    return pd.to_numeric(text, errors="coerce").astype("float64")


def parse_dates(series: pd.Series) -> pd.Series:
    """Parse ``dd/mm/yyyy`` dates, falling back to ISO ``yyyy-mm-dd``."""
    text = series.astype("string").str.strip()
    parsed = pd.to_datetime(text, format="%d/%m/%Y", errors="coerce")
    iso = pd.to_datetime(text, format="%Y-%m-%d", errors="coerce")
    return parsed.fillna(iso)


def _clean_header(name: str) -> str:
    return " ".join(str(name).replace("\ufeff", "").split())


def normalize(raw: pd.DataFrame) -> pd.DataFrame:
    """Rename, type and clean a raw ANP DataFrame (all columns as strings).

    Rows with an invalid date, a missing/non-positive sale price or an unknown
    state are dropped; how many were dropped is stored in ``df.attrs["rejected"]``.
    """
    df = raw.rename(columns=lambda c: COLUMN_MAP.get(_clean_header(c), _clean_header(c)))
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"file is missing required columns: {missing}")
    for col in CANONICAL:
        if col not in df.columns:
            df[col] = pd.NA

    out = pd.DataFrame(
        {
            "data_coleta": parse_dates(df["data_coleta"]),
            "regiao": df["regiao"].astype("string").str.strip().str.upper(),
            "uf": df["uf"].astype("string").str.strip().str.upper(),
            "municipio": df["municipio"].astype("string").str.strip().str.upper(),
            "revenda": df["revenda"].astype("string").str.strip(),
            "cnpj": df["cnpj"].astype("string").str.strip(),
            "bairro": df["bairro"].astype("string").str.strip(),
            "cep": df["cep"].astype("string").str.strip(),
            "produto": df["produto"].astype("string").str.strip().str.upper(),
            "bandeira": df["bandeira"].astype("string").str.strip().str.upper(),
            "valor_venda": parse_decimal(df["valor_venda"]),
            "valor_compra": parse_decimal(df["valor_compra"]),
            "unidade": df["unidade"].astype("string").str.strip(),
        }
    )
    out["produto"] = out["produto"].map(lambda p: PRODUCT_ALIASES.get(p, p) if isinstance(p, str) else p)
    out["unidade"] = out["unidade"].fillna(out["produto"].map(PRODUCT_UNITS))

    valid = (
        out["data_coleta"].notna()
        & out["valor_venda"].gt(0)
        & out["uf"].str.fullmatch(r"[A-Z]{2}", na=False)
        & out["produto"].notna()
    )
    rejected = int((~valid).sum())
    if rejected:
        log.warning("dropped %d invalid rows", rejected)
    out = out[valid].reset_index(drop=True)
    out = out.astype({"produto": "category", "uf": "category", "regiao": "category"})
    out.attrs["rejected"] = rejected
    return out[CANONICAL]


def read_anp_csv(source: str | Path | bytes) -> pd.DataFrame:
    """Read one official ANP file (csv / csv.gz / zip) into the normalized schema."""
    text = decode(read_bytes(source))
    first_line = text.split("\n", 1)[0]
    raw = pd.read_csv(
        io.StringIO(text),
        sep=sniff_separator(first_line),
        dtype=str,
        keep_default_na=False,
        na_values=[""],
        engine="python",
        on_bad_lines="skip",
    )
    return normalize(raw)
