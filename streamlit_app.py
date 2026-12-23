"""Streamlit dashboard for ANP fuel prices.

Run locally with ``streamlit run streamlit_app.py``. If no Parquet files exist
yet, the bundled synthetic sample is ingested automatically so the app always
starts (this is also what happens on Streamlit Community Cloud).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent / "src"))  # src layout without installing

from combustiveis import charts, sample, storage, transforms  # noqa: E402
from combustiveis.schema import REGIONS  # noqa: E402

PARQUET_DIR = Path(os.environ.get("ANP_PARQUET_DIR", storage.PARQUET_DIR))

st.set_page_config(page_title="Brazil fuel prices (ANP)", page_icon="⛽", layout="wide")


@st.cache_resource(show_spinner="Loading data…")
def get_connection(parquet_dir: str):
    path = Path(parquet_dir)
    if not storage.parquet_files(path):
        storage.ingest_file(sample.SAMPLE_FILE, path)
    return storage.connect(path)


con = get_connection(str(PARQUET_DIR)).cursor()
opts = transforms.options(con)

st.title("⛽ Brazil fuel prices — ANP price survey")
if storage.is_sample_only(PARQUET_DIR):
    st.warning(
        "**Synthetic sample data.** These numbers are generated with the official ANP layout to demo the "
        "app offline. Run `python -m combustiveis download --years 2023 2024` to load the real survey.",
        icon="⚠️",
    )

# ---------------------------------------------------------------- filters
with st.sidebar:
    st.header("Filters")
    produtos = opts["produtos"]
    produto = st.selectbox("Fuel", produtos, index=produtos.index("GASOLINA") if "GASOLINA" in produtos else 0)
    ufs = tuple(st.multiselect("States (empty = all)", opts["ufs"]))
    cidades = tuple(st.multiselect("Cities (empty = all)", transforms.municipios(con, ufs)))
    periodo = st.date_input(
        "Period",
        value=(opts["min_date"], opts["max_date"]),
        min_value=opts["min_date"],
        max_value=opts["max_date"],
    )
    start, end = periodo if isinstance(periodo, tuple) and len(periodo) == 2 else (opts["min_date"], opts["max_date"])
    st.caption("Source: ANP — Série Histórica de Preços de Combustíveis (open data).")

f = transforms.Filters(produto=produto, ufs=ufs, municipios=cidades, start=start, end=end)
k = transforms.kpis(con, f)

if not k["coletas"]:
    st.info("No price collections for this selection. Widen the filters.")
    st.stop()

# ---------------------------------------------------------------- KPIs
unit = k["unidade"] or ""
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric(
    "Average price",
    f"R$ {k['media']:.3f}",
    f"{k['variacao_pct']:+.1f}% in period" if k["variacao_pct"] is not None else None,
    delta_color="inverse",
)
c2.metric("Median", f"R$ {k['mediana']:.3f}")
c3.metric("Min / Max", f"{k['minimo']:.2f} / {k['maximo']:.2f}")
c4.metric("Stations", f"{int(k['postos']):,}")
c5.metric("Collections", f"{int(k['coletas']):,}")
st.caption(f"Prices in {unit}. Change = last month vs first month of the selection.")

tab_trend, tab_region, tab_spread, tab_data = st.tabs(["📈 Trends", "🗺️ Regional", "↔️ Price spread", "📋 Data"])

# ---------------------------------------------------------------- trends
with tab_trend:
    col_a, col_b = st.columns([1, 1])
    freq = col_a.radio("Granularity", ["week", "month"], horizontal=True, format_func=str.title)
    breakdown = col_b.radio(
        "Breakdown",
        [None, "regiao", "uf"],
        horizontal=True,
        format_func=lambda v: {None: "Selection", "regiao": "Region", "uf": "State"}[v],
    )
    trend = transforms.price_trend(con, f, freq=freq, by=breakdown)
    if breakdown == "regiao":
        trend["regiao"] = trend["regiao"].map(REGIONS).fillna(trend["regiao"])
    fig = px.line(
        trend,
        x="periodo",
        y="preco_medio",
        color=breakdown,
        markers=freq == "month",
        labels={"periodo": "", "preco_medio": f"Average price ({unit})", "regiao": "Region", "uf": "State"},
    )
    fig.update_layout(hovermode="x unified", height=430, margin=dict(t=20))
    st.plotly_chart(fig, width="stretch")

    margin = transforms.gross_margin(con, f)
    if not margin.empty:
        st.subheader("Gross margin (sale − purchase price)")
        st.caption("Only collections that report the purchase price (a minority in recent ANP files).")
        fig = px.bar(margin, x="periodo", y="margem_bruta", labels={"periodo": "", "margem_bruta": "R$"})
        fig.update_layout(height=300, margin=dict(t=10))
        st.plotly_chart(fig, width="stretch")

# ---------------------------------------------------------------- regional
with tab_region:
    reg = transforms.regional_comparison(con, f)
    left, right = st.columns([3, 2])
    with left:
        st.markdown("**Average price by state** (tile map, one square per state)")
        fig = charts.tile_map(reg)
        st.plotly_chart(fig, width="stretch")
    with right:
        fig = px.bar(
            reg,
            x="vs_media_pct",
            y="uf",
            orientation="h",
            color="vs_media_pct",
            color_continuous_scale="RdYlGn_r",
            labels={"vs_media_pct": "% vs selection average", "uf": ""},
        )
        fig.update_layout(height=480, margin=dict(t=10), coloraxis_showscale=False)
        st.plotly_chart(fig, width="stretch")
    summary = transforms.region_summary(con, f)
    summary["regiao"] = summary["regiao"].map(REGIONS).fillna(summary["regiao"])
    st.dataframe(
        summary.rename(
            columns={
                "regiao": "Region",
                "preco_medio": "Avg",
                "minimo": "Min",
                "maximo": "Max",
                "coletas": "Collections",
            }
        ),
        hide_index=True,
        width="stretch",
    )

# ---------------------------------------------------------------- spread
with tab_spread:
    disp = transforms.dispersion(con, f)
    st.caption(
        "Spread between stations of the same city in the **latest month** of the selection "
        "(one average price per station)."
    )
    if disp.empty:
        st.info("Not enough stations per city to compute the spread.")
    else:
        top = disp.head(15).assign(cidade=lambda d: d["municipio"] + " / " + d["uf"])
        fig = px.bar(
            top.sort_values("amplitude"),
            x="amplitude",
            y="cidade",
            orientation="h",
            hover_data={"minimo": ":.2f", "maximo": ":.2f", "postos": True, "cv_pct": ":.1f"},
            labels={"amplitude": "Max − min price (R$)", "cidade": ""},
        )
        fig.update_layout(height=460, margin=dict(t=10))
        st.plotly_chart(fig, width="stretch")
        cheap, pricey = st.columns(2)
        cols = ["municipio", "uf", "mediana", "postos"]
        cheap.markdown("**Cheapest cities (median)**")
        cheap.dataframe(disp.nsmallest(10, "mediana")[cols], hide_index=True, width="stretch")
        pricey.markdown("**Most expensive cities (median)**")
        pricey.dataframe(disp.nlargest(10, "mediana")[cols], hide_index=True, width="stretch")
    brands = transforms.brand_comparison(con, f)
    fig = px.bar(
        brands, x="bandeira", y="preco_medio", text_auto=".3f", labels={"bandeira": "Brand", "preco_medio": ""}
    )
    fig.update_layout(height=320, margin=dict(t=30), title="Average price by brand")
    st.plotly_chart(fig, width="stretch")

# ---------------------------------------------------------------- data
with tab_data:
    rows = transforms.station_prices(con, f)
    st.dataframe(rows, hide_index=True, width="stretch", height=420)
    st.download_button(
        "Download CSV",
        rows.to_csv(index=False).encode("utf-8"),
        file_name=f"anp_{produto.lower().replace(' ', '_')}.csv",
        mime="text/csv",
    )
