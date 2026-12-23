from __future__ import annotations

import duckdb
import pytest
import requests

from combustiveis import cli, download, sample, storage


def test_source_stem():
    assert storage.source_stem(sample.SAMPLE_FILE) == "ca-amostra-sintetica-2023-2024"
    assert storage.source_stem(storage.Path("ca-2024-01.csv")) == "ca-2024-01"


def test_ingest_to_parquet_and_query(tmp_path):
    parquet_dir = tmp_path / "parquet"
    target, rows, rejected = storage.ingest_file(sample.SAMPLE_FILE, parquet_dir)
    assert target.exists() and rows > 10_000 and rejected == 0
    assert storage.is_sample_only(parquet_dir)
    con = storage.connect(parquet_dir)
    assert con.execute("SELECT count(*) FROM precos").fetchone()[0] == rows
    db = storage.build_database(parquet_dir, tmp_path / "anp.duckdb")
    with duckdb.connect(str(db), read_only=True) as c:
        assert c.execute("SELECT count(*) FROM precos_semanais").fetchone()[0] > 0


def test_sample_is_ignored_once_real_data_exists(tmp_path, raw_lines):
    parquet_dir = tmp_path / "parquet"
    storage.ingest_file(sample.SAMPLE_FILE, parquet_dir)
    real = tmp_path / "ca-2024-01.csv"
    real.write_bytes("\n".join(raw_lines).encode("cp1252"))
    _, real_rows, _ = storage.ingest_file(real, parquet_dir)

    assert not storage.is_sample_only(parquet_dir)
    assert [f.name for f in storage.active_files(parquet_dir)] == ["ca-2024-01.parquet"]
    with storage.connect(parquet_dir) as con:
        assert con.execute("SELECT count(*) FROM precos").fetchone()[0] == real_rows


def test_connect_without_data_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        storage.connect(tmp_path)


def test_build_urls():
    urls = download.build_urls([2024, 2023], kinds=("ca", "glp"))
    assert urls[0].endswith("/ca/ca-2023-01.csv")
    assert urls[1].endswith("/ca/ca-2023-02.csv")
    assert urls[2].endswith("/glp/glp-2023-01.csv")
    assert len(urls) == 8


class FakeResponse:
    def __init__(self, content: bytes, status: int = 200):
        self.content, self.status_code = content, status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}", response=self)

    def iter_content(self, chunk_size):
        yield self.content


class FakeSession:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), 0

    def get(self, url, **kwargs):
        self.calls += 1
        return self.responses.pop(0)


def test_download_retries_then_succeeds(tmp_path, monkeypatch):
    monkeypatch.setattr(download.time, "sleep", lambda s: None)
    session = FakeSession([FakeResponse(b"", 503), FakeResponse(b"a;b\n1;2\n")])
    path = download.download_file("https://example.org/ca-2024-01.csv", tmp_path, session=session)
    assert path.read_bytes() == b"a;b\n1;2\n" and session.calls == 2
    # second call is skipped because the file exists
    again = FakeSession([])
    assert download.download_file("https://example.org/ca-2024-01.csv", tmp_path, session=again) == path
    assert again.calls == 0


def test_download_gives_up(tmp_path, monkeypatch):
    monkeypatch.setattr(download.time, "sleep", lambda s: None)
    session = FakeSession([FakeResponse(b"", 503)] * 2)
    with pytest.raises(requests.HTTPError):
        download.download_file("https://example.org/x.csv", tmp_path, session=session, retries=2)
    assert session.calls == 2


@pytest.mark.parametrize(("status", "calls"), [(404, 1), (403, 1), (429, 3), (503, 3)])
def test_only_temporary_http_errors_are_retried(tmp_path, monkeypatch, status, calls):
    monkeypatch.setattr(download.time, "sleep", lambda s: None)
    session = FakeSession([FakeResponse(b"", status)] * 3)
    with pytest.raises(requests.HTTPError):
        download.download_file("https://example.org/x.csv", tmp_path, session=session)
    assert session.calls == calls
    assert list(tmp_path.iterdir()) == []


def test_cli_ingest_sample(tmp_path, capsys):
    assert cli.main(["ingest", "--sample", "--parquet-dir", str(tmp_path / "pq")]) == 0
    assert "rows" in capsys.readouterr().out
    assert (tmp_path / "anp.duckdb").exists()


def test_cli_sample(tmp_path):
    out = tmp_path / "s.csv.gz"
    assert cli.main(["sample", "--out", str(out)]) == 0
    assert out.stat().st_size > 1000
