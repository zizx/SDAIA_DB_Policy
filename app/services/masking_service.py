from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from app.schemas.classification import ClassificationCategory, ClassificationResult
from app.schemas.column_profile import ColumnProfile
from app.schemas.masking import MaskingPlanItem
from app.schemas.policy import MaskingAction, PolicyRulePack


def mask_value(value: Any, action: MaskingAction) -> str | None:
    if value is None:
        return None
    text = str(value)
    if action == MaskingAction.PRESERVE:
        return text
    if action == MaskingAction.MASK:
        return "*" * min(max(len(text), 4), 12)
    if action == MaskingAction.SYNTHETIC_REPLACE:
        return "Synthetic Person"
    if action == MaskingAction.GENERALIZE:
        return text.split(",")[-1].strip() if "," in text else "generalized"
    if action == MaskingAction.REDACT:
        return "[REDACTED]"
    if action == MaskingAction.REMOVE:
        return None
    if action == MaskingAction.DATE_SHIFT:
        if isinstance(value, (date, datetime)):
            shifted = value + timedelta(days=17)
            return shifted.isoformat()
        return "shifted_date"
    if action == MaskingAction.AGE_BAND:
        return "age_band"
    return "human_review"


class MaskingService:
    def generate_plan(
        self,
        profiles: list[ColumnProfile],
        classifications: list[ClassificationResult],
        policy: PolicyRulePack,
    ) -> list[MaskingPlanItem]:
        profile_map = {profile.identifier: profile for profile in profiles}
        recommendation_map = {
            recommendation.category: recommendation
            for recommendation in policy.masking_recommendations
        }
        plan: list[MaskingPlanItem] = []
        for result in classifications:
            profile = profile_map.get(result.identifier)
            recommendation = recommendation_map.get(result.category.value)
            action = recommendation.action if recommendation else MaskingAction.HUMAN_REVIEW
            method = recommendation.method if recommendation else "manual review required"
            reason = recommendation.reason if recommendation else result.reason
            if result.category in {
                ClassificationCategory.NON_PERSONAL,
                ClassificationCategory.BUSINESS_IDENTIFIER,
            }:
                action = MaskingAction.PRESERVE
                method = "leave unchanged"
                reason = "Non-personal and operational business identifier data is preserved by default."
            if result.category == ClassificationCategory.UNKNOWN:
                action = MaskingAction.HUMAN_REVIEW
                method = "manual review required"
                reason = "Unknown classification requires human review before masking decision."
            sample = profile.sample_values[0] if profile and profile.sample_values else None
            plan.append(
                MaskingPlanItem(
                    table=result.table,
                    column=result.column,
                    action=action,
                    method=method,
                    reason=reason,
                    example_before=None if sample is None else str(sample),
                    example_after=mask_value(sample, action),
                    modifies_original_database=False,
                )
            )
        return plan
