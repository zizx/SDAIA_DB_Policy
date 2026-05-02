from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app.schemas.policy import PolicyRulePack


POLICY_DIR = Path(__file__).resolve().parents[1] / "config" / "policies"
POLICY_SOURCE_DIR = POLICY_DIR / "sources"


def _load_mapping(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        try:
            import yaml
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                f"{path.name} is not JSON and PyYAML is not installed"
            ) from exc
        loaded = yaml.safe_load(text)
        if not isinstance(loaded, dict):
            raise ValueError(f"{path} must contain a mapping")
        return loaded


def list_policy_ids() -> list[str]:
    return sorted(path.stem for path in POLICY_DIR.glob("*.yaml"))


def load_policy_pack(policy_id: str = "saudi_pdpl_default") -> PolicyRulePack:
    path = POLICY_DIR / f"{policy_id}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Policy pack not found: {policy_id}")
    policy = PolicyRulePack.model_validate(_load_mapping(path))
    validate_policy_rule_pack_semantics(policy)
    return policy


def load_policy_source(policy_id: str = "saudi_pdpl_default") -> str:
    path = POLICY_SOURCE_DIR / f"{policy_id}.md"
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def validate_policy_pack(payload: dict[str, Any]) -> PolicyRulePack:
    policy = PolicyRulePack.model_validate(payload)
    validate_policy_rule_pack_semantics(policy)
    return policy


def validate_policy_rule_pack_semantics(policy: PolicyRulePack) -> None:
    errors: list[str] = []
    category_names = {category.name for category in policy.data_categories}
    if len(category_names) != len(policy.data_categories):
        errors.append("Data category names must be unique.")

    detection_names = {rule.name for rule in policy.detection_rules}
    regex_names = {rule.name for rule in policy.detection_rules if rule.type == "regex"}
    for rule in policy.detection_rules:
        if rule.data_category not in category_names:
            errors.append(f"Detection rule {rule.name} references unknown category {rule.data_category}.")
        if rule.type == "regex":
            if not rule.pattern:
                errors.append(f"Regex detection rule {rule.name} must include a pattern.")
                continue
            try:
                re.compile(rule.pattern)
            except re.error as exc:
                errors.append(f"Invalid regex for detection rule {rule.name}: {exc}.")
        elif rule.pattern:
            errors.append(f"Only regex detection rules may include a pattern: {rule.name}.")

    for category in policy.data_categories:
        for regex_rule in category.regex_rules:
            if regex_rule not in detection_names:
                errors.append(f"Category {category.name} references missing regex rule {regex_rule}.")
            elif regex_rule not in regex_names:
                errors.append(f"Category {category.name} references non-regex rule {regex_rule}.")

    for rule in policy.risk_rules:
        if rule.category not in category_names:
            errors.append(f"Risk rule references unknown category {rule.category}.")

    for recommendation in policy.masking_recommendations:
        if recommendation.category not in category_names:
            errors.append(f"Masking recommendation references unknown category {recommendation.category}.")

    if errors:
        raise ValueError("; ".join(errors))
