from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ComplianceReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    executive_summary: str
    active_policy_pack: str
    processing_purpose: str
    agent_timeline: list[dict[str, Any]] = Field(default_factory=list)
    database_overview: dict[str, Any] = Field(default_factory=dict)
    classification_summary: dict[str, int] = Field(default_factory=dict)
    compliance_findings: list[dict[str, Any]] = Field(default_factory=list)
    risk_scores: dict[str, Any] = Field(default_factory=dict)
    score_explanation: dict[str, Any] = Field(default_factory=dict)
    human_review_summary: dict[str, Any] = Field(default_factory=dict)
    llm_warnings: list[str] = Field(default_factory=list)
    key_risks: list[str] = Field(default_factory=list)
    remediation_actions: list[str] = Field(default_factory=list)
    masking_plan: list[dict[str, Any]] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    markdown: str
