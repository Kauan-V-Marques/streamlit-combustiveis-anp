# Brazil fuel prices dashboard (ANP open data)

[![CI](https://github.com/Kauan-V-Marques/streamlit-combustiveis-anp/actions/workflows/ci.yml/badge.svg)](https://github.com/Kauan-V-Marques/streamlit-combustiveis-anp/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)
![License](https://img.shields.io/badge/license-MIT-green)

An end-to-end data project on the fuel price survey that ANP (Brazil's oil, gas and biofuels
agency) publishes as open data: the **"Série Histórica de Preços de Combustíveis"**. It downloads
the official CSVs, cleans them, stores them as Parquet, queries them with DuckDB and serves a
Streamlit dashboard with filters by state, city, fuel and period.

> **About the data in this repo.** The official ANP portal (gov.br) was not reachable from the
> environment where this project was built, so the repository ships a **synthetic sample**
> (`data/sample/ca-amostra-sintetica-2023-2024.csv.gz`) that follows the exact official layout
> (same headers, `;` separator, decimal commas, `dd/mm/yyyy` dates, Windows-1252 encoding).
> Station names and CNPJs in the sample are fictitious and every number is generated.
> The **default path for real use is the downloader**: `python -m combustiveis download`.

## Objective

Answer the questions a pricing or market analyst asks about fuel retail in Brazil:

- How did the average price of each fuel change over time, nationally and by region/state?
- Which states and cities are the most and least expensive compared with the average?
- How large is the price spread between stations of the same city (where is it worth shopping around)?
- Do brands (*bandeiras*) price differently? What is the gross margin where the purchase price is reported?

## Skills demonstrated

| Resume skill | Where |
| --- | --- |
| Python data wrangling (pandas) | `parsing.py`: encodings, decimal commas, date formats, schema drift between old and new files |
| SQL / analytics | `transforms.py`: parameterized DuckDB queries: CTEs, aggregations, quantiles, coefficient of variation |
| Data engineering | download with retries → raw → Parquet (zstd) → DuckDB views; idempotent re-ingestion |
| Dashboards / data visualization | Streamlit + Plotly: KPIs, trends, tile map, rankings, spread analysis, CSV export |
| Software quality | 46 pytest tests (parsing, transforms, storage, downloader, Streamlit `AppTest`), ruff, GitHub Actions |

## Architecture

```mermaid
flowchart LR
    A[ANP open data portal<br/>ca-YYYY-0S.csv / glp-YYYY-0S.csv] -->|download.py<br/>retries, skip existing| B[(data/raw)]
    S[Synthetic sample<br/>official layout] -.->|offline / cloud demo| C
    B --> C[parsing.py<br/>encoding + separator sniffing<br/>decimal comma, dd/mm/yyyy<br/>header aliases, validation]
    C -->|storage.py| D[(Parquet<br/>one file per source)]
    D --> E[DuckDB<br/>view precos + weekly table]
    E --> F[transforms.py<br/>KPIs, trends, regional,<br/>spread, margin, brands]
    F --> G[Streamlit dashboard<br/>streamlit_app.py]
```

## Stack

Python 3.11+ · pandas · DuckDB · Parquet (pyarrow) · Streamlit · Plotly · requests · pytest · ruff · GitHub Actions

## How to run

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# Real data (default path): download the semiannual files and ingest them
python -m combustiveis download --years 2023 2024          # add --kinds ca glp for LPG too
# ...or ingest files you downloaded manually from the portal
python -m combustiveis ingest --files ~/Downloads/ca-2024-01.csv ~/Downloads/ca-2024-02.csv

# Offline demo: ingest the bundled synthetic sample
python -m combustiveis ingest --sample

streamlit run streamlit_app.py
```

If no Parquet file exists when the app starts, it ingests the synthetic sample automatically
and shows a "Synthetic sample data" banner, so it never starts empty. Once a real file is
ingested, the sample is left out of every query, so generated and official prices never mix
(restart the app after ingesting to pick up the new files).

The downloader uses the URL pattern `.../arquivos/shpc/dsas/{kind}/{kind}-{year}-{semester:02d}.csv`.
If ANP reorganizes the portal, pass the new pattern with `--template` or explicit links with `--url`.

Tests and lint:

```bash
pytest -v
ruff check . && ruff format --check .
```

### Deploy for free on Streamlit Community Cloud

1. Push this repository to GitHub (public).
2. Go to <https://share.streamlit.io>, sign in with GitHub and click **Create app**.
3. Pick the repository, branch `main` and main file `streamlit_app.py`; Python 3.12 under *Advanced settings*.
4. Deploy. The cloud installs `requirements.txt`, and the app ingests the bundled sample on first run.
5. To publish real data, run `python -m combustiveis download --years 2024` locally and commit the
   resulting `data/parquet/*.parquet` files (remove `data/parquet/` from `.gitignore`), or point
   `ANP_PARQUET_DIR` to a folder with Parquet files.

## Sample results

Screenshots taken locally with Playwright against the running app (**synthetic sample data**):

| Trends | Regional comparison | Price spread |
| --- | --- | --- |
| ![Trends](docs/img/dashboard-trends.png) | ![Regional](docs/img/dashboard-regional.png) | ![Spread](docs/img/dashboard-spread.png) |

What the dashboard shows on the sample (2023-2024, 27 states, 183 stations, 15,888 collections):

- Gasoline averaged **R$ 5.74/l**, up **22.8%** between Jan/2023 and Dec/2024; diesel S10 fell 7.0%.
- North-region states are the most expensive (AC +6.2%, PA +4.8% vs average), MG the cheapest (−7.2%).
- Ethanol is cheapest in producer states (SP, GO, MT, MG, MS, PR), as in the real market.
- The spread view ranks cities by max − min price among their stations in the latest month.

These figures only describe the synthetic sample; they are not real ANP statistics.

## Data dictionary (normalized)

| Column | Official header | Notes |
| --- | --- | --- |
| `data_coleta` | Data da Coleta | parsed from `dd/mm/yyyy` |
| `regiao`, `uf`, `municipio` | Regiao - Sigla, Estado - Sigla, Municipio | upper-cased, trimmed |
| `revenda`, `cnpj`, `bairro`, `cep` | Revenda, CNPJ da Revenda, Bairro, Cep | `Instalacao - Codigo` in old files maps to `cnpj` |
| `produto` | Produto | aliases unified (e.g. `OLEO DIESEL` → `DIESEL`) |
| `bandeira` | Bandeira | brand / white-label (`BRANCA`) |
| `valor_venda`, `valor_compra` | Valor de Venda, Valor de Compra | decimal comma → float; purchase price often empty |
| `unidade` | Unidade de Medida | filled from the product when missing (`R$ / litro`, `R$ / m³`, `R$ / 13 kg`) |

Rows with an invalid date, a missing or non-positive sale price or an invalid state code are
dropped and counted (`rejected`) during ingestion.

## Project structure

```
streamlit-combustiveis-anp/
├── streamlit_app.py          # dashboard (entry point for Streamlit Cloud)
├── src/combustiveis/
│   ├── schema.py             # official headers, aliases, units
│   ├── parsing.py            # read + normalize raw CSV / gz / zip
│   ├── download.py           # official file URLs, download with retries
│   ├── storage.py            # Parquet files + DuckDB views
│   ├── transforms.py         # analytical SQL used by the app
│   ├── charts.py             # tile map of Brazil (Plotly)
│   ├── geo.py                # states, regions, tile grid
│   ├── sample.py             # synthetic sample in the official layout
│   └── cli.py                # python -m combustiveis download | ingest | sample
├── data/sample/              # synthetic sample (versioned); raw/ and parquet/ are git-ignored
├── tests/                    # pytest + Streamlit AppTest
├── docs/img/                 # screenshots
├── .github/workflows/ci.yml  # ruff + pytest on Python 3.11 and 3.12
└── pyproject.toml
```

## License

MIT, see [LICENSE](LICENSE). ANP data is public open data published by the Brazilian government.
