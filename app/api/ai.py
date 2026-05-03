from __future__ import annotations

from fastapi import APIRouter

from app.services.model_factory import llm_status
from app.services.policy_rule_cache import policy_rule_cache


router = APIRouter(prefix="/ai", tags=["ai"])


@router.get("/status")
def ai_status() -> dict:
    status = llm_status()
    status["policy_cache_entries"] = policy_rule_cache.count()
    return status


@router.get("/policy-cache")
def policy_cache_status() -> dict:
    return {"entries": policy_rule_cache.count()}


@router.delete("/policy-cache")
def reset_policy_cache() -> dict:
    return {"reset": True, "entries_removed": policy_rule_cache.clear()}
