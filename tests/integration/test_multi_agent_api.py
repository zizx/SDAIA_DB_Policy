from fastapi.testclient import TestClient

from app.api import scans
from app.main import app
from app.services.scan_store import SQLiteScanStore


def test_multi_agent_trace_endpoints(tmp_path, monkeypatch):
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

    branches = client.get(f"/scans/{scan_id}/branch-decisions")
    tools = client.get(f"/scans/{scan_id}/tool-calls")
    reviews = client.get(f"/scans/{scan_id}/review-items")
    report = client.get(f"/scans/{scan_id}/report")
    prompts = client.get("/prompts")

    assert branches.status_code == 200
    assert len(branches.json()["branch_decisions"]) >= 5
    assert tools.status_code == 200
    assert len(tools.json()["tool_calls"]) >= 3
    assert reviews.status_code == 200
    assert report.status_code == 200
    report_agent = next(
        event for event in report.json()["agent_timeline"] if event["name"] == "Report Agent"
    )
    assert report_agent["status"] == "completed"
    assert prompts.status_code == 200
    assert "classification_agent" in prompts.json()["prompts"]


def test_required_ai_agent_scan_rejects_local_only(tmp_path, monkeypatch):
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
        },
    )

    assert response.status_code == 400
    assert "Required AI-agent mode cannot run with privacy_mode=local_only" in response.json()["detail"]
