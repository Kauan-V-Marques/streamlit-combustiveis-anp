"""Synthetic SAMPLE generator that writes files in the exact official ANP layout.

This exists so the dashboard and the tests work offline (and on Streamlit
Community Cloud without a download step). The numbers are *not* real ANP
data: prices follow a plausible trend with regional and station effects, and
station names / CNPJs are fictitious (every CNPJ starts with ``99.``).
"""

from __future__ import annotations

import gzip
from pathlib import Path

import numpy as np
import pandas as pd

from .geo import STATES
from .schema import OFFICIAL_COLUMNS, PRODUCT_UNITS

SAMPLE_FILE = Path(__file__).resolve().parents[2] / "data" / "sample" / "ca-amostra-sintetica-2023-2024.csv.gz"

# One extra (non-capital) city per state, a few more for the bigger states.
EXTRA_CITIES: dict[str, list[str]] = {
    "AC": ["CRUZEIRO DO SUL"], "AL": ["ARAPIRACA"], "AP": ["SANTANA"], "AM": ["PARINTINS"],
    "BA": ["FEIRA DE SANTANA", "VITÓRIA DA CONQUISTA"], "CE": ["JUAZEIRO DO NORTE"],
    "DF": [], "ES": ["VILA VELHA"], "GO": ["ANÁPOLIS"], "MA": ["IMPERATRIZ"],
    "MT": ["RONDONÓPOLIS"], "MS": ["DOURADOS"], "MG": ["UBERLÂNDIA", "JUIZ DE FORA"],
    "PA": ["SANTARÉM"], "PB": ["CAMPINA GRANDE"], "PR": ["LONDRINA", "MARINGÁ"],
    "PE": ["CARUARU"], "PI": ["PARNAÍBA"], "RJ": ["NITERÓI", "PETRÓPOLIS"],
    "RN": ["MOSSORÓ"], "RS": ["CAXIAS DO SUL", "PELOTAS"], "RO": ["JI-PARANÁ"],
    "RR": ["RORAINÓPOLIS"], "SC": ["JOINVILLE", "BLUMENAU"],
    "SP": ["CAMPINAS", "SOROCABA", "RIBEIRÃO PRETO"], "SE": ["LAGARTO"], "TO": ["ARAGUAÍNA"],
}  # fmt: skip

CAPITALS_ACCENTED = {
    "MACEIO": "MACEIÓ", "BRASILIA": "BRASÍLIA", "VITORIA": "VITÓRIA", "GOIANIA": "GOIÂNIA",
    "SAO LUIS": "SÃO LUÍS", "CUIABA": "CUIABÁ", "BELEM": "BELÉM", "JOAO PESSOA": "JOÃO PESSOA",
    "FLORIANOPOLIS": "FLORIANÓPOLIS", "SAO PAULO": "SÃO PAULO", "MACAPA": "MACAPÁ",
}  # fmt: skip

# National average price per product at a few knots (month index from Jan/2023).
TREND_KNOTS = [0, 5, 11, 17, 23]
TREND: dict[str, list[float]] = {
    "GASOLINA": [5.05, 5.45, 5.65, 5.85, 6.20],
    "GASOLINA ADITIVADA": [5.25, 5.65, 5.85, 6.05, 6.40],
    "ETANOL": [3.95, 3.70, 3.55, 3.65, 4.15],
    "DIESEL": [6.45, 5.60, 5.85, 5.80, 6.00],
    "DIESEL S10": [6.55, 5.70, 5.95, 5.90, 6.10],
    "GNV": [4.85, 4.75, 4.70, 4.70, 4.80],
}
# Share of stations that sell each product.
OFFER = {"GASOLINA": 1.0, "ETANOL": 0.95, "GASOLINA ADITIVADA": 0.7, "DIESEL S10": 0.6, "DIESEL": 0.35, "GNV": 0.1}
BRANDS = {"VIBRA ENERGIA": -0.0, "IPIRANGA": 0.005, "RAIZEN": 0.008, "ALESAT": -0.01, "BRANCA": -0.02}
# Ethanol is cheaper where it is produced; fuel is pricier far from refineries.
ETHANOL_PRODUCERS = {"SP", "GO", "MT", "MG", "MS", "PR"}
REMOTE = {"AC", "AM", "RO", "RR", "AP", "TO", "PA"}


def _fmt_decimal(value: float) -> str:
    return f"{value:.2f}".replace(".", ",")


def generate_sample(seed: int = 42, start: str = "2023-01-01", months: int = 24) -> pd.DataFrame:
    """Return a DataFrame with the official headers and string values (official formatting)."""
    rng = np.random.default_rng(seed)
    month_starts = pd.date_range(start, periods=months, freq="MS")
    rows: list[list[str]] = []
    station_id = 0
    for uf, (_, region, capital, _, _) in STATES.items():
        state_factor = rng.normal(0, 0.025) + (0.06 if uf in REMOTE else 0.0)
        cities = [CAPITALS_ACCENTED.get(capital, capital), *EXTRA_CITIES[uf]]
        for city in cities:
            for _ in range(3):
                station_id += 1
                brand = rng.choice(list(BRANDS))
                station_factor = rng.normal(0, 0.02) + BRANDS[brand]
                products = [p for p, share in OFFER.items() if rng.random() < share]
                cnpj = f"99.{rng.integers(100, 999)}.{station_id:03d}/0001-{rng.integers(10, 99)}"
                address = [
                    f"POSTO AMOSTRA {station_id:03d} LTDA",
                    cnpj,
                    f"RUA EXEMPLO {rng.integers(1, 300)}",
                    str(rng.integers(1, 3000)),
                    "",
                    "CENTRO",
                    f"{rng.integers(10000, 99999)}-{rng.integers(100, 999)}",
                ]
                for m, month_start in enumerate(month_starts):
                    day = month_start + pd.Timedelta(days=int(rng.integers(0, 26)))
                    for product in products:
                        national = float(np.interp(m, TREND_KNOTS, TREND[product]))
                        factor = state_factor + station_factor + rng.normal(0, 0.008)
                        if product == "ETANOL" and uf in ETHANOL_PRODUCERS:
                            factor -= 0.08
                        price = national * (1 + factor)
                        purchase = _fmt_decimal(price * rng.uniform(0.84, 0.9)) if rng.random() < 0.3 else ""
                        rows.append(
                            [
                                region,
                                uf,
                                city,
                                *address,
                                product,
                                day.strftime("%d/%m/%Y"),
                                _fmt_decimal(price),
                                purchase,
                                PRODUCT_UNITS[product],
                                brand,
                            ]
                        )
    return pd.DataFrame(rows, columns=OFFICIAL_COLUMNS)


def write_official_csv(df: pd.DataFrame, path: Path, encoding: str = "cp1252") -> Path:
    """Write like ANP does: ``;`` separator, decimal comma already in the strings.

    ``.gz`` paths are gzip-compressed (the sample is shipped compressed to keep the repo small).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = df.to_csv(sep=";", index=False, lineterminator="\n").encode(encoding)
    if path.suffix == ".gz":
        payload = gzip.compress(payload, mtime=0)
    path.write_bytes(payload)
    return path
