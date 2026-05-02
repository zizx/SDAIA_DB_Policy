# PDDB Compliance MVP

FastAPI/LangGraph backend scaffold for a policy-aligned compliance and masking MVP.

The initial implementation follows the PRD/SRS split:

- Agents interpret policy, classifications, risk, remediation, and report text.
- Deterministic services execute database profiling, regex/keyword signals, validation, masking transforms, and report rendering.
- Schemas validate structured outputs.

## Run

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
