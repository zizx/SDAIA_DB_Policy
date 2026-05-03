from pathlib import Path
from types import SimpleNamespace

from app.schemas.classification import ClassificationCategory, ClassificationResult
from app.schemas.column_profile import ColumnProfile
from app.schemas.common import Sensitivity
from app.schemas.debug import WorkflowStatus
from app.schemas.scan import ScanRequest
from app.api.scans import _workflow_for_state
from app.services.artifact_writer import RunArtifactWriter
from app.services.db_adapters import DatabaseAdapterRegistry
from app.services.db_connector import config_for_database
from app.services.llm_client import LLMUnavailable
from app.services.masking_service import MaskingService
from app.services.model_factory import AgentRuntimeInfo
from app.services.policy_loader import load_policy_pack
from app.services.prompt_loader import active_prompt_version, load_prompt_registry
import app.workflows.graph as graph_module
from app.workflows.graph import ComplianceWorkflow


def test_database_adapter_registry_selects_demo_mode():
    registry = DatabaseAdapterRegistry()

    adapter = registry.get("northwind", demo_mode=True)

    assert adapter.adapter_id == "demo_northwind"


def test_database_adapter_registry_exposes_pagila():
    registry = DatabaseAdapterRegistry()

    adapter = registry.get("pagila")
    adapters = {item["database"] for item in registry.list()}

    assert adapter.adapter_id == "pagila"
    assert "pagila" in adapters


def test_pagila_config_uses_dedicated_database_name(monkeypatch):
    monkeypatch.setenv("PDDB_DB_HOST", "localhost")
    monkeypatch.setenv("PDDB_DB_NAME", "northwind")
    monkeypatch.setenv("PDDB_PAGILA_DB_NAME", "pagila_test")

    config = config_for_database("pagila")

    assert config.name == "pagila_test"
    assert config.host == "localhost"


def test_local_only_scan_disables_llm_client(monkeypatch):
    monkeypatch.setenv("PDDB_LLM_ENABLED", "true")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setenv("MODEL", "inclusionai/ling-2.6-1t:free")
    state = ComplianceWorkflow().initialize(
        ScanRequest(
            database="demo_northwind",
            demo_mode=True,
            privacy_mode="local_only",
            llm_model=None,
            require_ai_agents=False,
        )
    )

    workflow = _workflow_for_state(state)

    assert not workflow.llm_client.available


def test_prompt_registry_loads_active_classification_prompt():
    registry = load_prompt_registry()

    assert "classification_agent" in registry
    assert active_prompt_version("classification_agent", "fallback") == "classification_agent_v2.0"


def test_non_personal_masking_defaults_to_preserve():
    policy = load_policy_pack()
    profiles = [
        ColumnProfile(
            table="Products",
            column="ProductName",
            data_type="varchar",
            is_nullable=False,
            row_count=1,
            sample_values=["Chai"],
        )
    ]
    classifications = [
        ClassificationResult(
            table="Products",
            column="ProductName",
            category=ClassificationCategory.NON_PERSONAL,
            personal_data=False,
            sensitivity=Sensitivity.LOW,
            confidence=0.80,
            evidence={},
            reason="Product name is not personal data.",
            requires_human_review=True,
        )
    ]

    plan = MaskingService().generate_plan(profiles, classifications, policy)

    assert plan[0].action == "preserve"


def test_run_artifact_writer_creates_manifest(tmp_path: Path):
    state = ComplianceWorkflow().start(
        ScanRequest(
            database="demo_northwind",
            demo_mode=True,
            privacy_mode="local_only",
            llm_model=None,
            require_ai_agents=False,
        )
    )
    writer = RunArtifactWriter(tmp_path)

    writer.write_all(state)

    run_dir = tmp_path / state.scan_id
    assert (run_dir / "run_manifest.json").exists()
    assert (run_dir / "branch_decisions.jsonl").exists()
    assert (run_dir / "prompt_eval_summary.json").exists()
    assert (run_dir / "exports" / "report.md").exists()
    assert (run_dir / "exports" / "report.json").exists()
    assert (run_dir / "exports" / "masking-plan.json").exists()


def test_discovery_agent_retries_invalid_json_without_fallback(monkeypatch):
    class RetryDiscoveryLLM:
        available = True
        config = SimpleNamespace(provider="openrouter", model="fake-discovery", timeout_seconds=60)

        def __init__(self):
            self.names = []

        def request_json(self, **kwargs):
            self.names.append(kwargs["name"])
            if kwargs["name"] == "database_discovery_interpretation":
                raise LLMUnavailable("LLM returned non-JSON output")
            return {
                "discovery_summary": "Profiled demo schema and prepared a compact handoff.",
                "classification_handoff": ["Classify signaled columns with active policy evidence."],
                "risk_focus_tables": ["employees"],
                "evidence_gaps": ["Storage controls are not visible from schema profiling."],
            }

    monkeypatch.setattr(
        graph_module,
        "create_langchain_agent",
        lambda **_: (
            object(),
            AgentRuntimeInfo(
                runtime="langchain_create_agent",
                available=True,
                model="fake-discovery",
            ),
        ),
    )
    llm = RetryDiscoveryLLM()
    workflow = ComplianceWorkflow(llm_client=llm)
    state = workflow.initialize(
        ScanRequest(
            database="demo_northwind",
            demo_mode=True,
            privacy_mode="external_llm_limited",
            require_ai_agents=True,
        )
    )
    state.policy_rule_pack = load_policy_pack()

    workflow._run_database_discovery_node(state)

    debug = next(record for record in state.debug_records if record.agent_name == "Database Discovery Agent")
    event = next(item for item in state.agent_timeline if item.name == "Database Discovery Agent")
    assert llm.names == ["database_discovery_interpretation", "database_discovery_interpretation_retry"]
    assert debug.retry_count == 1
    assert debug.fallback_used is False
    assert debug.error is None
    assert event.status == WorkflowStatus.COMPLETED
