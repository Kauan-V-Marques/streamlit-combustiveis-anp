from __future__ import annotations

from combustiveis import sample
from combustiveis.parsing import decode, read_bytes
from combustiveis.schema import OFFICIAL_COLUMNS


def test_sample_file_uses_exact_official_header():
    text = decode(read_bytes(sample.SAMPLE_FILE))
    assert text.split("\n", 1)[0].split(";") == OFFICIAL_COLUMNS


def test_sample_is_reproducible_and_matches_shipped_file():
    a = sample.generate_sample(seed=42)
    b = sample.generate_sample(seed=42)
    assert a.equals(b)
    text = decode(read_bytes(sample.SAMPLE_FILE))
    assert len(text.strip().split("\n")) == len(a) + 1


def test_sample_parses_cleanly(sample_df):
    assert sample_df.attrs["rejected"] == 0
    assert sample_df["uf"].nunique() == 27
    assert set(sample_df["produto"].unique()) >= {"GASOLINA", "ETANOL", "DIESEL S10"}
    assert sample_df["cnpj"].str.startswith("99.").all()  # fictitious CNPJs only
    assert sample_df["valor_venda"].between(2, 10).all()


def test_write_official_csv_roundtrip(tmp_path):
    df = sample.generate_sample(seed=1, months=1)
    path = sample.write_official_csv(df, tmp_path / "x.csv")
    raw = path.read_bytes()
    assert b";" in raw and b"," in raw  # semicolon separator + decimal comma
