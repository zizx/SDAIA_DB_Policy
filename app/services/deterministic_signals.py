from __future__ import annotations

from app.schemas.column_profile import ColumnProfile
from app.schemas.policy import PolicyRulePack
from app.services.keyword_detector import keyword_signals, normalize_name
from app.services.regex_detector import regex_signals


def apply_deterministic_signals(
    profiles: list[ColumnProfile], policy: PolicyRulePack
) -> list[ColumnProfile]:
    updated: list[ColumnProfile] = []
    for profile in profiles:
        signals = list(profile.deterministic_signals)
        signals.extend(keyword_signals(profile.table, profile.column, policy))
        regex_rules = policy.detection_rules
        normalized_column = normalize_name(profile.column)
        if "postal" not in normalized_column:
            regex_rules = [rule for rule in regex_rules if rule.name != "postal_code"]
        signals.extend(regex_signals(profile.sample_values, regex_rules))

        normalized_type = profile.data_type.lower()
        if profile.is_primary_key:
            signals.append("key:primary")
        if profile.is_foreign_key:
            signals.append("key:foreign")
        if "date" in normalized_type or normalized_column.endswith("date"):
            signals.append("data_type:date")
        if any(token in normalized_type for token in ["bytea", "blob", "image", "binary"]):
            signals.append("data_type:binary")

        deduped = list(dict.fromkeys(signals))
        updated.append(profile.model_copy(update={"deterministic_signals": deduped}))
    return updated
