from __future__ import annotations

from collections import Counter
from typing import Any

from app.schemas.classification import ClassificationResult
from app.schemas.column_profile import ColumnProfile
from app.schemas.compliance import ComplianceFinding
from app.schemas.policy import PolicyRulePack


def policy_handoff(policy: PolicyRulePack, *, detection_limit: int = 24, risk_limit: int = 24) -> dict[str, Any]:
    return {
        "policy_id": policy.policy_id,
        "policy_name": policy.policy_name,
        "policy_version": policy.policy_version,
        "principles": [
            {
                "name": principle.name,
                "assessment_question": principle.assessment_question,
                "description": principle.description,
            }
            for principle in policy.principles
        ],
        "data_categories": [
            {
                "name": category.name,
                "personal_data": category.personal_data,
                "default_risk": category.default_risk.value,
                "keywords": category.keywords[:12],
                "regex_rules": category.regex_rules[:8],
                "recommended_actions": [action.value for action in category.recommended_actions],
            }
            for category in policy.data_categories
        ],
        "detection_rules": [
            {
                "name": rule.name,
                "type": rule.type,
                "data_category": rule.data_category,
                "pattern": rule.pattern,
                "keywords": rule.keywords[:12],
                "confidence": rule.confidence,
            }
            for rule in policy.detection_rules[:detection_limit]
        ],
        "risk_rules": [
            {
                "category": rule.category,
                "purpose": rule.purpose,
                "risk_level": rule.risk_level.value,
                "score_impact": rule.score_impact,
                "reason": rule.reason,
            }
            for rule in policy.risk_rules[:risk_limit]
        ],
        "masking_recommendations": [
            {
                "category": recommendation.category,
                "action": recommendation.action.value,
                "method": recommendation.method,
                "reason": recommendation.reason,
            }
            for recommendation in policy.masking_recommendations
        ],
    }


def profile_handoff(profiles: list[ColumnProfile], *, sample_limit: int = 3) -> list[dict[str, Any]]:
    return [
        {
            "table": profile.table,
            "column": profile.column,
            "identifier": profile.identifier,
            "data_type": profile.data_type,
            "is_nullable": profile.is_nullable,
            "is_primary_key": profile.is_primary_key,
            "is_foreign_key": profile.is_foreign_key,
            "referenced_table": profile.referenced_table,
            "row_count": profile.row_count,
            "sample_values": [str(value) for value in profile.sample_values[:sample_limit]],
            "deterministic_signals": profile.deterministic_signals[:10],
        }
        for profile in profiles
    ]


def classification_handoff(
    classifications: list[ClassificationResult],
    *,
    limit: int = 120,
) -> list[dict[str, Any]]:
    return [
        {
            "identifier": result.identifier,
            "table": result.table,
            "column": result.column,
            "category": result.category.value,
            "personal_data": result.personal_data,
            "sensitivity": result.sensitivity.value,
            "confidence": result.confidence,
            "requires_human_review": result.requires_human_review,
            "evidence": result.evidence,
            "reason": result.reason,
        }
        for result in classifications[:limit]
    ]


def finding_handoff(findings: list[ComplianceFinding], *, limit: int = 24) -> list[dict[str, Any]]:
    return [finding.model_dump(mode="json") for finding in findings[:limit]]


def classification_summary(classifications: list[ClassificationResult]) -> dict[str, int]:
    return dict(Counter(result.category.value for result in classifications))
