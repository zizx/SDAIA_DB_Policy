from __future__ import annotations

import json
from dataclasses import replace
from time import perf_counter

from app.agents.policy_rule_agent import PROMPT_VERSION, PolicyRuleEngineeringAgent
from app.services.llm_client import LLMClient, LLMConfig, LLMUnavailable
from app.services.policy_loader import load_policy_pack, load_policy_source
from app.services.prompt_loader import load_prompt


def timed_call(label: str, client: LLMClient, **kwargs) -> None:
    started = perf_counter()
    try:
        result = client.request_json(**kwargs)
        elapsed = perf_counter() - started
        print(json.dumps({"label": label, "ok": True, "elapsed_s": round(elapsed, 2), "keys": sorted(result.keys())}))
    except LLMUnavailable as exc:
        elapsed = perf_counter() - started
        print(json.dumps({"label": label, "ok": False, "elapsed_s": round(elapsed, 2), "error": str(exc)[:240]}))


def main() -> None:
    base = LLMConfig.from_env()
    config = replace(base, timeout_seconds=90)
    client = LLMClient(config)
    agent = PolicyRuleEngineeringAgent(client)
    policy = load_policy_pack("saudi_pdpl_default")
    source = load_policy_source("saudi_pdpl_default")
    prompt = load_prompt(PROMPT_VERSION) or ""

    print(json.dumps({
        "provider": config.provider,
        "model": config.model,
        "available": client.available,
        "timeout_s": config.timeout_seconds,
        "policy_source_chars": len(source),
    }))

    timed_call(
        "tiny_json",
        client,
        name="tiny_json",
        system="Return JSON only: {\"ok\": true, \"note\": \"ready\"}.",
        payload={"task": "ping"},
        json_schema={
            "type": "object",
            "properties": {"ok": {"type": "boolean"}, "note": {"type": "string"}},
            "required": ["ok", "note"],
            "additionalProperties": False,
        },
    )

    timed_call(
        "policy_extraction_current",
        client,
        name="policy_rule_pack_generation",
        system=prompt,
        payload={
            "allowed_categories": [category.name for category in policy.data_categories],
            "allowed_detector_types": ["regex", "keyword", "data_type", "context"],
            "max_detection_rules": 12,
            "policy_source": agent._compact_source(source),
        },
        json_schema=agent._generation_schema(),
        max_tokens=2400,
    )


if __name__ == "__main__":
    main()
