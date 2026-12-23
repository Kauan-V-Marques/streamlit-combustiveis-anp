from __future__ import annotations

import pandas as pd
import pytest

from combustiveis import sample, storage
from combustiveis.parsing import read_anp_csv

HEADER = (
    "Regiao - Sigla;Estado - Sigla;Municipio;Revenda;CNPJ da Revenda;Nome da Rua;Numero Rua;"
    "Complemento;Bairro;Cep;Produto;Data da Coleta;Valor de Venda;Valor de Compra;Unidade de Medida;Bandeira"
)


def make_row(uf="SP", city="SÃO PAULO", cnpj="99.000.001/0001-01", product="GASOLINA",
             day="02/01/2024", price="5,79", purchase="", region="SE", brand="BRANCA") -> str:  # fmt: skip
    address = "RUA A;10;;CENTRO;01000-000"
    return f"{region};{uf};{city};POSTO X;{cnpj};{address};{product};{day};{price};{purchase};R$ / litro;{brand}"


@pytest.fixture
def raw_lines() -> list[str]:
    return [
        HEADER,
        make_row(),
        make_row(cnpj="99.000.002/0001-02", price="5,99", purchase="5,10"),
        make_row(uf="RJ", city="NITERÓI", region="SE", cnpj="99.000.003/0001-03", price="6,19"),
        make_row(product="ETANOL", price="3,49", day="09/01/2024"),
    ]


@pytest.fixture(scope="session")
def sample_df() -> pd.DataFrame:
    return read_anp_csv(sample.SAMPLE_FILE)


@pytest.fixture
def con(sample_df):
    connection = storage.connect_frame(sample_df)
    yield connection
    connection.close()


@pytest.fixture
def tiny_con(raw_lines):
    df = read_anp_csv("\n".join(raw_lines).encode("cp1252"))
    connection = storage.connect_frame(df)
    yield connection
    connection.close()
