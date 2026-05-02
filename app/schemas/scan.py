from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.classification import ClassificationResult
from app.schemas.column_profile import ColumnProfile
from app.schemas.compliance import ComplianceFinding, RiskScores
from app.schemas.debug import DebugRecord, TimelineEvent
from app.schemas.masking import MaskingPlanItem
from app.schemas.policy import PolicyRulePack
from app.schemas.report import ComplianceReport


SUPPORTED_PURPOSES = {
    "development_testing",
    "order_processing",
    "shipping",
    "customer_support",
    "analytics_reporting",
    "hr_management",
    "general_business",
}


class ScanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    database: str = "northwind"
    policy: str = "saudi_pdpl_default"
    purpose: str = "development_testing"
    sample_size: int = Field(default=5, ge=1, le=50)
    enable_masking_preview: bool = True
    demo_mode: bool = False


class ReplayRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    from_step: str
    prompt_version: str


class HumanCorrectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    table: str
    column: str
    corrected_category: str
    corrected_personal_data: bool
    note: str = ""
    reviewer: str = "human"


class ScanState(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    scan_id: str
    scan_label: str | None = None
    policy_source: dict[str, Any] = Field(default_factory=dict)
    policy_rule_pack: PolicyRulePack | None = None
    purpose: str = "development_testing"
    scan_config: dict[str, Any] = Field(default_factory=dict)
    column_profiles: list[ColumnProfile] = Field(default_factory=list)
    classification_results: list[ClassificationResult] = Field(default_factory=list)
    compliance_results: list[ComplianceFinding] = Field(default_factory=list)
    risk_scores: RiskScores | None = None
    masking_plan: list[MaskingPlanItem] = Field(default_factory=list)
    masking_preview: list[MaskingPlanItem] = Field(default_factory=list)
    report: ComplianceReport | None = None
    agent_timeline: list[TimelineEvent] = Field(default_factory=list)
    debug_records: list[DebugRecord] = Field(default_factory=list)
    human_corrections: list[dict[str, Any]] = Field(default_factory=list)
    replay_comparisons: list[dict[str, Any]] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
