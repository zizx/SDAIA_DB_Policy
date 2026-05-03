# Northwind PostgreSQL Setup

This application does not ship with the live Northwind database. The code connects to PostgreSQL at runtime and expects a database named `northwind` unless you override the `PDDB_DB_*` environment variables.

Use this guide when cloning the project onto a new machine or preparing a GitHub repo for someone else to run.

## Quick Check: Run Without PostgreSQL

For demos or tests that do not need a real database server, use demo mode from the app UI or send scan requests with:

```json
{
  "database": "demo_northwind",
  "demo_mode": true,
  "require_ai_agents": false
}
```

Demo mode uses the built-in Northwind-style profiler and does not require PostgreSQL.

## Real Northwind Database Setup

### 1. Install PostgreSQL

Install PostgreSQL 15 or newer.

On macOS with Homebrew:

```bash
brew install postgresql@15
brew services start postgresql@15
```

Confirm PostgreSQL is reachable:

```bash
pg_isready -h localhost -p 5432
```

### 2. Create the `northwind` database

Use the same PostgreSQL user that will run the app. By default, the app uses your OS username.

```bash
createdb northwind
```

If you need an explicit user:

```bash
createdb -U your_postgres_user northwind
```

### 3. Load Northwind tables and data

This repo currently does not include a Northwind SQL dump. Use any PostgreSQL-compatible Northwind SQL file you trust, then import it:

```bash
psql -d northwind -f /path/to/northwind.sql
```

If your SQL file creates its own database, run it against the default `postgres` database instead:

```bash
psql -d postgres -f /path/to/northwind.sql
```

After import, confirm tables exist:

```bash
psql -d northwind -c "\dt"
```

You should see Northwind-style tables such as `customers`, `employees`, `orders`, `orderdetails`, `products`, `suppliers`, `categories`, and `shippers`.

### 4. Configure the application connection

Create or update `.env` in the project root:

```bash
PDDB_DB_HOST=localhost
PDDB_DB_PORT=5432
PDDB_DB_NAME=northwind
PDDB_DB_USER=your_postgres_user
PDDB_DB_PASSWORD=your_postgres_password
```

If your local PostgreSQL user does not require a password, leave it blank:

```bash
PDDB_DB_PASSWORD=
```

The `.env` file is ignored by Git and should not be committed.

### 5. Start the app

```bash
./scripts/start_app.sh
```

Or manually:

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e ".[test]"
uvicorn app.main:app --reload
```

### 6. Verify the app can connect

Open:

```text
http://127.0.0.1:8000/database/postgres/status?database=northwind
```

A healthy connection returns:

```json
{
  "database_adapter": "northwind",
  "port_reachable": true,
  "connection_ok": true
}
```

If `port_reachable` is false, PostgreSQL is not running or the host/port is wrong.

If `connection_ok` is false, check `PDDB_DB_NAME`, `PDDB_DB_USER`, and `PDDB_DB_PASSWORD`.

## How the App Uses Northwind

The app reads schema metadata and limited sample values from PostgreSQL. It does not modify the source database.

The connection path is:

1. `POST /scans` starts a scan.
2. `ComplianceWorkflow` selects the `northwind` database adapter.
3. `DatabaseProfiler` connects with `PostgresConnector`.
4. The profiler reads table/column metadata, primary keys, foreign keys, row counts, and limited sample values.
5. The agent workflow classifies columns and generates the Saudi PDPL compliance report.

Relevant files:

- `app/api/scans.py`
- `app/workflows/graph.py`
- `app/services/db_adapters.py`
- `app/services/schema_profiler.py`
- `app/services/db_connector.py`

## GitHub Notes

Uploading this repo to GitHub will not upload your live PostgreSQL database.

Only files committed to Git are uploaded. Do not commit database dumps unless you intentionally want to share them. Avoid committing files such as:

- `northwind.sql`
- `*.dump`
- `*.backup`
- `*.db`
- `*.sqlite`
- `.env`

`.env` is already ignored by `.gitignore`.
