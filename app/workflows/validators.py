from __future__ import annotations

from app.schemas.classification import ClassificationResult
from app.schemas.column_profile import ColumnProfile
from app.schemas.compliance import ComplianceFinding, RiskScores, VALID_COMPLIANCE_STATUSES
from app.schemas.masking import MaskingPlanItem


class ValidationError(Exception):
    pass


def validate_classifications(
    profiles: list[ColumnProfile], results: list[ClassificationResult]
) -> None:
    known = {profile.identifier for profile in profiles}
    seen = set()
    for result in results:
        if result.identifier not in known:
            raise ValidationError(f"Unknown table/column in classification: {result.identifier}")
        if result.identifier in seen:
            raise ValidationError(f"Duplicate classification: {result.identifier}")
        seen.add(result.identifier)
        if result.confidence < 0 or result.confidence > 1:
            raise ValidationError(f"Invalid confidence: {result.identifier}")
    missing = known - seen
    if missing:
        raise ValidationError(f"Missing classifications: {sorted(missing)[:5]}")


def validate_findings(
    profiles: list[ColumnProfile], findings: list[ComplianceFinding], scores: RiskScores
) -> None:
    known = {profile.identifier for profile in profiles}
    for finding in findings:
        identifier = f"{finding.table}.{finding.column}"
        if identifier not in known:
            raise ValidationError(f"Unknown table/column in finding: {identifier}")
        if finding.status not in VALID_COMPLIANCE_STATUSES:
            raise ValidationError(f"Invalid finding status: {finding.status}")
    if not (0 <= scores.overall_score <= 100):
        raise ValidationError("Overall score out of range")
    for key, score in scores.column_scores.items():
        if key not in known:
            raise ValidationError(f"Unknown column score key: {key}")
        if not (0 <= score <= 100):
            raise ValidationError(f"Column score out of range: {key}")


def validate_masking_plan(
    profiles: list[ColumnProfile], masking_plan: list[MaskingPlanItem]
) -> None:
    known = {profile.identifier for profile in profiles}
    for item in masking_plan:
        identifier = f"{item.table}.{item.column}"
        if identifier not in known:
            raise ValidationError(f"Unknown table/column in masking plan: {identifier}")
        if item.modifies_original_database:
            raise ValidationError(f"Masking plan modifies original database: {identifier}")

