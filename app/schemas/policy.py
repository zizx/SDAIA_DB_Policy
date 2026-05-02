from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import RiskLevel


class MaskingAction(StrEnum):
    PRESERVE = "preserve"
    MASK = "mask"
    SYNTHETIC_REPLACE = "synthetic_replace"
    GENERALIZE = "generalize"
    REDACT = "redact"
    REMOVE = "remove"
    DATE_SHIFT = "date_shift"
    AGE_BAND = "age_band"
    HUMAN_REVIEW = "human_review"


class DetectionRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    type: str = Field(pattern="^(regex|keyword|data_type|context)$")
    pattern: str | None = None
    keywords: list[str] = Field(default_factory=list)
    data_category: str
    confidence: float = Field(ge=0.0, le=1.0)


class DataCategory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    keywords: list[str] = Field(default_factory=list)
    regex_rules: list[str] = Field(default_factory=list)
    default_risk: RiskLevel
    recommended_actions: list[MaskingAction] = Field(default_factory=list)
    personal_data: bool = True


class Principle(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    assessment_question: str
    description: str


class RiskRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str
    purpose: str
    risk_level: RiskLevel
    score_impact: int = Field(ge=0, le=100)
    reason: str


class MaskingRecommendation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str
    action: MaskingAction
    method: str
    reason: str


class PolicyRulePack(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: str
    policy_name: str
    policy_version: str
    data_categories: list[DataCategory]
    detection_rules: list[DetectionRule]
    principles: list[Principle]
    risk_rules: list[RiskRule]
    masking_recommendations: list[MaskingRecommendation]
    metadata: dict[str, Any] = Field(default_factory=dict)

