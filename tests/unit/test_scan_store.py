from pathlib import Path

from app.schemas.scan import ScanRequest
from app.services.scan_store import SQLiteScanStore
from app.workflows.graph import ComplianceWorkflow


def test_sqlite_scan_store_persists_state(tmp_path: Path):
    store = SQLiteScanStore(tmp_path / "scans.db")
    state = ComplianceWorkflow().initialize(
        ScanRequest(database="demo_northwind", demo_mode=True)
    )

    store.save(state)
    loaded = store.get(state.scan_id)

    assert loaded.scan_id == state.scan_id
    assert store.list()[0].scan_id == state.scan_id


def test_sqlite_scan_store_generates_daily_scan_labels(tmp_path: Path):
    store = SQLiteScanStore(tmp_path / "scans.db")
    first = ComplianceWorkflow().initialize(
        ScanRequest(database="demo_northwind", demo_mode=True)
    )
    first.scan_label = store.next_scan_label()
    store.save(first)
    second = ComplianceWorkflow().initialize(
        ScanRequest(database="demo_northwind", demo_mode=True)
    )
    second.scan_label = store.next_scan_label()

    assert first.scan_label.startswith("SCAN-")
    assert first.scan_label.endswith("-001")
    assert second.scan_label.endswith("-002")


def test_sqlite_scan_store_backfills_missing_scan_labels(tmp_path: Path):
    store = SQLiteScanStore(tmp_path / "scans.db")
    state = ComplianceWorkflow().initialize(
        ScanRequest(database="demo_northwind", demo_mode=True)
    )
    store.save(state)

    store.backfill_scan_labels()
    loaded = store.get(state.scan_id)

    assert loaded.scan_label is not None
    assert loaded.scan_label.startswith("SCAN-")
