from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

from app.schemas.common import ValidationStatus, WorkflowStatus
from app.schemas.scan import ScanState


class SQLiteScanStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or Path(".data") / "scans.db"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_db()

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                create table if not exists scans (
                    scan_id text primary key,
                    state_json text not null,
                    created_at text not null,
                    updated_at text not null
                )
                """
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def save(self, state: ScanState) -> None:
        now = datetime.now(timezone.utc).isoformat()
        payload = state.model_dump_json()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                insert into scans (scan_id, state_json, created_at, updated_at)
                values (?, ?, ?, ?)
                on conflict(scan_id) do update set
                    state_json = excluded.state_json,
                    updated_at = excluded.updated_at
                """,
                (state.scan_id, payload, now, now),
            )

    def get(self, scan_id: str) -> ScanState:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "select state_json from scans where scan_id = ?",
                (scan_id,),
            ).fetchone()
        if row is None:
            raise KeyError(f"Scan not found: {scan_id}")
        return ScanState.model_validate_json(row[0])

    def list(self) -> list[ScanState]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "select state_json from scans order by created_at desc"
            ).fetchall()
        return [ScanState.model_validate_json(row[0]) for row in rows]

    def next_scan_label(self) -> str:
        today = datetime.now(timezone.utc).strftime("%y%m%d")
        prefix = f"SCAN-{today}-"
        labels = [
            state.scan_label
            for state in self.list()
            if state.scan_label and state.scan_label.startswith(prefix)
        ]
        serials = []
        for label in labels:
            try:
                serials.append(int(label.rsplit("-", 1)[1]))
            except (IndexError, ValueError):
                continue
        return f"{prefix}{max(serials, default=0) + 1:03d}"

    def mark_interrupted_scans(self) -> None:
        for state in self.list():
            complete = bool(state.agent_timeline) and all(
                event.status in {WorkflowStatus.COMPLETED, WorkflowStatus.FAILED, WorkflowStatus.SKIPPED}
                for event in state.agent_timeline
            )
            if state.errors or complete:
                continue
            state.errors.append("Scan was interrupted by a server restart or worker shutdown.")
            target = next(
                (event for event in state.agent_timeline if event.status == WorkflowStatus.RUNNING),
                None,
            ) or next(
                (event for event in state.agent_timeline if event.status == WorkflowStatus.PENDING),
                None,
            )
            if target:
                target.status = WorkflowStatus.FAILED
                target.validation_result = ValidationStatus.FAILED
                target.error = state.errors[-1]
            self.save(state)

    def backfill_scan_labels(self) -> None:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "select state_json, created_at from scans order by created_at"
            ).fetchall()
        counters: dict[str, int] = {}
        existing = set()
        pending: list[ScanState] = []
        for state_json, _created_at in rows:
            state = ScanState.model_validate_json(state_json)
            if state.scan_label:
                existing.add(state.scan_label)
                try:
                    date_part, serial_part = state.scan_label.removeprefix("SCAN-").rsplit("-", 1)
                    counters[date_part] = max(counters.get(date_part, 0), int(serial_part))
                except ValueError:
                    continue
            else:
                pending.append(state)
        for state in pending:
            started = next((event.start_time for event in state.agent_timeline if event.start_time), None)
            date_part = (started or datetime.now(timezone.utc)).strftime("%y%m%d")
            while True:
                counters[date_part] = counters.get(date_part, 0) + 1
                label = f"SCAN-{date_part}-{counters[date_part]:03d}"
                if label not in existing:
                    break
            existing.add(label)
            state.scan_label = label
            self.save(state)


scan_store = SQLiteScanStore()
