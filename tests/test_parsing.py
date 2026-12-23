from __future__ import annotations

import gzip
import io
import zipfile

import pandas as pd
import pytest

from combustiveis.parsing import decode, parse_dates, parse_decimal, read_anp_csv, sniff_separator
from combustiveis.schema import CANONICAL, OFFICIAL_COLUMNS


def test_parse_decimal_handles_brazilian_format():
    s = pd.Series(["5,79", "1.234,56", "6.10", "", None, "abc", " 4,9 "])
    out = parse_decimal(s)
    assert out.tolist()[:4] == [5.79, 1234.56, 6.10, pytest.approx(float("nan"), nan_ok=True)]
    assert out.isna().tolist() == [False, False, False, True, True, True, False]
    assert out.iloc[6] == pytest.approx(4.9)
    assert out.dtype == "float64"


def test_parse_dates_day_first_and_iso():
    out = parse_dates(pd.Series(["02/01/2024", "2024-01-03", "31/02/2024", ""]))
    assert out.iloc[0] == pd.Timestamp("2024-01-02")  # 2 January, not 1 February
    assert out.iloc[1] == pd.Timestamp("2024-01-03")
    assert out.iloc[2:].isna().all()


def test_sniff_separator():
    assert sniff_separator("a;b;c") == ";"
    assert sniff_separator("a\tb\tc") == "\t"
    assert sniff_separator("a,b,c") == ","


@pytest.mark.parametrize("encoding", ["cp1252", "utf-8-sig", "utf-8"])
def test_read_handles_encodings(raw_lines, encoding):
    df = read_anp_csv("\n".join(raw_lines).encode(encoding))
    assert list(df.columns) == CANONICAL
    assert len(df) == 4
    assert "SÃO PAULO" in df["municipio"].tolist()
    assert "NITERÓI" in df["municipio"].tolist()


def test_decode_falls_back_to_latin1():
    assert decode("SÃO PAULO".encode("cp1252")) == "SÃO PAULO"


def test_values_are_typed(raw_lines):
    df = read_anp_csv("\n".join(raw_lines).encode("cp1252"))
    row = df.iloc[1]
    assert row["valor_venda"] == pytest.approx(5.99)
    assert row["valor_compra"] == pytest.approx(5.10)
    assert pd.isna(df.iloc[0]["valor_compra"])
    assert df["data_coleta"].min() == pd.Timestamp("2024-01-02")


def test_invalid_rows_are_dropped(raw_lines):
    from conftest import make_row

    bad = [make_row(price=""), make_row(price="0,00"), make_row(day="99/99/2024"), make_row(uf="Sao Paulo")]
    df = read_anp_csv("\n".join(raw_lines + bad).encode("utf-8"))
    assert len(df) == 4
    assert df.attrs["rejected"] == 4


def test_old_header_variant_and_tab_separator():
    text = (
        "Região - Sigla\tEstado - Sigla\tMunicípio\tRevenda\tInstalação - Código\tProduto\t"
        "Data da Coleta\tValor de Venda\tValor de Compra\tUnidade de Medida\tBandeira\n"
        "S\tPR\tCURITIBA\tPOSTO Y\t1234\tOLEO DIESEL\t15/03/2010\t2,099\t1,850\tR$ / litro\tPETROBRAS\n"
    )
    df = read_anp_csv(text.encode("latin-1"))
    assert df.loc[0, "produto"] == "DIESEL"  # product alias normalized
    assert df.loc[0, "cnpj"] == "1234"
    assert df.loc[0, "valor_venda"] == pytest.approx(2.099)
    assert pd.isna(df.loc[0, "bairro"])


def test_missing_required_column_raises():
    with pytest.raises(ValueError, match="missing required columns"):
        read_anp_csv(b"Estado - Sigla;Produto\nSP;GASOLINA\n")


def test_reads_gzip_and_zip(raw_lines):
    payload = "\n".join(raw_lines).encode("cp1252")
    assert len(read_anp_csv(gzip.compress(payload))) == 4
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("ca-2024-01.csv", payload)
    assert len(read_anp_csv(buf.getvalue())) == 4


def test_unit_filled_from_product_when_missing():
    text = ";".join(OFFICIAL_COLUMNS) + "\nCO;GO;GOIANIA;P;1;R;1;;B;7;GNV;01/02/2024;4,59;;;BRANCA\n"
    df = read_anp_csv(text.encode())
    assert df.loc[0, "unidade"] == "R$ / m³"
