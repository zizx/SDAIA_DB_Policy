from __future__ import annotations

from pathlib import Path


PROMPT_DIR = Path(__file__).resolve().parents[1] / "prompts"


PROMPT_FILES = {
    "policy_rule_agent_v1.0": "policy_rule_agent_v1.md",
    "classification_agent_v1.0": "classification_agent_v1.md",
    "compliance_scoring_agent_v1.0": "compliance_scoring_agent_v1.md",
    "remediation_reporting_agent_v1.0": "remediation_reporting_agent_v1.md",
}


def load_prompt(prompt_version: str) -> str:
    filename = PROMPT_FILES.get(prompt_version)
    if not filename:
        return ""
    path = PROMPT_DIR / filename
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8").strip()


def prompt_metadata(prompt_version: str) -> dict[str, str]:
    filename = PROMPT_FILES.get(prompt_version, "")
    return {
        "prompt_version": prompt_version,
        "prompt_file": filename,
        "prompt_loaded": bool(filename and (PROMPT_DIR / filename).exists()),
    }
