from __future__ import annotations

from copy import deepcopy
import os

from app.schemas.debug import DebugRecord
from app.schemas.policy import PolicyRulePack
from app.services.agent_trace import (
    assessment,
    elapsed_ms,
    llm_conversation,
    llm_metrics,
    start_timer,
)
from app.services.llm_client import LLMClient, LLMUnavailable
from app.services.policy_rule_cache import PolicyRuleCache, policy_rule_cache
from app.services.policy_loader import load_policy_pack, load_policy_source, validate_policy_pack
from app.services.prompt_loader import load_prompt, prompt_metadata


PROMPT_VERSION = "policy_rule_agent_v2.0"


class PolicyRuleEngineeringAgent:
    def __init__(
        self,
        llm_client: LLMClient | None = None,
        cache: PolicyRuleCache | None = None,
        cache_enabled: bool | None = None,
    ) -> None:
        self.llm_client = llm_client or LLMClient()
        self.cache = cache or policy_rule_cache
        self.cache_enabled = self.llm_client.available if cache_enabled is None and llm_client is None else bool(cache_enabled)

    def run(self, scan_id: str, policy_id: str) -> tuple[PolicyRulePack, DebugRecord]:
        fallback_policy = load_policy_pack(policy_id)
        source_text = load_policy_source(policy_id)
        policy = fallback_policy
        rule_inventory = self._rule_inventory(policy)
        prompt_text = load_prompt(PROMPT_VERSION) or ""
        fallback_used = False
        llm_error = None
        llm_attempted = False
        llm_elapsed_ms = None
        llm_response: dict | None = None
        policy_deadline_seconds = int(os.getenv("PDDB_POLICY_LLM_TIMEOUT_SECONDS", "75"))
        policy_source_payload = {
            "policy": {
                "policy_id": fallback_policy.policy_id,
                "policy_name": fallback_policy.policy_name,
                "policy_version": fallback_policy.policy_version,
                "source_ref": f"app/config/policies/sources/{policy_id}.md",
            },
            "allowed_categories": [category.name for category in fallback_policy.data_categories],
            "allowed_detector_types": ["regex", "keyword", "data_type", "context"],
            "max_detection_rules": 12,
            "policy_source_document": source_text,
            "policy_source": self._compact_source(source_text),
        }
        generation_mode = "approved_default_pack"
        validation_errors: list[str] = []
        normalization_notes: list[str] = []
        interpretation = {
            "policy_interpretation": "Loaded the approved default policy rule pack and validated its structured rules.",
            "risk_focus": [category.name for category in fallback_policy.data_categories[:5]],
            "feasibility_notes": [
                "Policy rules are structured enough for repeatable scoring.",
                "LLM generation is available when the provider returns a schema-valid and regex-valid rule pack.",
            ],
        }
        cache_key = self.cache.key(
            policy_id=policy_id,
            source_text=source_text,
            prompt_version=PROMPT_VERSION,
            prompt_text=prompt_text,
            model=self.llm_client.config.model if self.llm_client.available else "policy-pack-loader-v1",
        )
        if self.cache_enabled and self.llm_client.available:
            try:
                cached = self.cache.get(cache_key)
            except ValueError:
                cached = None
            if cached:
                cached_policy, cached_metadata = cached
                rule_inventory = self._rule_inventory(cached_policy)
                cached_interpretation = cached_metadata.get("interpretation", {})
                debug = DebugRecord(
                    scan_id=scan_id,
                    agent_name="Policy Rule Engineering Agent",
                    prompt_version=PROMPT_VERSION,
                    model=self.llm_client.config.model,
                    input_summary={
                        "policy_id": policy_id,
                        "policy_source_chars": len(source_text),
                        "principles": len(cached_policy.principles),
                        "data_categories": len(cached_policy.data_categories),
                        "risk_rules": len(cached_policy.risk_rules),
                        "regex_rules": rule_inventory["regex_rules"],
                        "keyword_rules": rule_inventory["keyword_rules"],
                        "data_type_rules": rule_inventory["data_type_rules"],
                        "context_rules": rule_inventory["context_rules"],
                        "llm_available": self.llm_client.available,
                        "cache_hit": True,
                        **prompt_metadata(PROMPT_VERSION),
                    },
                    output={
                        "policy_name": cached_policy.policy_name,
                        "policy_version": cached_policy.policy_version,
                        "generation_mode": "llm_generated_cached",
                        "cache_hit": True,
                        "policy_interpretation": cached_interpretation.get(
                            "policy_interpretation",
                            "Reused a validated AI-generated policy rule pack for the same source, prompt, and model.",
                        ),
                        "risk_focus": cached_interpretation.get(
                            "risk_focus",
                            [category.name for category in cached_policy.data_categories[:5]],
                        ),
                        "feasibility_notes": cached_interpretation.get(
                            "feasibility_notes",
                            ["Cached policy pack was revalidated before use."],
                        ),
                        "rule_inventory": rule_inventory,
                        "validation_errors": [],
                        "normalization_notes": ["Reused cached validated AI policy output for unchanged source, prompt, and model."],
                        "llm_payload_preview": policy_source_payload,
                        "llm_error": None,
                        "llm_response": cached_metadata.get("llm_response"),
                    },
                    conversation=llm_conversation(
                        prompt_title="Policy rule generation prompt",
                        prompt=prompt_text,
                        payload_title="Policy source cache key",
                        payload_summary={
                            "policy_id": policy_id,
                            "policy_source_chars": len(source_text),
                            "model": self.llm_client.config.model,
                            "cache_hit": True,
                        },
                        outcome="Reused cached validated AI policy output; no new provider call was needed for this unchanged policy source.",
                        error=None,
                    ),
                    metrics={
                        **llm_metrics(
                            self.llm_client,
                            attempted=False,
                            elapsed=None,
                            fallback_used=False,
                            error=None,
                            deadline_seconds=policy_deadline_seconds,
                            submitted_items=0,
                            eligible_items=1,
                        ),
                        "cache_hit": True,
                    },
                    product_assessment={
                        "efficiency": "Cached validated AI policy output avoided a repeated provider call for an unchanged policy source.",
                        "feasibility": "This is the expected production pattern: regenerate policy rules when policy source, prompt, or model changes.",
                        "quality": "Cached policy output is revalidated before use.",
                    },
                    validation_status="passed",
                    fallback_used=False,
                    error=None,
                )
                return cached_policy, debug
        if self.llm_client.available:
            try:
                llm_attempted = True
                timer = start_timer()
                response = self.llm_client.request_json(
                    name="policy_rule_pack_generation",
                    system=prompt_text,
                    payload=policy_source_payload,
                    json_schema=self._generation_schema(),
                    max_tokens=2400,
                    timeout_seconds=policy_deadline_seconds,
                )
                llm_response = response
                candidate_payload = response.get("policy_rule_pack")
                if candidate_payload:
                    candidate_payload, normalization_notes = self._canonicalize_candidate_payload(candidate_payload)
                    generated_policy = validate_policy_pack(candidate_payload)
                else:
                    generated_payload, normalization_notes = self._build_policy_from_extraction(
                        fallback_policy,
                        response,
                    )
                    generated_policy = validate_policy_pack(generated_payload)
                policy = generated_policy
                rule_inventory = self._rule_inventory(policy)
                generation_mode = "llm_generated_validated"
                interpretation = {
                    "policy_interpretation": response.get(
                        "policy_interpretation",
                        "Generated and validated a technical policy rule pack from the policy source.",
                    ),
                    "risk_focus": response.get("risk_focus", [category.name for category in policy.data_categories[:5]]),
                    "feasibility_notes": response.get(
                        "feasibility_notes",
                        ["Generated policy pack passed schema, category-reference, and regex validation."],
                    ),
                }
                if self.cache_enabled:
                    self.cache.set(
                        cache_key,
                        policy,
                        {
                            "interpretation": interpretation,
                            "llm_response": llm_response,
                            "prompt_version": PROMPT_VERSION,
                            "model": self.llm_client.config.model,
                        },
                    )
                llm_elapsed_ms = elapsed_ms(timer)
            except (LLMUnavailable, ValueError) as exc:
                llm_elapsed_ms = elapsed_ms(timer) if "timer" in locals() else None
                fallback_used = True
                llm_error = str(exc)
                validation_errors = [str(exc)]
                try:
                    source_payload, source_notes = self._derive_policy_from_source(
                        fallback_policy,
                        source_text,
                    )
                    policy = validate_policy_pack(source_payload)
                    normalization_notes.extend(source_notes)
                    rule_inventory = self._rule_inventory(policy)
                    generation_mode = "source_derived_validated_fallback"
                except ValueError as source_exc:
                    validation_errors.append(str(source_exc))
                    policy = fallback_policy
                    rule_inventory = self._rule_inventory(policy)
                    generation_mode = "fallback_approved_default_pack"
        outcome_text = "LLM was not used; approved default policy pack loaded and validated."
        if llm_attempted and not fallback_used:
            outcome_text = "LLM generated a PolicyRulePack from source text; validation passed and this scan used the generated rules."
        elif llm_attempted:
            outcome_text = "LLM policy extraction failed validation or timed out; a validated source-derived fallback policy pack was used."
        debug = DebugRecord(
            scan_id=scan_id,
            agent_name="Policy Rule Engineering Agent",
            prompt_version=PROMPT_VERSION,
            model=self.llm_client.config.model if self.llm_client.available else "policy-pack-loader-v1",
            input_summary={
                "policy_id": policy_id,
                "policy_source_chars": len(source_text),
                "principles": len(policy.principles),
                "data_categories": len(policy.data_categories),
                "risk_rules": len(policy.risk_rules),
                "regex_rules": rule_inventory["regex_rules"],
                "keyword_rules": rule_inventory["keyword_rules"],
                "data_type_rules": rule_inventory["data_type_rules"],
                "context_rules": rule_inventory["context_rules"],
                "llm_available": self.llm_client.available,
                **prompt_metadata(PROMPT_VERSION),
            },
            output={
                "policy_name": policy.policy_name,
                "policy_version": policy.policy_version,
                "generation_mode": generation_mode,
                "policy_interpretation": interpretation.get("policy_interpretation"),
                "risk_focus": interpretation.get("risk_focus", []),
                "feasibility_notes": interpretation.get("feasibility_notes", []),
                "rule_inventory": rule_inventory,
                "validation_errors": validation_errors,
                "normalization_notes": normalization_notes,
                "llm_payload_preview": policy_source_payload,
                "llm_error": llm_error,
                "llm_response": llm_response,
            },
            conversation=llm_conversation(
                prompt_title="Policy rule generation prompt",
                prompt=prompt_text,
                payload_title="Policy source sent for rule extraction",
                payload_summary={
                    "policy_id": policy_id,
                    "policy_source_chars": len(source_text),
                    "policy_source_excerpt": policy_source_payload["policy_source"],
                    "allowed_categories": policy_source_payload["allowed_categories"],
                    "allowed_detector_types": policy_source_payload["allowed_detector_types"],
                    "fallback_reference_categories": len(fallback_policy.data_categories),
                    "fallback_reference_rules": len(fallback_policy.detection_rules),
                },
                outcome=outcome_text,
                error=llm_error,
            ),
            metrics=llm_metrics(
                self.llm_client,
                attempted=llm_attempted,
                elapsed=llm_elapsed_ms,
                fallback_used=fallback_used,
                error=llm_error,
                deadline_seconds=policy_deadline_seconds,
                submitted_items=1 if llm_attempted else 0,
                eligible_items=1,
            ),
            product_assessment=assessment(
                attempted=llm_attempted,
                fallback_used=fallback_used,
                error=llm_error,
                deterministic_quality="The approved default policy pack is schema-valid and every regex compiles before scan execution.",
            ),
            validation_status="passed",
            fallback_used=fallback_used,
            error=llm_error,
        )
        return policy, debug

    def _generation_schema(self) -> dict:
        detection_rule_schema = {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "type": {"type": "string", "enum": ["regex", "keyword", "data_type", "context"]},
                "pattern": {"type": ["string", "null"]},
                "keywords": {"type": "array", "items": {"type": "string"}},
                "data_category": {"type": "string"},
                "confidence": {"type": "number", "minimum": 0, "maximum": 1},
            },
            "required": ["name", "type", "keywords", "data_category", "confidence"],
            "additionalProperties": False,
        }
        category_update_schema = {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "keywords": {"type": "array", "items": {"type": "string"}},
                "regex_rules": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["name"],
            "additionalProperties": False,
        }
        return {
            "type": "object",
            "properties": {
                "generated_detection_rules": {"type": "array", "items": detection_rule_schema},
                "category_updates": {"type": "array", "items": category_update_schema},
                "policy_interpretation": {"type": "string"},
                "risk_focus": {"type": "array", "items": {"type": "string"}},
                "feasibility_notes": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["generated_detection_rules", "category_updates", "policy_interpretation", "risk_focus", "feasibility_notes"],
            "additionalProperties": False,
        }

    def _technical_constraints(self, fallback_policy: PolicyRulePack) -> dict:
        return {
            "policy_id": fallback_policy.policy_id,
            "policy_name": fallback_policy.policy_name,
            "purpose": "development_testing",
            "detection_rule_types": ["regex", "keyword", "data_type", "context"],
            "required_categories": [category.name for category in fallback_policy.data_categories],
            "validation": [
                "Every detection rule data_category must match a data category name.",
                "Only regex rules may include pattern.",
                "Every regex pattern must compile.",
                "Category regex_rules must reference regex detection rule names.",
            ],
        }

    def _compact_source(self, source_text: str) -> str:
        keep_prefixes = (
            "Saudi PDPL",
            "personal data means",
            "- direct_identifier",
            "- contact_data",
            "- address_location_data",
            "- date_related_personal_data",
            "- free_text_risk",
            "- image_or_photo_data",
            "- employee_identifier",
            "- business_identifier",
            "- Keyword rules",
            "- Regex rules",
            "- Data-type",
        )
        lines = []
        for line in source_text.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith(keep_prefixes) or "personal data means" in stripped:
                lines.append(stripped)
        compact = "\n".join(lines)
        return compact or source_text[:1800]

    def _canonicalize_candidate_payload(self, payload: dict) -> tuple[dict, list[str]]:
        candidate = deepcopy(payload)
        notes: list[str] = []
        for rule in candidate.get("detection_rules", []):
            notes.extend(self._canonicalize_rule(rule))
        for category in candidate.get("data_categories", []):
            if isinstance(category.get("regex_rules"), list):
                category["regex_rules"] = self._dedupe(category["regex_rules"])
            if isinstance(category.get("keywords"), list):
                category["keywords"] = self._dedupe(category["keywords"])
        return candidate, notes

    def _build_policy_from_extraction(
        self,
        fallback_policy: PolicyRulePack,
        extraction: dict,
    ) -> tuple[dict, list[str]]:
        candidate = fallback_policy.model_dump(mode="json")
        candidate["policy_version"] = f"agent-generated-{fallback_policy.policy_version}"
        candidate["metadata"] = {
            **candidate.get("metadata", {}),
            "generation_source": "llm_policy_source_extraction",
            "base_policy_version": fallback_policy.policy_version,
            "review_status": "generated_validated_candidate",
        }
        notes: list[str] = []
        detection_rules_by_name = {
            rule["name"]: rule for rule in candidate.get("detection_rules", [])
        }

        for raw_rule in extraction.get("generated_detection_rules", []):
            if not isinstance(raw_rule, dict):
                notes.append("Skipped generated detection rule that was not an object.")
                continue
            rule = deepcopy(raw_rule)
            notes.extend(self._canonicalize_rule(rule))
            if not rule.get("name"):
                notes.append("Skipped generated detection rule without a name.")
                continue
            rule.setdefault("keywords", [])
            detection_rules_by_name[rule["name"]] = rule
        candidate["detection_rules"] = list(detection_rules_by_name.values())

        category_by_name = {
            category["name"]: category for category in candidate.get("data_categories", [])
        }
        for raw_update in extraction.get("category_updates", []):
            if not isinstance(raw_update, dict):
                continue
            if not raw_update.get("name") and raw_update.get("category"):
                raw_update = {**raw_update, "name": raw_update["category"]}
            category = category_by_name.get(raw_update.get("name"))
            if not category:
                notes.append(f"Skipped update for unknown category {raw_update.get('name', 'unknown')}.")
                continue
            if isinstance(raw_update.get("keywords"), list):
                category["keywords"] = self._dedupe([*category.get("keywords", []), *raw_update["keywords"]])
            if isinstance(raw_update.get("regex_rules"), list):
                category["regex_rules"] = self._dedupe([*category.get("regex_rules", []), *raw_update["regex_rules"]])
        return candidate, notes

    def _derive_policy_from_source(
        self,
        fallback_policy: PolicyRulePack,
        source_text: str,
    ) -> tuple[dict, list[str]]:
        source = source_text.lower()
        extraction = {
            "generated_detection_rules": [],
            "category_updates": [],
        }
        if "email" in source:
            extraction["generated_detection_rules"].append(
                {
                    "name": "email",
                    "type": "regex",
                    "pattern": r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
                    "keywords": ["email"],
                    "data_category": "contact_data",
                    "confidence": 0.95,
                }
            )
        if "phone" in source or "mobile" in source:
            extraction["generated_detection_rules"].extend(
                [
                    {
                        "name": "general_phone",
                        "type": "regex",
                        "pattern": r"\+?[0-9][0-9 .()/-]{6,}",
                        "keywords": ["phone", "mobile", "fax", "homephone"],
                        "data_category": "contact_data",
                        "confidence": 0.88,
                    },
                    {
                        "name": "saudi_mobile",
                        "type": "regex",
                        "pattern": r"(?:\+966|0)?5[0-9]{8}",
                        "keywords": ["mobile", "saudi_mobile"],
                        "data_category": "contact_data",
                        "confidence": 0.92,
                    },
                ]
            )
        if "postal" in source:
            extraction["generated_detection_rules"].append(
                {
                    "name": "postal_code",
                    "type": "regex",
                    "pattern": r"^[0-9A-Za-z -]{4,12}$",
                    "keywords": ["postal", "postcode"],
                    "data_category": "address_location_data",
                    "confidence": 0.6,
                }
            )
        if "date" in source:
            extraction["generated_detection_rules"].append(
                {
                    "name": "date_like",
                    "type": "regex",
                    "pattern": r"^[0-9]{4}-[0-9]{2}-[0-9]{2}",
                    "keywords": ["birthdate", "birth_date", "dob", "hiredate"],
                    "data_category": "date_related_personal_data",
                    "confidence": 0.7,
                }
            )
        extraction["category_updates"] = [
            {"name": "contact_data", "regex_rules": ["general_phone", "saudi_mobile", "email"]},
            {"name": "address_location_data", "regex_rules": ["postal_code"]},
            {"name": "date_related_personal_data", "regex_rules": ["date_like"]},
        ]
        candidate, notes = self._build_policy_from_extraction(fallback_policy, extraction)
        candidate["policy_version"] = f"source-derived-{fallback_policy.policy_version}"
        candidate["metadata"] = {
            **candidate.get("metadata", {}),
            "generation_source": "local_policy_source_extraction",
            "review_status": "source_derived_validated_fallback",
        }
        notes.append("Derived regex rules from the default policy source after LLM extraction was unavailable.")
        return candidate, notes

    def _dedupe(self, values: list) -> list:
        return list(dict.fromkeys(value for value in values if value))

    def _canonicalize_rule(self, rule: dict) -> list[str]:
        notes: list[str] = []
        name = rule.get("name", "unnamed_rule")
        if not rule.get("name") and rule.get("rule_name"):
            rule["name"] = rule["rule_name"]
            rule.pop("rule_name", None)
            name = rule["name"]
            notes.append(f"Mapped rule_name to name for {name}.")
        if not rule.get("data_category"):
            for alias in ("category", "category_name", "dataCategory"):
                if rule.get(alias):
                    rule["data_category"] = rule[alias]
                    notes.append(f"Mapped {alias} to data_category for {name}.")
                    break
        if not rule.get("type"):
            for alias in ("detector_type", "detectorType", "rule_type", "match_type"):
                if rule.get(alias):
                    rule["type"] = rule[alias]
                    notes.append(f"Mapped {alias} to type for {name}.")
                    break
        if not rule.get("pattern"):
            for alias in ("regex", "regex_pattern", "pattern_regex"):
                if rule.get(alias):
                    rule["pattern"] = rule[alias]
                    notes.append(f"Mapped {alias} to pattern for {name}.")
                    break
        if not rule.get("keywords") and isinstance(rule.get("keyword"), str):
            rule["keywords"] = [rule["keyword"]]
            notes.append(f"Mapped keyword to keywords for {name}.")

        original_type = rule.get("type")
        if isinstance(original_type, str):
            normalized_type = self._normalize_detector_type(original_type)
            if normalized_type != original_type:
                notes.append(f"Normalized detector type {original_type} to {normalized_type} for {name}.")
                rule["type"] = normalized_type
        if not rule.get("type"):
            rule["type"] = "regex" if rule.get("pattern") else "keyword" if rule.get("keywords") else "context"
            notes.append(f"Inferred detector type {rule['type']} for {name}.")

        if rule.get("type") != "regex" and rule.get("pattern"):
            notes.append(f"Removed non-regex pattern from {name}.")
            rule["pattern"] = None
        if rule.get("keywords") is None:
            notes.append(f"Converted null keywords to an empty list for {name}.")
            rule["keywords"] = []
        if isinstance(rule.get("keywords"), str):
            rule["keywords"] = [item.strip() for item in rule["keywords"].split(",") if item.strip()]
            notes.append(f"Converted comma-separated keywords to a list for {name}.")
        if isinstance(rule.get("confidence"), str):
            confidence_map = {"critical": 0.95, "high": 0.88, "medium": 0.72, "low": 0.55}
            normalized = confidence_map.get(rule["confidence"].strip().lower())
            if normalized is not None:
                notes.append(f"Converted confidence label {rule['confidence']} to {normalized} for {name}.")
                rule["confidence"] = normalized
        if rule.get("confidence") is None:
            for alias in ("confidence_score", "score", "probability"):
                if rule.get(alias) is not None:
                    rule["confidence"] = rule[alias]
                    notes.append(f"Mapped {alias} to confidence for {name}.")
                    break
        if isinstance(rule.get("confidence"), (int, float)):
            confidence = float(rule["confidence"])
            if confidence > 1:
                confidence = confidence / 100
                notes.append(f"Converted percentage confidence to decimal for {name}.")
            clamped = min(max(confidence, 0.0), 1.0)
            if clamped != confidence:
                notes.append(f"Clamped confidence to {clamped} for {name}.")
            rule["confidence"] = clamped
        if rule.get("confidence") is None:
            defaults = {"regex": 0.86, "keyword": 0.74, "data_type": 0.7, "context": 0.62}
            rule["confidence"] = defaults.get(rule.get("type"), 0.62)
            notes.append(f"Added default confidence {rule['confidence']} for {name}.")

        allowed_keys = {"name", "type", "pattern", "keywords", "data_category", "confidence"}
        for key in list(rule.keys()):
            if key not in allowed_keys:
                rule.pop(key, None)
                notes.append(f"Removed unsupported field {key} from {name}.")
        return notes

    def _normalize_detector_type(self, value: str) -> str:
        normalized = value.strip().lower().replace("-", "_").replace(" ", "_")
        aliases = {
            "regex_rule": "regex",
            "regular_expression": "regex",
            "regexp": "regex",
            "keyword_match": "keyword",
            "keywords": "keyword",
            "data_type_match": "data_type",
            "datatype": "data_type",
            "schema_type": "data_type",
            "contextual": "context",
            "context_rule": "context",
        }
        return aliases.get(normalized, normalized)

    def _rule_inventory(self, policy: PolicyRulePack) -> dict:
        by_type = {"regex": 0, "keyword": 0, "data_type": 0, "context": 0}
        rule_details = []
        for rule in policy.detection_rules:
            by_type[rule.type] = by_type.get(rule.type, 0) + 1
            rule_details.append(
                {
                    "name": rule.name,
                    "type": rule.type,
                    "category": rule.data_category,
                    "pattern": rule.pattern,
                    "keywords": rule.keywords[:8],
                    "confidence": rule.confidence,
                }
            )
        category_regex_count = sum(len(category.regex_rules) for category in policy.data_categories)
        category_regex_mappings = [
            {
                "category": category.name,
                "regex_rules": category.regex_rules,
            }
            for category in policy.data_categories
            if category.regex_rules
        ]
        return {
            "total_detection_rules": len(policy.detection_rules),
            "regex_rules": by_type.get("regex", 0) + category_regex_count,
            "keyword_rules": by_type.get("keyword", 0),
            "data_type_rules": by_type.get("data_type", 0),
            "context_rules": by_type.get("context", 0),
            "category_regex_rules": category_regex_count,
            "regex_rule_details": [rule for rule in rule_details if rule["type"] == "regex"],
            "keyword_rule_details": [rule for rule in rule_details if rule["type"] == "keyword"],
            "data_type_rule_details": [rule for rule in rule_details if rule["type"] == "data_type"],
            "context_rule_details": [rule for rule in rule_details if rule["type"] == "context"],
            "category_regex_mappings": category_regex_mappings,
            "examples": rule_details[:6],
        }
