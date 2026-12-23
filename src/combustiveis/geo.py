"""Brazilian states: name, region and the coordinates of the capital (used for the bubble map)."""

from __future__ import annotations

import pandas as pd

# uf: (state name, region code, capital, lat, lon)
STATES: dict[str, tuple[str, str, str, float, float]] = {
    "AC": ("Acre", "N", "RIO BRANCO", -9.97, -67.81),
    "AL": ("Alagoas", "NE", "MACEIO", -9.67, -35.74),
    "AP": ("Amapá", "N", "MACAPA", 0.03, -51.07),
    "AM": ("Amazonas", "N", "MANAUS", -3.12, -60.02),
    "BA": ("Bahia", "NE", "SALVADOR", -12.97, -38.50),
    "CE": ("Ceará", "NE", "FORTALEZA", -3.73, -38.52),
    "DF": ("Distrito Federal", "CO", "BRASILIA", -15.79, -47.88),
    "ES": ("Espírito Santo", "SE", "VITORIA", -20.32, -40.34),
    "GO": ("Goiás", "CO", "GOIANIA", -16.68, -49.25),
    "MA": ("Maranhão", "NE", "SAO LUIS", -2.53, -44.30),
    "MT": ("Mato Grosso", "CO", "CUIABA", -15.60, -56.10),
    "MS": ("Mato Grosso do Sul", "CO", "CAMPO GRANDE", -20.47, -54.62),
    "MG": ("Minas Gerais", "SE", "BELO HORIZONTE", -19.92, -43.94),
    "PA": ("Pará", "N", "BELEM", -1.46, -48.49),
    "PB": ("Paraíba", "NE", "JOAO PESSOA", -7.12, -34.86),
    "PR": ("Paraná", "S", "CURITIBA", -25.43, -49.27),
    "PE": ("Pernambuco", "NE", "RECIFE", -8.05, -34.88),
    "PI": ("Piauí", "NE", "TERESINA", -5.09, -42.80),
    "RJ": ("Rio de Janeiro", "SE", "RIO DE JANEIRO", -22.91, -43.17),
    "RN": ("Rio Grande do Norte", "NE", "NATAL", -5.79, -35.21),
    "RS": ("Rio Grande do Sul", "S", "PORTO ALEGRE", -30.03, -51.23),
    "RO": ("Rondônia", "N", "PORTO VELHO", -8.76, -63.90),
    "RR": ("Roraima", "N", "BOA VISTA", 2.82, -60.67),
    "SC": ("Santa Catarina", "S", "FLORIANOPOLIS", -27.60, -48.55),
    "SP": ("São Paulo", "SE", "SAO PAULO", -23.55, -46.63),
    "SE": ("Sergipe", "NE", "ARACAJU", -10.91, -37.07),
    "TO": ("Tocantins", "N", "PALMAS", -10.18, -48.33),
}


def states_frame() -> pd.DataFrame:
    """States as a DataFrame with columns uf, estado, regiao, capital, lat, lon."""
    return pd.DataFrame(
        [(uf, *values) for uf, values in STATES.items()],
        columns=["uf", "estado", "regiao", "capital", "lat", "lon"],
    )


# Tile-grid cartogram of Brazil: one square per state at (column, row).
# Used instead of a base map so the chart renders offline (no tile/topojson download).
TILE_GRID: dict[str, tuple[int, int]] = {
    "RR": (1, 0), "AP": (3, 0),
    "AM": (1, 1), "PA": (2, 1), "MA": (3, 1), "CE": (4, 1), "RN": (5, 1),
    "AC": (0, 2), "RO": (1, 2), "MT": (2, 2), "TO": (3, 2), "PI": (4, 2), "PB": (5, 2),
    "MS": (2, 3), "GO": (3, 3), "DF": (4, 3), "PE": (5, 3),
    "SP": (2, 4), "MG": (3, 4), "BA": (4, 4), "AL": (5, 4),
    "PR": (2, 5), "RJ": (3, 5), "ES": (4, 5), "SE": (5, 5),
    "SC": (2, 6),
    "RS": (2, 7),
}  # fmt: skip
