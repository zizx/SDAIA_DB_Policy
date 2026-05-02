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
        return cls(
            host=os.getenv("PDDB_DB_HOST", "localhost"),
            port=int(os.getenv("PDDB_DB_PORT", "5432")),
            name=os.getenv("PDDB_DB_NAME", "northwind"),
            user=os.getenv("PDDB_DB_USER", os.getenv("USER", "postgres")),
            password=os.getenv("PDDB_DB_PASSWORD", ""),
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


def diagnose_postgres(config: DatabaseConfig | None = None) -> dict[str, Any]:
    config = config or DatabaseConfig.from_env()
    result: dict[str, Any] = {
        "configured": {
            "host": config.host,
            "port": config.port,
            "database": config.name,
            "user": config.user,
            "password_set": bool(config.password),
            "env_overrides": sorted(
                key for key in os.environ if key.startswith("PDDB_DB_")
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
            "Confirm the Northwind database exists.",
            "Restart uvicorn after exporting PDDB_DB_* variables.",
        ]
        return result

    try:
        with PostgresConnector(config).connect():
            result["connection_ok"] = True
    except Exception as exc:
        result["error"] = str(exc)
        result["next_steps"] = [
            "Check PDDB_DB_NAME, PDDB_DB_USER, and PDDB_DB_PASSWORD.",
            "Confirm the configured user can connect to the Northwind database.",
            "Restart uvicorn after exporting corrected PDDB_DB_* variables.",
        ]
        return result

    result["next_steps"] = ["PostgreSQL is reachable and the configured database connection works."]
    return result
