# NREL Trade Data Explorer

Dash app and DataWeb downloader for HTS import analysis by country, year, HTS code, and value/quantity metrics.

The intended workflow is cache-first:

1. A user creates a USITC DataWeb API token.
2. The user runs one download/refresh command.
3. The app stores a local normalized dataset.
4. The Dash UI performs all filtering, grouping, plotting, and export-style inspection from the local cache.
5. DataWeb is contacted again only when the user chooses to refresh the cache.

## Included Files

```text
app.py                 Dash visualization app
dataweb_client.py      DataWeb API downloader/cache builder
hts_codes.txt          Seed HTS groups and product/component code lists
requirements.txt       Python package requirements
AGENTS.md              Agent/developer operating notes
data/cache/            Local generated data cache, ignored by git
```

Generated data is intentionally not committed.

## Setup

Use Python 3.12 or similar.

```bash
cd nlr_trade_data_explorer
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## DataWeb API Token

Create a token at:

[https://dataweb.usitc.gov/api-key](https://dataweb.usitc.gov/api-key)

Set it as an environment variable. Do not paste tokens into source files.

```bash
export DATAWEB_API_TOKEN="your_dataweb_token"
```

## Build Or Refresh The Local Dataset

Default cache target:

```text
data/cache/dash_ready_trade_data.csv
```

Download the configured HTS group for the last 10 years:

```bash
python dataweb_client.py \
  --hts-file hts_codes.txt \
  --hts-group "All USITC format" \
  --years 2016 2017 2018 2019 2020 2021 2022 2023 2024 2025
```

If your environment uses a corporate/self-signed TLS certificate chain:

```bash
python dataweb_client.py \
  --hts-file hts_codes.txt \
  --hts-group "All USITC format" \
  --years 2016 2017 2018 2019 2020 2021 2022 2023 2024 2025 \
  --insecure-skip-tls-verify
```

Download only specific HTS codes:

```bash
python dataweb_client.py \
  --hts 8504220040 8504220080 \
  --years 2021 2022 2023 2024 2025
```

Inspect the API payload without downloading:

```bash
python dataweb_client.py \
  --hts 8535 \
  --years 2024 \
  --metrics customs_value first_unit \
  --dry-run
```

## Run The Dash App

```bash
python app.py
```

Open:

[http://127.0.0.1:8050](http://127.0.0.1:8050)

The app reads `data/cache/dash_ready_trade_data.csv` by default. To point it at another normalized CSV:

```bash
TRADE_DATA_CSV=/path/to/dash_ready_trade_data.csv python app.py
```

## Current App Features

- Searchable HTS dropdown by code and description.
- Multi-select HTS codes.
- Multi-select metrics.
- Multi-select years.
- Optional country filter.
- Top-N countries with Rest of World aggregation.
- Grouped or stacked bars.
- Optional grouping by HTS code and/or year.
- Time-series mode.
- Weighted `$/unit` calculation using `Customs Value / First Unit`.
- Summary cards for filtered dataset size and selected metric.
- Filterable/sortable record preview table.

## Cache Outputs

The downloader writes:

```text
data/cache/raw_api/                 Raw query/response JSON files
data/cache/batches/                 Parsed per-batch CSV files
data/cache/combined_imports.csv     Combined parsed DataWeb output
data/cache/dash_ready_trade_data.csv Normalized app-ready dataset
```

These files are ignored by git because they may be large and reproducible.

## Refresh Strategy

Recommended product behavior:

- Run a full refresh only when onboarding or changing the configured HTS universe.
- Run a recent-year refresh when new DataWeb annual data becomes available.
- Keep all analysis local between refreshes.

This makes the UI fast, reduces DataWeb API calls, and makes results reproducible.

## Product Next Steps

Useful next additions for a lab-wide version:

- In-app API token entry and validation.
- In-app refresh button with progress/status.
- Local HTS keyword index for product terms and synonyms.
- Saved component groups such as SBOS, EBOS, MVT, fasteners, tracker parts, and transformers.
- Parquet or DuckDB cache for faster large-dataset querying.
- User/session-level cache metadata, including last refresh time and year coverage.

