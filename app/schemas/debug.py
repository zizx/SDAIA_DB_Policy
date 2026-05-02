from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import ValidationStatus, WorkflowStatus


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
    output_summary: str = ""
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None
