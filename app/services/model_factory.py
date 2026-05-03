from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

from app.services.env_loader import load_project_env
from app.services.llm_client import LLMClient, LLMConfig


@dataclass(frozen=True)
class AgentRuntimeInfo:
    runtime: str
    available: bool
    model: str
    reason: str | None = None


def langchain_model_name(config: LLMConfig | None = None) -> str:
    config = config or LLMConfig.from_env()
    if config.provider == "openrouter":
        return f"openrouter:{config.model}"
    return f"openai:{config.model}"


def _langchain_model_object(config: LLMConfig | None = None) -> Any:
    try:
        from langchain_openai import ChatOpenAI
    except ModuleNotFoundError:
        return langchain_model_name(config)
    config = config or LLMConfig.from_env()
    kwargs: dict[str, Any] = {
        "model": config.model,
        "api_key": config.api_key,
        "temperature": 0,
    }
    if config.provider == "openrouter":
        kwargs["base_url"] = config.endpoint or "https://openrouter.ai/api/v1"
    return ChatOpenAI(**kwargs)


def create_langchain_agent(
    *,
    system_prompt: str,
    tools: list[Any],
    llm_client: LLMClient | None = None,
) -> tuple[Any | None, AgentRuntimeInfo]:
    config = llm_client.config if llm_client else LLMConfig.from_env()
    try:
        from langchain.agents import create_agent
    except ModuleNotFoundError:
        return None, AgentRuntimeInfo(
            runtime="langchain_create_agent",
            available=False,
            model=langchain_model_name(config),
            reason="langchain is not installed in the current environment",
        )
    try:
        agent = create_agent(
            model=_langchain_model_object(config),
            tools=tools,
            system_prompt=system_prompt,
        )
    except Exception as exc:  # noqa: BLE001 - agent construction is optional for fallback.
        return None, AgentRuntimeInfo(
            runtime="langchain_create_agent",
            available=False,
            model=langchain_model_name(config),
            reason=str(exc),
        )
    return agent, AgentRuntimeInfo(
        runtime="langchain_create_agent",
        available=True,
        model=langchain_model_name(config),
    )


def llm_status() -> dict[str, Any]:
    status = LLMClient().status()
    _, runtime = create_langchain_agent(system_prompt="noop", tools=[])
    status["agent_runtime"] = runtime.__dict__
    return status
