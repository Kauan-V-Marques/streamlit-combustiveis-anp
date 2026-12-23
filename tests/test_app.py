"""Smoke tests of the Streamlit app with streamlit.testing (AppTest)."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("ANP_PARQUET_DIR", str(tmp_path / "parquet"))
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    return at


def test_app_starts_with_sample(app):
    assert not app.exception
    assert "Brazil fuel prices" in app.title[0].value
    assert any("Synthetic sample" in w.value for w in app.warning)
    assert len(app.metric) == 5
    assert app.metric[0].value.startswith("R$ ")


def test_filters_update_dashboard(app):
    app.selectbox[0].set_value("ETANOL").run()
    app.multiselect[0].set_value(["SP", "MG"]).run()
    assert not app.exception
    assert app.metric[4].value != "0"
    app.radio[1].set_value("uf").run()
    assert not app.exception


def test_sparse_selection_does_not_crash(app):
    app.selectbox[0].set_value("GNV").run()
    app.multiselect[0].set_value(["AC"]).run()
    assert not app.exception
