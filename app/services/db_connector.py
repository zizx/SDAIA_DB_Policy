from __future__ import annotations

import os
import socket
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class DatabaseConfig:
    host: str = "localhost"
    port: int = 5432
    name: str = "northwind"
    user: str = os.getenv("USER", "postgres")
    password: str = ""

    @classmethod
    def from_env(cls) -> "DatabaseConfig":
        return cls.from_prefixed_env("PDDB_DB", default_name="northwind")

    @classmethod
    def from_prefixed_env(
        cls,
        prefix: str,
        default_name: str,
        fallback: "DatabaseConfig | None" = None,
    ) -> "DatabaseConfig":
        fallback = fallback or cls()
        return cls(
            host=os.getenv(f"{prefix}_HOST", fallback.host),
            port=int(os.getenv(f"{prefix}_PORT", str(fallback.port))),
            name=os.getenv(f"{prefix}_NAME", default_name),
            user=os.getenv(f"{prefix}_USER", fallback.user),
            password=os.getenv(f"{prefix}_PASSWORD", fallback.password),
        )


class PostgresConnector:
    def __init__(self, config: DatabaseConfig | None = None) -> None:
        self.config = config or DatabaseConfig.from_env()

    def connect(self) -> Any:
        try:
            import psycopg
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "psycopg is required for PostgreSQL profiling. Install project dependencies."
            ) from exc
        return psycopg.connect(
            host=self.config.host,
            port=self.config.port,
            dbname=self.config.name,
            user=self.config.user,
            password=self.config.password,
            connect_timeout=3,
        )


def config_for_database(database: str) -> DatabaseConfig:
    if database == "pagila":
        return DatabaseConfig.from_prefixed_env(
            "PDDB_PAGILA_DB",
            default_name="pagila",
            fallback=DatabaseConfig.from_env(),
        )
    return DatabaseConfig.from_env()


def diagnose_postgres(config: DatabaseConfig | None = None, database: str = "northwind") -> dict[str, Any]:
    config = config or config_for_database(database)
    result: dict[str, Any] = {
        "database_adapter": database,
        "configured": {
            "host": config.host,
            "port": config.port,
            "database": config.name,
            "user": config.user,
            "password_set": bool(config.password),
            "env_overrides": sorted(
                key
                for key in os.environ
                if key.startswith("PDDB_DB_") or key.startswith("PDDB_PAGILA_DB_")
            ),
        },
        "port_reachable": False,
        "connection_ok": False,
        "error": None,
        "next_steps": [],
    }
    try:
        with socket.create_connection((config.host, config.port), timeout=1):
            result["port_reachable"] = True
    except OSError as exc:
        result["error"] = f"PostgreSQL is not reachable at {config.host}:{config.port}: {exc}"
        result["next_steps"] = [
            "Start PostgreSQL locally or update PDDB_DB_HOST/PDDB_DB_PORT.",
            f"Confirm the {config.name} database exists.",
            "Restart uvicorn after exporting PDDB_DB_* variables.",
        ]
        return result

    try:
        with PostgresConnector(config).connect():
            result["connection_ok"] = True
    except Exception as exc:
        result["error"] = str(exc)
        result["next_steps"] = [
            "Check database name, user, and password environment variables.",
            f"Confirm the configured user can connect to the {config.name} database.",
            "Restart uvicorn after exporting corrected PDDB_DB_* variables.",
        ]
        return result

    result["next_steps"] = ["PostgreSQL is reachable and the configured database connection works."]
    return result
