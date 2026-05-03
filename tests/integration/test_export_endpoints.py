from fastapi.testclient import TestClient

from app.api import scans
from app.main import app
from app.services.scan_store import SQLiteScanStore


def test_report_and_masking_exports_are_downloadable(tmp_path, monkeypatch):
    store = SQLiteScanStore(tmp_path / "scans.db")
    monkeypatch.setattr(scans, "scan_store", store)
    client = TestClient(app)
    response = client.post(
        "/scans",
        json={
            "database": "demo_northwind",
            "policy": "saudi_pdpl_default",
            "purpose": "development_testing",
            "sample_size": 3,
            "enable_masking_preview": True,
            "demo_mode": True,
            "privacy_mode": "local_only",
            "llm_model": None,
            "require_ai_agents": False,
        },
    )
    assert response.status_code == 200
    scan_id = response.json()["scan_id"]

    status = client.get(f"/scans/{scan_id}/status")
    assert status.status_code == 200
    assert status.json()["status"] == "completed"

    markdown = client.get(f"/scans/{scan_id}/report/export?format=markdown")
    assert markdown.status_code == 200
    assert markdown.headers["content-disposition"].endswith(f'{scan_id}-report.md"')
    assert "Overall score" in markdown.text

    report_json = client.get(f"/scans/{scan_id}/report/export?format=json")
    assert report_json.status_code == 200
    assert report_json.json()["risk_scores"]["overall_score"] >= 0

    masking_csv = client.get(f"/scans/{scan_id}/masking-plan/export?format=csv")
    assert masking_csv.status_code == 200
    assert "table,column,action" in masking_csv.text
