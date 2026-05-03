from datetime import datetime, timezone
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import ValidationStatus, WorkflowStatus


class BranchDecisionValue(StrEnum):
    VALID = "valid"
    RETRY = "retry"
    REPAIR = "repair"
    HUMAN_REVIEW = "human_review"
    FALLBACK = "fallback"
    SAFE_STOP = "safe_stop"
    COMPLETE = "complete"


class ReviewStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    CORRECTED = "corrected"
    REJECTED = "rejected"


class PrivacyMode(StrEnum):
    LOCAL_ONLY = "local_only"
    EXTERNAL_LLM_LIMITED = "external_llm_limited"
    EXTERNAL_LLM_REDACTED = "external_llm_redacted"


class DebugRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scan_id: str
    agent_name: str
    prompt_version: str
    model: str
    input_summary: dict[str, Any] = Field(default_factory=dict)
    output: dict[str, Any] = Field(default_factory=dict)
    conversation: list[dict[str, Any]] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)
    product_assessment: dict[str, Any] = Field(default_factory=dict)
    validation_status: ValidationStatus = ValidationStatus.NOT_RUN
    retry_count: int = 0
    fallback_used: bool = False
    error: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class TimelineEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    kind: str
    status: WorkflowStatus
    current_task: str
    start_time: datetime | None = None
    end_time: datetime | None = None
    validation_result: ValidationStatus = ValidationStatus.NOT_RUN
    retry_count: int = 0
    branch_decision: str | None = None
    tools_used: list[str] = Field(default_factory=list)
    critic_result: str | None = None
    human_review_status: str | None = None
    output_summary: str = ""
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None


class ToolCallRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scan_id: str
    agent_name: str
    tool_name: str
    input_summary: dict[str, Any] = Field(default_factory=dict)
    output_summary: dict[str, Any] = Field(default_factory=dict)
    status: ValidationStatus = ValidationStatus.PASSED
    error: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ValidationEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scan_id: str
    agent_name: str
    validator_name: str
    status: ValidationStatus
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    retry_available: bool = False
    next_route: str = ""
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class BranchDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scan_id: str
    from_node: str
    decision: BranchDecisionValue
    to_node: str
    reason: str
    state_summary: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ReviewItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_id: str
    scan_id: str
    review_type: str
    table: str | None = None
    column: str | None = None
    reason: str
    evidence: dict[str, Any] = Field(default_factory=dict)
    proposed_output: dict[str, Any] = Field(default_factory=dict)
    status: ReviewStatus = ReviewStatus.PENDING
    correction: dict[str, Any] = Field(default_factory=dict)
    reviewer: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    resolved_at: datetime | None = None


class AgentTraceArtifact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scan_id: str
    agent_name: str
    agent_role: str
    prompt_version: str
    model: str
    input_summary: dict[str, Any] = Field(default_factory=dict)
    tools_available: list[str] = Field(default_factory=list)
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    structured_output: dict[str, Any] = Field(default_factory=dict)
    critic_feedback: list[dict[str, Any]] = Field(default_factory=list)
    validation_events: list[dict[str, Any]] = Field(default_factory=list)
    branch_decision: dict[str, Any] = Field(default_factory=dict)
    retry_count: int = 0
    fallback_used: bool = False
    human_review_created: bool = False
    privacy_notes: list[str] = Field(default_factory=list)
    latency_ms: int | None = None
    token_usage: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
