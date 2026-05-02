from __future__ import annotations

import json
import multiprocessing as mp
import os
import queue
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, replace
from typing import Any

from app.services.env_loader import load_project_env


class LLMUnavailable(RuntimeError):
    pass


def _request_json_worker(
    config: "LLMConfig",
    name: str,
    system: str,
    payload: dict[str, Any],
    json_schema: dict[str, Any] | None,
    max_tokens: int | None,
    result_queue: "mp.Queue[dict[str, Any]]",
) -> None:
    try:
        data = LLMClient(config)._request_json_no_deadline(
            name=name,
            system=system,
            payload=payload,
            json_schema=json_schema,
            max_tokens=max_tokens,
        )
        result_queue.put({"ok": True, "data": data})
    except BaseException as exc:  # noqa: BLE001 - process boundary must serialize failures.
        result_queue.put({"ok": False, "error": f"{type(exc).__name__}: {exc}"})


@dataclass(frozen=True)
class LLMConfig:
    enabled: bool
    provider: str
    model: str
    api_key: str | None
    endpoint: str
    timeout_seconds: int

    @classmethod
    def from_env(cls) -> "LLMConfig":
        load_project_env()
        api_key = (
            os.getenv("OPENROUTER_API_KEY")
            or os.getenv("API_KEY")
            or os.getenv("OPENAI_API_KEY")
        )
        provider = os.getenv("PDDB_LLM_PROVIDER")
        if not provider:
            provider = "openrouter" if (os.getenv("OPENROUTER_API_KEY") or os.getenv("API_KEY")) else "openai"
        explicit_enabled = os.getenv("PDDB_LLM_ENABLED") or os.getenv("LLM_ENABLED")
        enabled = (
            explicit_enabled.lower() in {"1", "true", "yes"}
            if explicit_enabled is not None
            else bool(api_key and os.getenv("MODEL"))
        )
        return cls(
            enabled=enabled,
            provider=provider,
            model=os.getenv("PDDB_LLM_MODEL") or os.getenv("MODEL") or "gpt-4o-mini",
            api_key=api_key,
            endpoint=os.getenv("OPENROUTER_URL")
            if provider == "openrouter"
            else os.getenv("OPENAI_RESPONSES_URL", "https://api.openai.com/v1/responses"),
            timeout_seconds=int(os.getenv("PDDB_LLM_TIMEOUT_SECONDS", "120")),
        )


