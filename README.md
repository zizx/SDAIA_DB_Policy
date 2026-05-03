# PDDB Compliance MVP

FastAPI/LangGraph backend scaffold for a policy-aligned compliance and masking MVP.

The initial implementation follows the PRD/SRS split:

- Agents interpret policy, classifications, risk, remediation, and report text.
- Deterministic services execute database profiling, regex/keyword signals, validation, masking transforms, and report rendering.
- Schemas validate structured outputs.

## Northwind Database Setup

The live PostgreSQL Northwind database is not stored in this repo. A new
machine must create/load its own `northwind` database, or run scans in demo
mode.

Follow [`docs/NORTHWIND_DB_SETUP.md`](docs/NORTHWIND_DB_SETUP.md) before
running a real database scan.

## Run

Fast path:

```bash
./scripts/start_app.sh
```

On macOS, you can also double-click `start_app.command` in the project folder.
Both launchers start the FastAPI app at `http://127.0.0.1:8000/` and open it in
the browser. If the virtual environment or dependencies are missing, the script
creates/installs them first.

Manual setup:

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e ".[test]"
uvicorn app.main:app --reload
```

Environment variables for PostgreSQL profiling:

```bash
PDDB_DB_HOST=localhost
PDDB_DB_PORT=5432
PDDB_DB_NAME=northwind
PDDB_DB_USER="$(whoami)"
PDDB_DB_PASSWORD=
```

Optional second PostgreSQL sample database adapter:

```bash
PDDB_PAGILA_DB_HOST=localhost
PDDB_PAGILA_DB_PORT=5432
PDDB_PAGILA_DB_NAME=pagila
PDDB_PAGILA_DB_USER="$(whoami)"
PDDB_PAGILA_DB_PASSWORD=
```

If the Pagila variables are omitted, the app reuses the normal PostgreSQL host,
port, user, and password, with database name `pagila`. The source database is
still read-only from the app's perspective.

For a local second-database demo, load the bundled Pagila-style sample:

```bash
/opt/homebrew/opt/postgresql@15/bin/psql -d postgres -f scripts/setup_pagila_sample.sql
```

Optional OpenRouter-backed agent mode:

```bash
API_KEY=...
MODEL=deepseek/deepseek-v4-pro
```

The app reads `.env` automatically. If `API_KEY` and `MODEL` are present, OpenRouter mode is
available. You can also use explicit names:

```bash
PDDB_LLM_PROVIDER=openrouter
OPENROUTER_API_KEY=...
PDDB_LLM_MODEL=deepseek/deepseek-v4-pro
```

When AI mode is available, selected schema metadata, deterministic signals, and limited sample
values may be sent to OpenRouter for interpretive reasoning. Remove or disable the key for fully
local deterministic scans.

## API

- `GET /health`
- `POST /scans`
- `GET /scans/{scan_id}/status`
- `GET /scans/{scan_id}/findings`
- `GET /scans/{scan_id}/report`
- `GET /scans/{scan_id}/masking-plan`
- `GET /scans/{scan_id}/debug`
- `POST /scans/{scan_id}/replay`
- `GET /policies`
- `GET /policies/{policy_id}`
- `POST /policies/validate`

## Current Scope

The code includes deterministic fallbacks so the workflow can run without an LLM during development. LangGraph is used when installed; otherwise the same node sequence runs directly.

## Multi-Agent Demo Mode

The workflow now exposes a LangGraph multi-agent control plane with explicit agent,
validator, critic, repair, and human-review gate nodes. Deterministic database and
validation services are available as safe tools, while AI agents remain bounded by
structured schemas and validation gates.

Useful trace endpoints:

- `GET /scans/{scan_id}/branch-decisions`
- `GET /scans/{scan_id}/tool-calls`
- `GET /scans/{scan_id}/review-items`
- `POST /scans/{scan_id}/resume`
- `GET /prompts`
- `POST /prompts/compare`

Each run writes iteration artifacts under `.data/runs/{scan_id}/`, including branch
decisions, tool calls, validation events, prompt evaluation summary, and improvement
recommendations. Scan setup supports `privacy_mode`: `local_only`,
`external_llm_limited`, or `external_llm_redacted`.
