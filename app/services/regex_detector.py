from __future__ import annotations

import re
from typing import Any

from app.schemas.policy import DetectionRule


def regex_signals(values: list[Any], rules: list[DetectionRule]) -> list[str]:
    signals: list[str] = []
    regex_rules = [rule for rule in rules if rule.type == "regex" and rule.pattern]
    for rule in regex_rules:
        compiled = re.compile(rule.pattern or "", re.IGNORECASE)
        for value in values:
            if value is None:
                continue
            if compiled.search(str(value)):
                signals.append(f"regex:{rule.name}")
                break
    return signals

