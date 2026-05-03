from pathlib import Path

from app.schemas.classification import ClassificationCategory, ClassificationResult
from app.schemas.column_profile import ColumnProfile
from app.schemas.common import Sensitivity
from app.schemas.scan import ScanRequest
from app.api.scans import _workflow_for_state
from app.services.artifact_writer import RunArtifactWriter
from app.services.db_adapters import DatabaseAdapterRegistry
from app.services.db_connector import config_for_database
from app.services.masking_service import MaskingService
from app.services.policy_loader import load_policy_pack
from app.services.prompt_loader import active_prompt_version, load_prompt_registry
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
    assert active_prompt_version("classification_agent", "fallback") == "classification_agent_v1.0"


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
