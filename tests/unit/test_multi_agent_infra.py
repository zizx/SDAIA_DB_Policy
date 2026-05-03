from pathlib import Path

from app.schemas.classification import ClassificationCategory, ClassificationResult
from app.schemas.column_profile import ColumnProfile
from app.schemas.common import Sensitivity
from app.schemas.scan import ScanRequest
from app.services.artifact_writer import RunArtifactWriter
from app.services.db_adapters import DatabaseAdapterRegistry
from app.services.masking_service import MaskingService
from app.services.policy_loader import load_policy_pack
from app.services.prompt_loader import active_prompt_version, load_prompt_registry
from app.workflows.graph import ComplianceWorkflow


def test_database_adapter_registry_selects_demo_mode():
    registry = DatabaseAdapterRegistry()

    adapter = registry.get("northwind", demo_mode=True)

    assert adapter.adapter_id == "demo_northwind"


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
        ScanRequest(database="demo_northwind", demo_mode=True, privacy_mode="local_only")
    )
    writer = RunArtifactWriter(tmp_path)

    writer.write_all(state)

    run_dir = tmp_path / state.scan_id
    assert (run_dir / "run_manifest.json").exists()
    assert (run_dir / "branch_decisions.jsonl").exists()
    assert (run_dir / "prompt_eval_summary.json").exists()

