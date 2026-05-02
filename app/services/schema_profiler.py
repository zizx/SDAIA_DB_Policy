from __future__ import annotations

from typing import Any

from app.schemas.column_profile import ColumnProfile
from app.schemas.policy import PolicyRulePack
from app.services.db_connector import PostgresConnector
from app.services.deterministic_signals import apply_deterministic_signals


class DatabaseProfiler:
    def __init__(self, connector: PostgresConnector | None = None) -> None:
        self.connector = connector or PostgresConnector()

    def profile(self, policy: PolicyRulePack, sample_size: int = 5) -> list[ColumnProfile]:
        with self.connector.connect() as conn:
            rows = self._load_column_metadata(conn)
            pk_set = self._load_primary_keys(conn)
            fk_map = self._load_foreign_keys(conn)
            row_counts = self._load_row_counts(conn, {row["table_name"] for row in rows})

            profiles: list[ColumnProfile] = []
            for row in rows:
                table = row["table_name"]
                column = row["column_name"]
                samples = self._load_samples(conn, table, column, sample_size)
                fk = fk_map.get((table, column))
                profiles.append(
                    ColumnProfile(
                        table=table,
                        column=column,
                        data_type=row["data_type"],
                        is_nullable=row["is_nullable"] == "YES",
                        is_primary_key=(table, column) in pk_set,
                        is_foreign_key=fk is not None,
                        referenced_table=fk[0] if fk else None,
                        referenced_column=fk[1] if fk else None,
                        row_count=row_counts.get(table, 0),
                        sample_values=samples,
                    )
                )
        return apply_deterministic_signals(profiles, policy)

    def _load_column_metadata(self, conn: Any) -> list[dict[str, Any]]:
        query = """
            select table_name, column_name, data_type, is_nullable
            from information_schema.columns
            where table_schema = 'public'
            order by table_name, ordinal_position
        """
        with conn.cursor() as cur:
            cur.execute(query)
            return [
                {
                    "table_name": table_name,
                    "column_name": column_name,
                    "data_type": data_type,
                    "is_nullable": is_nullable,
                }
                for table_name, column_name, data_type, is_nullable in cur.fetchall()
            ]

    def _load_primary_keys(self, conn: Any) -> set[tuple[str, str]]:
        query = """
            select kcu.table_name, kcu.column_name
            from information_schema.table_constraints tc
            join information_schema.key_column_usage kcu
              on tc.constraint_name = kcu.constraint_name
             and tc.table_schema = kcu.table_schema
            where tc.constraint_type = 'PRIMARY KEY'
              and tc.table_schema = 'public'
        """
        with conn.cursor() as cur:
            cur.execute(query)
            return {(table, column) for table, column in cur.fetchall()}

    def _load_foreign_keys(self, conn: Any) -> dict[tuple[str, str], tuple[str, str]]:
        query = """
            select
              kcu.table_name,
              kcu.column_name,
              ccu.table_name as referenced_table,
              ccu.column_name as referenced_column
            from information_schema.table_constraints tc
            join information_schema.key_column_usage kcu
              on tc.constraint_name = kcu.constraint_name
             and tc.table_schema = kcu.table_schema
            join information_schema.constraint_column_usage ccu
              on ccu.constraint_name = tc.constraint_name
             and ccu.table_schema = tc.table_schema
            where tc.constraint_type = 'FOREIGN KEY'
              and tc.table_schema = 'public'
        """
        with conn.cursor() as cur:
            cur.execute(query)
            return {
                (table, column): (ref_table, ref_column)
                for table, column, ref_table, ref_column in cur.fetchall()
            }

    def _load_row_counts(self, conn: Any, tables: set[str]) -> dict[str, int]:
        counts: dict[str, int] = {}
        with conn.cursor() as cur:
            for table in tables:
                cur.execute(f'select count(*) from "{table}"')
                counts[table] = int(cur.fetchone()[0])
        return counts

    def _load_samples(self, conn: Any, table: str, column: str, sample_size: int) -> list[Any]:
        query = f'select distinct "{column}" from "{table}" where "{column}" is not null limit %s'
        with conn.cursor() as cur:
            cur.execute(query, (sample_size,))
            return [row[0] for row in cur.fetchall()]