class LLMClient:
    def __init__(self, config: LLMConfig | None = None) -> None:
        self.config = config or LLMConfig.from_env()

    @property
    def available(self) -> bool:
        return (
            self.config.enabled
            and self.config.provider in {"openai", "openrouter"}
            and bool(self.config.api_key)
        )

    def status(self) -> dict[str, Any]:
        return {
            "enabled": self.config.enabled,
            "provider": self.config.provider,
            "model": self.config.model,
            "api_key_present": bool(self.config.api_key),
            "available": self.available,
            "timeout_seconds": self.config.timeout_seconds,
            "policy_timeout_seconds": int(os.getenv("PDDB_POLICY_LLM_TIMEOUT_SECONDS", "180")),
            "privacy_note": (
                "When enabled, selected schema metadata, deterministic signals, and limited sample values "
                "may be sent to the configured LLM provider for interpretive reasoning."
            ),
        }

    def request_json(
        self,
        *,
        name: str,
        system: str,
        payload: dict[str, Any],
        json_schema: dict[str, Any] | None = None,
        max_tokens: int | None = None,
        timeout_seconds: int | None = None,
    ) -> dict[str, Any]:
        timeout = max(1, timeout_seconds or self.config.timeout_seconds)
        config = replace(self.config, timeout_seconds=timeout)
        context = mp.get_context("spawn")
        result_queue: mp.Queue[dict[str, Any]] = context.Queue(maxsize=1)
        process = context.Process(
            target=_request_json_worker,
            args=(config, name, system, payload, json_schema, max_tokens, result_queue),
        )
        process.start()
        process.join(timeout)
        if process.is_alive():
            process.terminate()
            process.join(2)
            if process.is_alive():
                process.kill()
                process.join(2)
            raise LLMUnavailable(f"LLM request exceeded {timeout}s hard deadline")

        try:
            result = result_queue.get_nowait()
        except queue.Empty as exc:
            raise LLMUnavailable("LLM request exited without returning a result") from exc
        if result.get("ok"):
            return result["data"]
        raise LLMUnavailable(str(result.get("error", "LLM request failed")))

    def _request_json_no_deadline(
        self,
        *,
        name: str,
        system: str,
        payload: dict[str, Any],
        json_schema: dict[str, Any] | None = None,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        if not self.available:
            raise LLMUnavailable("LLM is not enabled or API key is not set")
        if self.config.provider == "openrouter":
            return self._request_openrouter_json(
                name=name,
                system=system,
                payload=payload,
                json_schema=json_schema,
                max_tokens=max_tokens,
            )
        body: dict[str, Any] = {
            "model": self.config.model,
            "input": [
                {"role": "system", "content": system},
                {
                    "role": "user",
                    "content": "Return JSON only.\n\n" + json.dumps(payload, default=str),
                },
            ],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": name,
                    "schema": json_schema or self._loose_object_schema(),
                    "strict": False,
                }
            },
        }
        if max_tokens:
            body["max_output_tokens"] = max_tokens
        request = urllib.request.Request(
            self.config.endpoint,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.config.timeout_seconds) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise LLMUnavailable(f"OpenAI request failed: {exc.code} {detail}") from exc
        except Exception as exc:
            raise LLMUnavailable(f"OpenAI request failed: {exc}") from exc

        text = self._extract_output_text(data)
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise LLMUnavailable(f"LLM returned non-JSON output: {text[:300]}") from exc
        if not isinstance(parsed, dict):
            raise LLMUnavailable("LLM JSON output must be an object")
        return parsed

    def _request_openrouter_json(
        self,
        *,
        name: str,
        system: str,
        payload: dict[str, Any],
        json_schema: dict[str, Any] | None = None,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        endpoint = self.config.endpoint or "https://openrouter.ai/api/v1/chat/completions"
        schema_text = json.dumps(json_schema or self._loose_object_schema(), default=str)
        body = {
            "model": self.config.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        system
                        + "\nReturn one valid JSON object only. Do not wrap it in Markdown. "
                        + f"The JSON must match this schema for {name}: {schema_text}"
                    ),
                },
                {"role": "user", "content": json.dumps(payload, default=str)},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0,
            "reasoning": {
                "effort": os.getenv("PDDB_LLM_REASONING_EFFORT", "none"),
                "exclude": True,
            },
        }
        provider_sort = os.getenv("PDDB_OPENROUTER_PROVIDER_SORT", "throughput").strip()
        if provider_sort:
            body["provider"] = {"sort": provider_sort, "allow_fallbacks": True}
        if max_tokens:
            body["max_tokens"] = max_tokens
        request = urllib.request.Request(
            endpoint,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "http://127.0.0.1:8000",
                "X-Title": "PDDB Compliance MVP",
            },
            method="POST",
        )
        for attempt in range(3):
            try:
                with urllib.request.urlopen(request, timeout=self.config.timeout_seconds) as response:
                    data = json.loads(response.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="replace")
                if exc.code == 429 and attempt < 2:
                    time.sleep(self._retry_after_seconds(detail, attempt))
                    continue
                raise LLMUnavailable(f"OpenRouter request failed: {exc.code} {detail}") from exc
            except Exception as exc:
                raise LLMUnavailable(f"OpenRouter request failed: {exc}") from exc

        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMUnavailable("OpenRouter response did not contain message content") from exc
        return self._parse_json_text(text)

    def _retry_after_seconds(self, detail: str, attempt: int) -> float:
        try:
            parsed = json.loads(detail)
            value = parsed.get("error", {}).get("metadata", {}).get("retry_after_seconds")
            if isinstance(value, (int, float)):
                return min(max(float(value), 0.5), 5.0)
        except json.JSONDecodeError:
            pass
        return float(attempt + 1)

    def _extract_output_text(self, data: dict[str, Any]) -> str:
        if isinstance(data.get("output_text"), str):
            return data["output_text"]
        for item in data.get("output", []):
            for content in item.get("content", []):
                if content.get("type") in {"output_text", "text"} and isinstance(content.get("text"), str):
                    return content["text"]
        raise LLMUnavailable("OpenAI response did not contain output text")

    def _parse_json_text(self, text: str) -> dict[str, Any]:
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.removeprefix("```json").removeprefix("```").strip()
            cleaned = cleaned.removesuffix("```").strip()
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise LLMUnavailable(f"LLM returned non-JSON output: {text[:300]}") from exc
        if not isinstance(parsed, dict):
            raise LLMUnavailable("LLM JSON output must be an object")
        return parsed

    def _loose_object_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "additionalProperties": True,
        }
