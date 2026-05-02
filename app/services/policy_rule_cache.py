from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path
from typing import Any

from app.schemas.policy import PolicyRulePack
from app.services.policy_loader import validate_policy_pack


class PolicyRuleCache:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or Path(".data") / "policy_rule_cache.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def key(
        self,
        *,
        policy_id: str,
        source_text: str,
        prompt_version: str,
        prompt_text: str,
        model: str,
    ) -> str:
        payload = {
            "policy_id": policy_id,
            "source_sha256": self._sha256(source_text),
            "prompt_version": prompt_version,
            "prompt_sha256": self._sha256(prompt_text),
            "model": model,
        }
        return self._sha256(json.dumps(payload, sort_keys=True))

    def get(self, key: str) -> tuple[PolicyRulePack, dict[str, Any]] | None:
        data = self._read()
        item = data.get(key)
        if not isinstance(item, dict):
            return None
        policy_payload = item.get("policy_rule_pack")
        if not isinstance(policy_payload, dict):
            return None
        policy = validate_policy_pack(policy_payload)
        metadata = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
        return policy, metadata

    def set(
        self,
        key: str,
        policy: PolicyRulePack,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        with self._lock:
            data = self._read()
            data[key] = {
                "policy_rule_pack": policy.model_dump(mode="json"),
                "metadata": metadata or {},
            }
            self.path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")

    def count(self) -> int:
        return len(self._read())

    def clear(self) -> int:
        with self._lock:
            count = len(self._read())
            self.path.write_text("{}", encoding="utf-8")
            return count

    def _read(self) -> dict[str, Any]:
        with self._lock:
            if not self.path.exists():
                return {}
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                return {}
            return data if isinstance(data, dict) else {}

    def _sha256(self, value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()


policy_rule_cache = PolicyRuleCache()
