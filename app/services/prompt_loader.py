from __future__ import annotations

import json
from pathlib import Path


PROMPT_DIR = Path(__file__).resolve().parents[1] / "prompts"
REGISTRY_PATH = PROMPT_DIR / "registry.json"


PROMPT_FILES = {
    "policy_rule_agent_v2.0": "policy_rule_agent_v2.md",
    "policy_rule_agent_v1.0": "policy_rule_agent_v1.md",
    "database_discovery_agent_v2.0": "database_discovery_agent_v2.md",
    "database_discovery_agent_v1.0": "database_discovery_agent_v1.md",
    "classification_agent_v2.0": "classification_agent_v2.md",
    "classification_agent_v1.0": "classification_agent_v1.md",
    "classification_critic_agent_v2.0": "classification_critic_agent_v2.md",
    "classification_critic_agent_v1.0": "classification_critic_agent_v1.md",
    "classification_repair_agent_v2.0": "classification_repair_agent_v2.md",
    "classification_repair_agent_v1.0": "classification_repair_agent_v1.md",
    "compliance_scoring_agent_v2.0": "compliance_scoring_agent_v2.md",
    "compliance_scoring_agent_v1.0": "compliance_scoring_agent_v1.md",
    "remediation_reporting_agent_v2.0": "remediation_reporting_agent_v2.md",
    "remediation_reporting_agent_v1.0": "remediation_reporting_agent_v1.md",
}


def load_prompt_registry() -> dict:
    if not REGISTRY_PATH.exists():
        return {}
    try:
        loaded = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return loaded if isinstance(loaded, dict) else {}


def resolve_prompt_file(prompt_version: str) -> str:
    registry = load_prompt_registry()
    for agent_config in registry.values():
        versions = agent_config.get("versions", {}) if isinstance(agent_config, dict) else {}
        if prompt_version in versions:
            return versions[prompt_version].get("file", "")
    return PROMPT_FILES.get(prompt_version, "")


def active_prompt_version(agent_name: str, fallback: str) -> str:
    registry = load_prompt_registry()
    config = registry.get(agent_name, {})
    return config.get("active", fallback) if isinstance(config, dict) else fallback


def load_prompt(prompt_version: str) -> str:
    filename = resolve_prompt_file(prompt_version)
    if not filename:
        return ""
    path = PROMPT_DIR / filename
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8").strip()


def prompt_metadata(prompt_version: str) -> dict[str, str]:
    filename = resolve_prompt_file(prompt_version)
    return {
        "prompt_version": prompt_version,
        "prompt_file": filename,
        "prompt_loaded": bool(filename and (PROMPT_DIR / filename).exists()),
    }


def list_prompts() -> dict:
    return load_prompt_registry()
