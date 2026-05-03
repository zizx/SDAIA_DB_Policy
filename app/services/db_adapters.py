from __future__ import annotations

from typing import Protocol

from app.schemas.column_profile import ColumnProfile
from app.schemas.policy import PolicyRulePack
from app.services.db_connector import PostgresConnector, config_for_database
from app.services.demo_profiler import DemoNorthwindProfiler
from app.services.schema_profiler import DatabaseProfiler


class DatabaseAdapter(Protocol):
    adapter_id: str
    display_name: str

    def profile(self, policy: PolicyRulePack, sample_size: int = 5) -> list[ColumnProfile]:
        ...


class DemoNorthwindAdapter:
    adapter_id = "demo_northwind"
    display_name = "Demo Northwind"

    def __init__(self, profiler: DemoNorthwindProfiler | None = None) -> None:
        self.profiler = profiler or DemoNorthwindProfiler()

    def profile(self, policy: PolicyRulePack, sample_size: int = 5) -> list[ColumnProfile]:
        return self.profiler.profile(policy, sample_size=sample_size)


class PostgresDatabaseAdapter:
    adapter_id = "postgres"
    display_name = "PostgreSQL Database"

    def __init__(
        self,
        adapter_id: str,
        display_name: str,
        profiler: DatabaseProfiler | None = None,
    ) -> None:
        self.adapter_id = adapter_id
        self.display_name = display_name
        self.profiler = profiler or DatabaseProfiler(
            PostgresConnector(config_for_database(adapter_id))
        )

    def profile(self, policy: PolicyRulePack, sample_size: int = 5) -> list[ColumnProfile]:
        return self.profiler.profile(policy, sample_size=sample_size)


class PostgresNorthwindAdapter(PostgresDatabaseAdapter):
    def __init__(self, profiler: DatabaseProfiler | None = None) -> None:
        super().__init__("northwind", "PostgreSQL Northwind", profiler)


class PostgresPagilaAdapter(PostgresDatabaseAdapter):
    def __init__(self, profiler: DatabaseProfiler | None = None) -> None:
        super().__init__("pagila", "PostgreSQL Pagila", profiler)


class DatabaseAdapterRegistry:
    def __init__(self, postgres_profiler: DatabaseProfiler | None = None) -> None:
        self._adapters: dict[str, DatabaseAdapter] = {
            "demo_northwind": DemoNorthwindAdapter(),
            "northwind": PostgresNorthwindAdapter(postgres_profiler),
            "pagila": PostgresPagilaAdapter(),
        }

    def get(self, database: str, demo_mode: bool = False) -> DatabaseAdapter:
        if demo_mode:
            return self._adapters["demo_northwind"]
        if database not in self._adapters:
            raise ValueError(f"Unsupported database adapter: {database}")
        return self._adapters[database]

    def list(self) -> list[dict[str, str]]:
        return [
            {"database": adapter.adapter_id, "display_name": adapter.display_name}
            for adapter in self._adapters.values()
        ]
