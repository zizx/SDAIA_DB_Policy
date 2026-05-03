from __future__ import annotations

import re
from typing import Any

from app.schemas.policy import DetectionRule


DATE_LIKE_RE = re.compile(
    r"^\s*(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})"
)


def regex_signals(values: list[Any], rules: list[DetectionRule]) -> list[str]:
    signals: list[str] = []
    regex_rules = [rule for rule in rules if rule.type == "regex" and rule.pattern]
    for rule in regex_rules:
        compiled = re.compile(rule.pattern or "", re.IGNORECASE)
        for value in values:
            if value is None:
                continue
            text = str(value)
            if _skip_contextual_false_positive(text, rule):
                continue
            if compiled.search(text):
                signals.append(f"regex:{rule.name}")
                break
    return signals


def _skip_contextual_false_positive(value: str, rule: DetectionRule) -> bool:
    if rule.data_category != "contact_data":
        return False
    normalized_name = rule.name.lower()
    if "phone" not in normalized_name and "mobile" not in normalized_name:
        return False
    if DATE_LIKE_RE.match(value):
        return True
    digit_count = sum(character.isdigit() for character in value)
    return digit_count < 7
