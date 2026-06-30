# RBI Analytics Platform

A full-stack analytics dashboard for Reserve Bank of India (RBI) payment system statistics. Ingests raw monthly ATM/card data published by the RBI, runs a multi-stage cleaning and metrics pipeline, stores results in PostgreSQL, and serves them through a FastAPI REST API and a React dashboard.

---

## Features

- **Data pipeline** — Downloads, cleans, standardizes, and validates 53 months of RBI ATM/card XLSX reports (Apr 2022 – May 2026)
- **Metrics engine** — Computes KPIs, market share, growth rates, productivity ratios, bank rankings, and trend series
- **REST API** — FastAPI with 8 routers (`/kpi`, `/banks`, `/market-share`, `/growth`, `/productivity`, `/rankings`, `/trends`, `/health`), Swagger UI at `/docs`
- **Dashboard** — React 19 + Recharts dashboard with transaction volume trend, category pie chart, and top-10 bank bar chart
- **One-command deploy** — Docker Compose spins up PostgreSQL 17 + FastAPI + React/nginx; data loads automatically on first run

---

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript 6, Vite 8, Tailwind CSS 4, Recharts 3, TanStack Query 5 |
| API | FastAPI 0.138, SQLAlchemy 2, Pydantic 2, Uvicorn |
| Database | PostgreSQL 17 |
| Data pipeline | Polars 1.42, PyYAML |
| Infrastructure | Docker Compose, nginx |

---

## Quick Start

**Prerequisites:** Docker Desktop

```bash
git clone https://github.com/deekshajainsr/rbi-analytics-platform.git
cd rbi-analytics-platform
docker compose up --build
```

Open **http://localhost** — the dashboard loads once all three services are healthy (≈60s on first run while data loads into PostgreSQL).

| Service | URL |
|---|---|
| Dashboard | http://localhost |
| API (Swagger) | http://localhost:8000/docs |
| PostgreSQL | localhost:5432 / db `rbi_analytics` |

---

## Project Structure

```
rbi-analytics/
├── analytics/          # Pipeline modules: cleaning, standardization, metrics, validation
├── api/                # FastAPI app — routers, schemas, query helpers
├── config/             # Bank crosswalk, name aliases, units, schema mapping YAML
├── data/
│   ├── raw/            # 53 original RBI XLSX files
│   ├── cleaned/        # Cleaned Parquet files (one per month)
│   ├── analytics/      # Computed metrics Parquet files
│   └── master/         # Merged master dataset (CSV + Parquet)
├── database/           # SQLAlchemy models, session, loader, schema.sql
├── docker/             # nginx.conf, entrypoint.sh
├── frontend/           # React app (src/pages, src/components, src/api)
├── scripts/            # CLI scripts for each pipeline stage
├── tests/
├── docker-compose.yml
├── Dockerfile.api
└── Dockerfile.frontend
```

---

## Data Pipeline

The pipeline runs automatically inside the API container on first start. To run stages manually:

```bash
python scripts/inspect_dataset.py      # Inspect raw XLSX files
python scripts/clean_data.py           # Clean and normalize
python scripts/standardize_schema.py   # Map to canonical schema
python scripts/build_master_dataset.py # Merge into master dataset
python scripts/run_analytics.py        # Compute metrics
python scripts/load_postgres.py        # Load into PostgreSQL
python scripts/validate_pipeline.py    # Validate end-to-end
```

---

## API Endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Service health + table row counts |
| GET | `/banks` | List of all banks with metadata |
| GET | `/kpi` | Monthly KPI summary (system-level or by category) |
| GET | `/market-share` | Bank market share by metric |
| GET | `/growth` | Month-over-month and year-over-year growth |
| GET | `/productivity` | ATM/card productivity ratios |
| GET | `/rankings` | Bank rankings by metric |
| GET | `/trends` | Time-series trend data |

Full interactive docs: **http://localhost:8000/docs**

---

## Data Source

Raw data sourced from the [Reserve Bank of India ATM/Card Statistics](https://www.rbi.org.in/Scripts/ATMView.aspx) — monthly XLSX reports covering Apr 2022 through May 2026.
