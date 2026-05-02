from fastapi.testclient import TestClient

from app.api import ai
from app.main import app
from app.services.policy_loader import load_policy_pack
from app.services.policy_rule_cache import PolicyRuleCache


def test_policy_cache_status_and_reset(tmp_path, monkeypatch):
    cache = PolicyRuleCache(tmp_path / "policy_rule_cache.json")
    policy = load_policy_pack("saudi_pdpl_default")
    cache.set("test-key", policy, {"source": "test"})
    monkeypatch.setattr(ai, "policy_rule_cache", cache)

    client = TestClient(app)

    status = client.get("/ai/policy-cache")
    assert status.status_code == 200
    assert status.json() == {"entries": 1}

    ai_status = client.get("/ai/status")
    assert ai_status.status_code == 200
    assert ai_status.json()["policy_cache_entries"] == 1

    reset = client.delete("/ai/policy-cache")
    assert reset.status_code == 200
    assert reset.json() == {"reset": True, "entries_removed": 1}

    assert client.get("/ai/policy-cache").json() == {"entries": 0}
