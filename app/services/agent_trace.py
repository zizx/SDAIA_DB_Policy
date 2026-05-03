from __future__ import annotations

from time import perf_counter
from typing import Any

from app.services.llm_client import LLMClient


def start_timer() -> float:
    return perf_counter()


def elapsed_ms(started_at: float | None) -> int | None:
    if started_at is None:
        return None
    return round((perf_counter() - started_at) * 1000)


def prompt_excerpt(prompt: str | None, limit: int = 1600) -> str:
    text = (prompt or "").strip()
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "\n..."


def llm_metrics(
    client: LLMClient,
    *,
    attempted: bool,
    elapsed: int | None,
    fallback_used: bool,
    error: str | None,
    deadline_seconds: int | None = None,
    submitted_items: int = 0,
    eligible_items: int = 0,
) -> dict[str, Any]:
    return {
        "llm_available": client.available,
        "llm_attempted": attempted,
        "llm_provider": getattr(client.config, "provider", "test"),
        "llm_model": getattr(client.config, "model", "unknown"),
        "llm_deadline_seconds": deadline_seconds if deadline_seconds is not None else getattr(client.config, "timeout_seconds", None),
        "llm_elapsed_ms": elapsed,
        "llm_submitted_items": submitted_items,
        "llm_eligible_items": eligible_items,
        "fallback_used": fallback_used,
        "error": error,
    }


def llm_conversation(
    *,
    prompt_title: str,
    prompt: str | None,
    payload_title: str,
    payload_summary: dict[str, Any],
    outcome: str,
    error: str | None,
) -> list[dict[str, Any]]:
    turns = [
        {
            "role": "system",
            "title": prompt_title,
            "content": prompt_excerpt(prompt),
        },
        {
            "role": "user",
            "title": payload_title,
            "content": payload_summary,
        },
        {
            "role": "assistant",
            "title": "Outcome",
            "content": outcome,
        },
    ]
    if error:
        turns.append(
            {
                "role": "system",
                "title": "Fallback reason",
                "content": error,
            }
        )
    return turns


def assessment(
    *,
    attempted: bool,
    fallback_used: bool,
    error: str | None,
    deterministic_quality: str,
) -> dict[str, str]:
    if not attempted:
        return {
            "efficiency": "No LLM call was needed; deterministic rules handled this step locally.",
            "feasibility": "Good for repeatable MVP scans because the step does not depend on provider latency.",
            "quality": deterministic_quality,
        }
    if fallback_used:
        if error and "exceeded" not in str(error).lower():
            efficiency = "The provider returned output that failed this agent's guardrail validation."
        else:
            efficiency = "Provider latency exceeded the app deadline, so the workflow protected the user experience with fallback."
        return {
            "efficiency": efficiency,
            "feasibility": "Feasible for MVP with fallback, but production should tune model choice, deadline, and batching.",
            "quality": deterministic_quality,
        }
    return {
        "efficiency": "The LLM returned within the configured deadline.",
        "feasibility": "Good candidate for agentic enhancement when provider latency stays within the product SLA.",
        "quality": "LLM output passed schema validation and was merged without changing protected identifiers unexpectedly.",
    }
