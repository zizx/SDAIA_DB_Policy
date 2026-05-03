from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.classification import ClassificationResult
from app.schemas.column_profile import ColumnProfile
from app.schemas.compliance import ComplianceFinding, RiskScores
from app.schemas.debug import (
    BranchDecision,
    DebugRecord,
    PrivacyMode,
    ReviewItem,
    TimelineEvent,
    ToolCallRecord,
    ValidationEvent,
)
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

SUPPORTED_LLM_MODELS = {
    "inclusionai/ling-2.6-1t:free",
    "openai/gpt-4o-mini",
}


class ScanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    database: str = "northwind"
    policy: str = "saudi_pdpl_default"
    purpose: str = "development_testing"
    sample_size: int = Field(default=5, ge=1, le=50)
    enable_masking_preview: bool = True
    demo_mode: bool = False
    privacy_mode: PrivacyMode = PrivacyMode.EXTERNAL_LLM_LIMITED
    llm_model: str | None = "inclusionai/ling-2.6-1t:free"
    require_ai_agents: bool = True

    @field_validator("llm_model")
    @classmethod
    def validate_llm_model(cls, value: str | None) -> str | None:
        if value in {None, ""}:
            return None
        if value not in SUPPORTED_LLM_MODELS:
            raise ValueError(f"Unsupported LLM model: {value}")
        return value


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


class ReviewResolutionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str = "approved"
    correction: dict[str, Any] = Field(default_factory=dict)
    reviewer: str = "human"


class ScanState(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    scan_id: str
    scan_label: str | None = None
    status: str = "initialized"
    policy_source: dict[str, Any] = Field(default_factory=dict)
    policy_rule_pack: PolicyRulePack | None = None
    purpose: str = "development_testing"
    privacy_mode: PrivacyMode = PrivacyMode.EXTERNAL_LLM_LIMITED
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
    tool_call_records: list[ToolCallRecord] = Field(default_factory=list)
    validation_events: list[ValidationEvent] = Field(default_factory=list)
    branch_decisions: list[BranchDecision] = Field(default_factory=list)
    validation_attempts: dict[str, int] = Field(default_factory=dict)
    pending_review_items: list[ReviewItem] = Field(default_factory=list)
    agent_artifact_paths: dict[str, str] = Field(default_factory=dict)
    agent_handoffs: dict[str, Any] = Field(default_factory=dict)
    prompt_versions: dict[str, str] = Field(default_factory=dict)
    human_corrections: list[dict[str, Any]] = Field(default_factory=list)
    replay_comparisons: list[dict[str, Any]] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
