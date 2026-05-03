from __future__ import annotations

from collections import Counter
import os
import time

from pydantic import ValidationError

from app.schemas.classification import ClassificationCategory, ClassificationResult
from app.schemas.column_profile import ColumnProfile
from app.schemas.common import Sensitivity
from app.schemas.debug import DebugRecord
from app.schemas.policy import PolicyRulePack
from app.services.llm_client import LLMClient, LLMUnavailable
from app.services.keyword_detector import normalize_name
from app.services.agent_trace import (
    assessment,
    elapsed_ms,
    llm_conversation,
    llm_metrics,
    start_timer,
)
from app.services.agent_context import policy_handoff, profile_handoff
from app.services.prompt_loader import load_prompt, prompt_metadata


PROMPT_VERSION = "classification_agent_v2.0"


EXPECTED_CLASSIFICATIONS: dict[tuple[str, str], ClassificationCategory] = {
    ("orders", "orderid"): ClassificationCategory.BUSINESS_IDENTIFIER,
    ("products", "productid"): ClassificationCategory.BUSINESS_IDENTIFIER,
    ("categories", "categoryid"): ClassificationCategory.BUSINESS_IDENTIFIER,
    ("employees", "employeeid"): ClassificationCategory.EMPLOYEE_IDENTIFIER,
    ("employees", "firstname"): ClassificationCategory.DIRECT_IDENTIFIER,
    ("employees", "lastname"): ClassificationCategory.DIRECT_IDENTIFIER,
    ("employees", "homephone"): ClassificationCategory.CONTACT_DATA,
    ("employees", "birthdate"): ClassificationCategory.DATE_RELATED_PERSONAL_DATA,
    ("employees", "address"): ClassificationCategory.ADDRESS_LOCATION_DATA,
    ("employees", "photo"): ClassificationCategory.IMAGE_OR_PHOTO_DATA,
    ("employees", "notes"): ClassificationCategory.FREE_TEXT_RISK,
    ("customers", "contactname"): ClassificationCategory.DIRECT_IDENTIFIER,
    ("customers", "phone"): ClassificationCategory.CONTACT_DATA,
    ("orders", "shipaddress"): ClassificationCategory.ADDRESS_LOCATION_DATA,
}


CATEGORY_SENSITIVITY = {
    ClassificationCategory.DIRECT_IDENTIFIER: Sensitivity.HIGH,
    ClassificationCategory.CONTACT_DATA: Sensitivity.HIGH,
    ClassificationCategory.ADDRESS_LOCATION_DATA: Sensitivity.HIGH,
    ClassificationCategory.DATE_RELATED_PERSONAL_DATA: Sensitivity.MEDIUM,
    ClassificationCategory.FREE_TEXT_RISK: Sensitivity.HIGH,
    ClassificationCategory.IMAGE_OR_PHOTO_DATA: Sensitivity.CRITICAL,
    ClassificationCategory.EMPLOYEE_IDENTIFIER: Sensitivity.MEDIUM,
    ClassificationCategory.BUSINESS_IDENTIFIER: Sensitivity.LOW,
    ClassificationCategory.QUASI_IDENTIFIER: Sensitivity.MEDIUM,
    ClassificationCategory.NON_PERSONAL: Sensitivity.LOW,
    ClassificationCategory.UNKNOWN: Sensitivity.LOW,
}


PERSONAL_CATEGORIES = {
    ClassificationCategory.DIRECT_IDENTIFIER,
    ClassificationCategory.CONTACT_DATA,
    ClassificationCategory.ADDRESS_LOCATION_DATA,
    ClassificationCategory.DATE_RELATED_PERSONAL_DATA,
    ClassificationCategory.FREE_TEXT_RISK,
    ClassificationCategory.IMAGE_OR_PHOTO_DATA,
    ClassificationCategory.EMPLOYEE_IDENTIFIER,
    ClassificationCategory.QUASI_IDENTIFIER,
}


CATALOG_REFERENCE_TABLES = {
    "categories",
    "city",
    "country",
    "film",
    "products",
    "orderdetails",
    "region",
    "territories",
    "usstates",
}

