from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import ValidationError

from app.services.policy_loader import list_policy_ids, load_policy_pack, validate_policy_pack


router = APIRouter(prefix="/policies", tags=["policies"])


@router.get("")
def list_policies() -> dict[str, list[str]]:
    return {"policies": list_policy_ids()}


@router.post("/validate")
def validate_policy(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        policy = validate_policy_pack(payload)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors()) from exc
    return {"valid": True, "policy": policy.model_dump(mode="json")}


@router.get("/{policy_id}")
def get_policy(policy_id: str) -> dict[str, Any]:
    try:
        return load_policy_pack(policy_id).model_dump(mode="json")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
