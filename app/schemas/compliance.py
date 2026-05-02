from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import RiskLevel


class ComplianceStatus(str):
    pass


VALID_COMPLIANCE_STATUSES = {
    "pass",
    "needs_review",
    "needs_remediation",
    "not_assessable",
}


class ComplianceFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    principle: str
    table: str
    column: str
    status: str
    risk_level: RiskLevel
    score_impact: int = Field(ge=0, le=100)
    reason: str
    recommendation: str


class RiskScores(BaseModel):
    model_config = ConfigDict(extra="forbid")

    column_scores: dict[str, int] = Field(default_factory=dict)
    principle_scores: dict[str, int] = Field(default_factory=dict)
    overall_score: int = Field(ge=0, le=100)
    explanations: dict[str, str] = Field(default_factory=dict)

