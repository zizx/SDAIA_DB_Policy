from __future__ import annotations

from app.schemas.policy import PolicyRulePack


def normalize_name(value: str) -> str:
    return "".join(ch for ch in value.lower() if ch.isalnum())


def keyword_signals(table: str, column: str, policy: PolicyRulePack) -> list[str]:
    normalized_table = normalize_name(table)
    normalized_column = normalize_name(column)
    haystack = f"{normalized_table} {normalized_column}"
    signals: list[str] = []
    for category in policy.data_categories:
        for keyword in category.keywords:
            normalized_keyword = normalize_name(keyword)
            if normalized_keyword and normalized_keyword in haystack:
                signals.append(f"keyword:{keyword}:{category.name}")
                break
    return signals

