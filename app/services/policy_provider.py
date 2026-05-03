from __future__ import annotations

from typing import Protocol

from app.schemas.policy import PolicyRulePack
from app.services.policy_loader import (
    list_policy_ids,
    load_policy_pack,
    load_policy_source,
    validate_policy_pack,
)


class PolicyProvider(Protocol):
    provider_id: str

    def load(self, policy_id: str) -> PolicyRulePack:
        ...

    def source(self, policy_id: str) -> str:
        ...


class FilePolicyProvider:
    provider_id = "file_policy_provider"

    def load(self, policy_id: str) -> PolicyRulePack:
        return load_policy_pack(policy_id)

    def source(self, policy_id: str) -> str:
        return load_policy_source(policy_id)

    def validate(self, payload: dict) -> PolicyRulePack:
        return validate_policy_pack(payload)

    def list_ids(self) -> list[str]:
        return list_policy_ids()


policy_provider = FilePolicyProvider()

