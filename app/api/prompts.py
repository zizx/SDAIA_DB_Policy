from __future__ import annotations

from fastapi import APIRouter

from app.services.prompt_loader import list_prompts, load_prompt


router = APIRouter(prefix="/prompts", tags=["prompts"])


@router.get("")
def get_prompts() -> dict:
    return {"prompts": list_prompts()}


@router.get("/{prompt_version}")
def get_prompt(prompt_version: str) -> dict:
    return {"prompt_version": prompt_version, "content": load_prompt(prompt_version)}


@router.post("/compare")
def compare_prompts(payload: dict) -> dict:
    left = str(payload.get("left", ""))
    right = str(payload.get("right", ""))
    left_text = load_prompt(left)
    right_text = load_prompt(right)
    return {
        "left": {"prompt_version": left, "chars": len(left_text)},
        "right": {"prompt_version": right, "chars": len(right_text)},
        "same": left_text == right_text,
    }