CATALOG_REFERENCE_COLUMNS = {
    "categoryname",
    "description",
    "picture",
    "productname",
    "quantityperunit",
    "unitprice",
    "quantity",
    "discount",
    "unitsinstock",
    "unitsonorder",
    "reorderlevel",
    "discontinued",
    "city",
    "country",
    "rating",
    "releaseyear",
    "regiondescription",
    "territorydescription",
    "statename",
    "stateabbr",
    "stateregion",
}

BUSINESS_ENTITY_TABLES = {
    "customers",
    "suppliers",
    "shippers",
}


class PersonalDataClassificationAgent:
    def __init__(self, llm_client: LLMClient | None = None) -> None:
        self.llm_client = llm_client or LLMClient()

    def run(
        self,
        scan_id: str,
        profiles: list[ColumnProfile],
        policy: PolicyRulePack,
        batch_size: int = 15,
        previous_agent_context: dict | None = None,
    ) -> tuple[list[ClassificationResult], DebugRecord]:
        previous_agent_context = previous_agent_context or {}
        results: list[ClassificationResult] = []
        for offset in range(0, len(profiles), batch_size):
            for profile in profiles[offset : offset + batch_size]:
                results.append(self.classify_profile(profile, policy))

        fallback_used = False
        llm_error = None
        llm_review_count = 0
        llm_submitted_count = 0
        llm_attempted = False
        llm_elapsed_ms = None
        llm_batch_timings: list[dict[str, object]] = []
        llm_responses: list[dict[str, object]] = []
        llm_normalization_notes: list[str] = []
        llm_retry_count = 0
        llm_failed_batches = 0
        prompt_text = load_prompt(PROMPT_VERSION) or ""
        selected_profiles: list[ColumnProfile] = []
        if self.llm_client.available:
            review_pairs = [
                (profile, result)
                for profile, result in zip(profiles, results, strict=True)
                if result.requires_human_review or result.category == ClassificationCategory.UNKNOWN
            ]
            review_profiles = [profile for profile, _ in review_pairs]
            llm_review_count = len(review_profiles)
            if review_profiles:
                max_profiles = int(os.getenv("PDDB_LLM_MAX_REVIEW_PROFILES", "60"))
                llm_batch_size = max(1, int(os.getenv("PDDB_LLM_REVIEW_BATCH_SIZE", "8")))
                llm_batch_retries = max(0, int(os.getenv("PDDB_LLM_BATCH_RETRIES", "1")))
                llm_batch_retry_delay_seconds = max(
                    0.0,
                    float(os.getenv("PDDB_LLM_BATCH_RETRY_DELAY_SECONDS", "2")),
                )
                fail_fast_on_batch_failure = os.getenv("PDDB_LLM_FAIL_FAST_ON_BATCH_FAILURE", "true").lower() != "false"
                selected_profiles = self._select_llm_review_profiles(review_pairs, max_profiles)
                llm_submitted_count = len(selected_profiles)
                llm_attempted = True
                timer = start_timer()
                llm_errors: list[str] = []
                successful_batches = 0
                for batch_number, batch_profiles in enumerate(
                    self._chunks(selected_profiles, llm_batch_size),
                    start=1,
                ):
                    batch_timer = start_timer()
                    try:
                        response, attempts, retry_errors = self._request_llm_classification_batch_with_retries(
                            batch_profiles,
                            policy,
                            prompt_text,
                            previous_agent_context=previous_agent_context,
                            max_retries=llm_batch_retries,
                            retry_delay_seconds=llm_batch_retry_delay_seconds,
                        )
                        llm_retry_count += max(0, attempts - 1)
                        llm_responses.append(
                            {
                                "batch": batch_number,
                                "profiles": len(batch_profiles),
                                "attempts": attempts,
                                "payload_preview": self._classification_payload(
                                    batch_profiles,
                                    policy,
                                    previous_agent_context,
                                ),
                                "response": response,
                            }
                        )
                        results = self._merge_llm_classification_response(
                            results,
                            batch_profiles,
                            response,
                            llm_normalization_notes,
                        )
                        successful_batches += 1
                        llm_batch_timings.append(
                            {
                                "batch": batch_number,
                                "profiles": len(batch_profiles),
                                "attempts": attempts,
                                "elapsed_ms": elapsed_ms(batch_timer),
                                "status": "completed",
                                "retry_errors": retry_errors,
                            }
                        )
                    except LLMUnavailable as exc:
                        error = str(exc)
                        llm_failed_batches += 1
                        llm_batch_timings.append(
                            {
                                "batch": batch_number,
                                "profiles": len(batch_profiles),
                                "elapsed_ms": elapsed_ms(batch_timer),
                                "status": "failed",
                                "error": error,
                            }
                        )
                        llm_errors.append(f"batch {batch_number}: {error}")
                        if fail_fast_on_batch_failure:
                            break
                llm_elapsed_ms = elapsed_ms(timer)
                if llm_errors:
                    fallback_used = True
                    llm_error = " | ".join(llm_errors)

        counts = Counter(result.category.value for result in results)
        configured_llm_batch_size = max(1, int(os.getenv("PDDB_LLM_REVIEW_BATCH_SIZE", "8")))
        llm_batch_count = (
            (llm_submitted_count + configured_llm_batch_size - 1)
            // configured_llm_batch_size
            if llm_submitted_count
            else 0
        )
        debug = DebugRecord(
            scan_id=scan_id,
            agent_name="Personal Data Classification Agent",
            prompt_version=PROMPT_VERSION,
            model=self.llm_client.config.model if self.llm_client.available else "deterministic-classifier-v1",
            input_summary={
                "column_profiles": len(profiles),
                "batch_size": batch_size,
                "llm_available": self.llm_client.available,
                "llm_review_profiles": llm_review_count,
                **prompt_metadata(PROMPT_VERSION),
            },
            output={
                "category_counts": dict(counts),
                "llm_error": llm_error,
                "llm_successful_batches": successful_batches if llm_attempted else 0,
                "llm_batches": llm_batch_count,
                "llm_batch_timings": llm_batch_timings,
                "llm_responses": llm_responses,
                "llm_normalization_notes": llm_normalization_notes,
                "llm_retry_count": llm_retry_count,
                "llm_failed_batches": llm_failed_batches,
                "policy_handoff": policy_handoff(policy),
                "llm_payload_preview": {
                    "previous_agent_context": previous_agent_context,
                    "policy_handoff": policy_handoff(policy),
                    "selected_profile_count": len(selected_profiles),
                    "selected_profiles": profile_handoff(selected_profiles[:16]),
                },
                "llm_selected_profiles": [profile.identifier for profile in selected_profiles],
                "llm_skipped_review_profiles": max(0, llm_review_count - llm_submitted_count),
            },
            conversation=llm_conversation(
                prompt_title="Classification prompt",
                prompt=prompt_text,
                payload_title="Profiles sent for LLM review",
                payload_summary={
                    "review_profiles": llm_review_count,
                    "submitted_profiles": llm_submitted_count,
                    "submitted_limit": int(os.getenv("PDDB_LLM_MAX_REVIEW_PROFILES", "60")),
                    "submitted_batches": llm_batch_count,
                    "batch_size": configured_llm_batch_size,
                    "sample_values_per_profile": 3,
                    "previous_agent_context": previous_agent_context,
                    "policy_handoff": policy_handoff(policy),
                },
                outcome=(
                    "LLM classifications merged into baseline."
                    if llm_attempted and not fallback_used
                    else (
                        "LLM classifications partially merged; fallback baseline retained for failed batches."
                        if llm_attempted and fallback_used
                        else "Baseline classification used for final output."
                    )
                ),
                error=llm_error,
            ),
            metrics={
                **llm_metrics(
                    self.llm_client,
                    attempted=llm_attempted,
                    elapsed=llm_elapsed_ms,
                    fallback_used=fallback_used,
                    error=llm_error,
                    submitted_items=llm_submitted_count,
                    eligible_items=llm_review_count,
                ),
                "llm_call_count": llm_batch_count + llm_retry_count,
                "llm_average_call_ms": (
                    round(
                        sum(item["elapsed_ms"] for item in llm_batch_timings if isinstance(item.get("elapsed_ms"), int))
                        / len(llm_batch_timings)
                    )
                    if llm_batch_timings
                    else None
                ),
                "llm_batch_timings": llm_batch_timings,
                "llm_retry_count": llm_retry_count,
                "llm_failed_batches": llm_failed_batches,
                "llm_fail_fast_on_batch_failure": (
                    fail_fast_on_batch_failure if llm_attempted and llm_submitted_count else None
                ),
            },
            product_assessment=assessment(
                attempted=llm_attempted,
                fallback_used=fallback_used,
                error=llm_error,
                deterministic_quality="Deterministic classification uses policy keywords, schema keys, data types, and known Northwind mappings.",
            ),
            validation_status="passed",
            fallback_used=fallback_used,
            error=llm_error,
        )
        return results, debug

    def _request_llm_classification_batch_with_retries(
        self,
        review_profiles: list[ColumnProfile],
        policy: PolicyRulePack,
        prompt_text: str | None,
        *,
        previous_agent_context: dict | None = None,
        max_retries: int,
        retry_delay_seconds: float,
    ) -> tuple[dict, int, list[dict[str, object]]]:
        retry_errors: list[dict[str, object]] = []
        attempts_allowed = max_retries + 1
        for attempt in range(1, attempts_allowed + 1):
            try:
                return (
                    self._request_llm_classification_batch(
                        review_profiles,
                        policy,
                        prompt_text,
                        previous_agent_context,
                    ),
                    attempt,
                    retry_errors,
                )
            except LLMUnavailable as exc:
                error = str(exc)
                retry_errors.append({"attempt": attempt, "error": error})
                if attempt >= attempts_allowed or not self._is_retryable_llm_error(error):
                    if attempt > 1:
                        raise LLMUnavailable(f"after {attempt} attempts: {error}") from exc
                    raise
                if retry_delay_seconds > 0:
                    time.sleep(retry_delay_seconds * attempt)
        raise LLMUnavailable("LLM classification batch failed without returning a result.")

    def _is_retryable_llm_error(self, error: str) -> bool:
        text = str(error).lower()
        retry_markers = [
            "429",
            "rate-limit",
            "rate limited",
            "rate-limited",
            "too many requests",
            "temporarily",
            "try again",
            "retry shortly",
            "invented or changed column name",
            "did not return classifications for profiles",
            "invalid classification",
            "missing classification",
        ]
        return any(marker in text for marker in retry_markers)

    def _chunks(
        self,
        profiles: list[ColumnProfile],
        size: int,
    ) -> list[list[ColumnProfile]]:
        return [profiles[offset : offset + size] for offset in range(0, len(profiles), size)]

    def classify_profile(
        self, profile: ColumnProfile, policy: PolicyRulePack
    ) -> ClassificationResult:
        normalized_table = normalize_name(profile.table)
        normalized_column = normalize_name(profile.column)
        expected = EXPECTED_CLASSIFICATIONS.get((normalized_table, normalized_column))
        if expected:
            return self._result(profile, expected, 0.97, "Known Northwind classification.")

        if normalized_table == "employees" and profile.is_primary_key:
            return self._result(
                profile,
                ClassificationCategory.EMPLOYEE_IDENTIFIER,
                0.93,
                "Employee primary key can identify an employee record.",
            )
        if profile.is_primary_key and normalized_column.endswith("id"):
            return self._result(
                profile,
                ClassificationCategory.BUSINESS_IDENTIFIER,
                0.94,
                "Primary operational identifier is treated as business data by default.",
            )

        context_result = self._contextual_business_result(profile, normalized_table, normalized_column)
        if context_result:
            return context_result

        operational_result = self._operational_metadata_result(profile, normalized_column)
        if operational_result:
            return operational_result

        signal_text = " ".join(profile.deterministic_signals).lower()
        category = self._category_from_signals(signal_text)
        if category:
            return self._result(profile, category, 0.88, "Deterministic policy signals matched.")

        if normalized_column.endswith("id") or profile.is_foreign_key:
            return self._result(
                profile,
                ClassificationCategory.BUSINESS_IDENTIFIER,
                0.86,
                "Relationship/key metadata indicates an operational identifier.",
            )
        if any(token in normalized_column for token in ["title", "company", "product", "category"]):
            return self._result(
                profile,
                ClassificationCategory.NON_PERSONAL,
                0.78,
                "Column appears to describe a business object rather than a person.",
            )
        if any(token in profile.data_type.lower() for token in ["int", "real", "numeric", "decimal", "double"]):
            return self._result(
                profile,
                ClassificationCategory.NON_PERSONAL,
                0.76,
                "Numeric measure does not indicate personal data from metadata or samples.",
            )
        return self._result(
            profile,
            ClassificationCategory.UNKNOWN,
            0.45,
            "Insufficient metadata or sample evidence for a confident classification.",
        )

    def _contextual_business_result(
        self,
        profile: ColumnProfile,
        normalized_table: str,
        normalized_column: str,
    ) -> ClassificationResult | None:
        if normalized_table in CATALOG_REFERENCE_TABLES:
            if normalized_column.endswith("id") or profile.is_foreign_key:
                return self._result(
                    profile,
                    ClassificationCategory.BUSINESS_IDENTIFIER,
                    0.93,
                    "Reference/catalog key is operational business data, not natural-person data.",
                )
            if (
                normalized_column in CATALOG_REFERENCE_COLUMNS
                or any(
                    token in normalized_column
                    for token in (
                        "product",
                        "category",
                        "description",
                        "price",
                        "quantity",
                        "discount",
                        "unit",
                        "region",
                        "territory",
                        "state",
                        "picture",
                    )
                )
            ):
                return self._result(
                    profile,
                    ClassificationCategory.NON_PERSONAL,
                    0.94,
                    "Samples and table context indicate catalog/reference business data rather than natural-person data.",
                )
        if normalized_table in BUSINESS_ENTITY_TABLES and normalized_column == "companyname":
            return self._result(
                profile,
                ClassificationCategory.BUSINESS_IDENTIFIER,
                0.92,
                "Company name identifies a business entity in this schema, not a natural person.",
            )
        if normalized_table in {"customers", "suppliers"} and normalized_column == "contacttitle":
            return self._result(
                profile,
                ClassificationCategory.NON_PERSONAL,
                0.92,
                "Contact title is a role label and the samples do not identify a natural person.",
            )
        return None

    def _operational_metadata_result(
        self,
        profile: ColumnProfile,
        normalized_column: str,
    ) -> ClassificationResult | None:
        normalized_type = profile.data_type.lower()
        boolean_markers = {
            "active",
            "activebool",
            "enabled",
            "disabled",
            "deleted",
            "isactive",
            "isdeleted",
        }
        audit_timestamp_markers = {
            "lastupdate",
            "updatedat",
            "modifiedat",
            "lastmodified",
            "createdat",
            "insertedat",
            "rowversion",
        }
        if normalized_column in boolean_markers or normalized_type == "boolean":
            return self._result(
                profile,
                ClassificationCategory.NON_PERSONAL,
                0.93,
                "Operational boolean/status flag does not identify a natural person by itself.",
            )
        if normalized_column in audit_timestamp_markers:
            return self._result(
                profile,
                ClassificationCategory.NON_PERSONAL,
                0.92,
                "Audit/update timestamp is operational metadata, not a personal date such as birth or hire date.",
            )
        return None

    def _category_from_signals(self, signal_text: str) -> ClassificationCategory | None:
        ordered = [
            ("image_or_photo_data", ClassificationCategory.IMAGE_OR_PHOTO_DATA),
            ("free_text_risk", ClassificationCategory.FREE_TEXT_RISK),
            ("contact_data", ClassificationCategory.CONTACT_DATA),
            ("address_location_data", ClassificationCategory.ADDRESS_LOCATION_DATA),
            ("date_related_personal_data", ClassificationCategory.DATE_RELATED_PERSONAL_DATA),
            ("direct_identifier", ClassificationCategory.DIRECT_IDENTIFIER),
            ("employee_identifier", ClassificationCategory.EMPLOYEE_IDENTIFIER),
            ("business_identifier", ClassificationCategory.BUSINESS_IDENTIFIER),
        ]
        for marker, category in ordered:
            if marker in signal_text:
                return category
        if "data_type:date" in signal_text:
            return ClassificationCategory.DATE_RELATED_PERSONAL_DATA
        if "data_type:binary" in signal_text:
            return ClassificationCategory.IMAGE_OR_PHOTO_DATA
        return None

    def _result(
        self,
        profile: ColumnProfile,
        category: ClassificationCategory,
        confidence: float,
        reason: str,
    ) -> ClassificationResult:
        return ClassificationResult(
            table=profile.table,
            column=profile.column,
            category=category,
            personal_data=category in PERSONAL_CATEGORIES,
            sensitivity=CATEGORY_SENSITIVITY[category],
            confidence=confidence,
            evidence={
                "deterministic_signals": profile.deterministic_signals,
                "sample_count": len(profile.sample_values),
                "sample_values": [str(value) for value in profile.sample_values[:5]],
                "data_type": profile.data_type,
                "is_primary_key": profile.is_primary_key,
                "is_foreign_key": profile.is_foreign_key,
            },
            reason=reason,
            requires_human_review=self._requires_human_review(category, confidence),
        )

    def _requires_human_review(
        self,
        category: ClassificationCategory,
        confidence: float,
    ) -> bool:
        if category == ClassificationCategory.UNKNOWN:
            return True
        if category == ClassificationCategory.NON_PERSONAL:
            return confidence < 0.75
        if category == ClassificationCategory.BUSINESS_IDENTIFIER:
            return confidence < 0.85
        return confidence < 0.90

    def _select_llm_review_profiles(
        self,
        review_pairs: list[tuple[ColumnProfile, ClassificationResult]],
        max_profiles: int,
    ) -> list[ColumnProfile]:
        prioritized = sorted(
            review_pairs,
            key=lambda pair: self._llm_review_priority(pair[0], pair[1]),
        )
        return [profile for profile, _ in prioritized[:max_profiles]]

    def _llm_review_priority(
        self,
        profile: ColumnProfile,
        result: ClassificationResult,
    ) -> tuple[int, str]:
        normalized_column = normalize_name(profile.column)
        if result.category == ClassificationCategory.UNKNOWN:
            return (0, result.identifier)
        if self._looks_like_operational_metadata(profile, normalized_column):
            return (1, result.identifier)
        if result.category in {
            ClassificationCategory.DATE_RELATED_PERSONAL_DATA,
            ClassificationCategory.FREE_TEXT_RISK,
        }:
            return (2, result.identifier)
        return (3, result.identifier)

    def _looks_like_operational_metadata(
        self,
        profile: ColumnProfile,
        normalized_column: str,
    ) -> bool:
        normalized_type = profile.data_type.lower()
        return (
            normalized_type == "boolean"
            or normalized_column
            in {
                "active",
                "activebool",
                "enabled",
                "disabled",
                "deleted",
                "isactive",
                "isdeleted",
                "lastupdate",
                "updatedat",
                "modifiedat",
                "lastmodified",
                "createdat",
                "insertedat",
                "rowversion",
            }
        )

    def _request_llm_classification_batch(
        self,
        review_profiles: list[ColumnProfile],
        policy: PolicyRulePack,
        prompt_text: str | None = None,
        previous_agent_context: dict | None = None,
    ) -> dict:
        payload = self._classification_payload(
            review_profiles,
            policy,
            previous_agent_context or {},
        )
        return self.llm_client.request_json(
            name="classification_batch",
            system=(
                (prompt_text if prompt_text is not None else (load_prompt(PROMPT_VERSION) or ""))
                + "\n"
                "You classify relational database column profiles for policy-aligned privacy review. "
                "Use the policy_handoff from the Policy Rule Engineering Agent as binding context. "
                "Classify only the profiles listed in current_agent_task.allowed_identifiers. "
                "The previous_agent_context is background only; never copy table or column names from it "
                "unless they also appear in column_profiles for this batch. "
                "Return exactly one classification for each current batch profile and no other columns. "
                "Do not invent, rename, normalize, or snake_case table or column names. "
                "Mark low-confidence cases for human review."
            ),
            payload=payload,
            json_schema={
                "type": "object",
                "properties": {
                    "classifications": {
                        "type": "array",
                        "minItems": len(review_profiles),
                        "maxItems": len(review_profiles),
                        "items": {
                            "type": "object",
                            "properties": {
                                "table": {"type": "string"},
                                "column": {"type": "string"},
                                "category": {"type": "string"},
                                "personal_data": {"type": "boolean"},
                                "sensitivity": {"type": "string"},
                                "confidence": {"type": "number"},
                                "evidence": {"type": "object", "additionalProperties": True},
                                "reason": {"type": "string"},
                                "requires_human_review": {"type": "boolean"},
                            },
                            "required": [
                                "table",
                                "column",
                                "category",
                                "personal_data",
                                "sensitivity",
                                "confidence",
                                "evidence",
                                "reason",
                                "requires_human_review",
                            ],
                            "additionalProperties": False,
                        },
                    }
                },
                "required": ["classifications"],
                "additionalProperties": False,
            },
        )

    def _classification_payload(
        self,
        review_profiles: list[ColumnProfile],
        policy: PolicyRulePack,
        previous_agent_context: dict | None = None,
    ) -> dict:
        allowed_table_columns = [
            {
                "identifier": profile.identifier,
                "table": profile.table,
                "column": profile.column,
            }
            for profile in review_profiles
        ]
        return {
            "previous_agent_context": previous_agent_context or {},
            "current_agent_task": {
                "task": "classify_current_batch_only",
                "allowed_identifiers": [profile.identifier for profile in review_profiles],
                "allowed_table_columns": allowed_table_columns,
                "required_output_count": len(review_profiles),
                "strict_rules": [
                    "Return exactly one classification per allowed identifier.",
                    "Use table and column strings exactly as provided in allowed_table_columns.",
                    "Do not classify columns that appear only in previous_agent_context.",
                    "Do not convert column names between snake_case and compact names.",
                ],
            },
            "policy_handoff": policy_handoff(policy),
            "allowed_categories": [category.value for category in ClassificationCategory],
            "allowed_sensitivities": [sensitivity.value for sensitivity in Sensitivity],
            "column_profiles": profile_handoff(review_profiles),
        }

    def _merge_llm_classification_response(
        self,
        baseline: list[ClassificationResult],
        review_profiles: list[ColumnProfile],
        response: dict,
        normalization_notes: list[str] | None = None,
    ) -> list[ClassificationResult]:
        profile_map = {profile.identifier: profile for profile in review_profiles}
        baseline_map = {result.identifier: result for result in baseline}
        replacements: dict[str, ClassificationResult] = {}
        classifications = response.get("classifications")
        if not isinstance(classifications, list):
            raise LLMUnavailable("LLM response did not include a classifications array.")
        for item in classifications:
            item = self._normalize_llm_classification_item(
                item,
                profile_map,
                baseline_map,
                normalization_notes,
            )
            try:
                result = ClassificationResult.model_validate(item)
            except ValidationError as exc:
                first_error = exc.errors()[0] if exc.errors() else {}
                field = ".".join(str(part) for part in first_error.get("loc", [])) or "classification"
                message = first_error.get("msg", "invalid classification row")
                raise LLMUnavailable(f"LLM returned invalid classification row at {field}: {message}") from exc
            if result.identifier not in profile_map:
                raise LLMUnavailable(f"LLM invented or changed column name: {result.identifier}")
            baseline_result = baseline_map.get(result.identifier)
            if baseline_result and self._should_preserve_contextual_business_result(baseline_result, result):
                if normalization_notes is not None:
                    normalization_notes.append(
                        f"Preserved contextual business classification for {result.identifier}; LLM proposed {result.category.value}."
                    )
                result = baseline_result.model_copy(
                    update={
                        "reason": f"{baseline_result.reason} LLM personal-data override was rejected because catalog/business context was stronger.",
                    }
                )
            replacements[result.identifier] = result
        return [replacements.get(result.identifier, result) for result in baseline]

    def _normalize_llm_classification_item(
        self,
        item: object,
        profile_map: dict[str, ColumnProfile],
        baseline_map: dict[str, ClassificationResult],
        normalization_notes: list[str] | None,
    ) -> dict:
        if not isinstance(item, dict):
            raise LLMUnavailable("LLM returned a non-object classification row.")
        normalized = dict(item)
        table = str(normalized.get("table", "")).strip()
        column = str(normalized.get("column", "")).strip()
        identifier = f"{table}.{column}" if table and column else ""
        if identifier not in profile_map:
            raise LLMUnavailable(f"LLM invented or changed column name: {identifier or 'missing table/column'}")
        baseline = baseline_map.get(identifier)
        if not normalized.get("evidence") or not isinstance(normalized.get("evidence"), dict):
            normalized["evidence"] = baseline.evidence if baseline else {"normalization": "LLM omitted evidence."}
            if normalization_notes is not None:
                normalization_notes.append(f"Filled missing evidence for {identifier}.")
        if not normalized.get("category") and baseline:
            normalized["category"] = baseline.category.value
            if normalization_notes is not None:
                normalization_notes.append(f"Filled missing category for {identifier} from baseline.")
        try:
            category = ClassificationCategory(normalized["category"])
        except ValueError as exc:
            raise LLMUnavailable(
                f"LLM returned invalid category for {identifier}: {normalized.get('category')}"
            ) from exc
        if "personal_data" not in normalized:
            normalized["personal_data"] = category in PERSONAL_CATEGORIES
            if normalization_notes is not None:
                normalization_notes.append(f"Filled missing personal_data for {identifier}.")
        if not normalized.get("sensitivity"):
            normalized["sensitivity"] = CATEGORY_SENSITIVITY[category].value
            if normalization_notes is not None:
                normalization_notes.append(f"Filled missing sensitivity for {identifier}.")
        if normalized.get("confidence") is None:
            normalized["confidence"] = baseline.confidence if baseline else 0.5
            if normalization_notes is not None:
                normalization_notes.append(f"Filled missing confidence for {identifier}.")
        if not normalized.get("reason"):
            baseline_reason = baseline.reason if baseline else "No baseline reason was available."
            normalized["reason"] = f"LLM omitted reason; retained baseline reason: {baseline_reason}"
            normalized["requires_human_review"] = True
            if normalization_notes is not None:
                normalization_notes.append(f"Filled missing reason for {identifier} and forced human review.")
        if "requires_human_review" not in normalized:
            normalized["requires_human_review"] = (
                float(normalized.get("confidence", 0.0)) < 0.90
                or category == ClassificationCategory.UNKNOWN
            )
            if normalization_notes is not None:
                normalization_notes.append(f"Filled missing requires_human_review for {identifier}.")
        return normalized

    def _should_preserve_contextual_business_result(
        self,
        baseline: ClassificationResult,
        proposed: ClassificationResult,
    ) -> bool:
        if baseline.category not in {
            ClassificationCategory.NON_PERSONAL,
            ClassificationCategory.BUSINESS_IDENTIFIER,
        }:
            return False
        if baseline.confidence < 0.90 or not proposed.personal_data:
            return False
        baseline_reason = baseline.reason.lower()
        return (
            "catalog/reference business data" in baseline_reason
            or "company name identifies a business entity" in baseline_reason
            or "reference/catalog key" in baseline_reason
        )
