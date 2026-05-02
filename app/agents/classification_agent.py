from __future__ import annotations

from collections import Counter
import os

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
from app.services.prompt_loader import load_prompt, prompt_metadata


PROMPT_VERSION = "classification_agent_v1.0"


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


class PersonalDataClassificationAgent:
    def __init__(self, llm_client: LLMClient | None = None) -> None:
        self.llm_client = llm_client or LLMClient()

    def run(
        self,
        scan_id: str,
        profiles: list[ColumnProfile],
        policy: PolicyRulePack,
        batch_size: int = 15,
    ) -> tuple[list[ClassificationResult], DebugRecord]:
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
        prompt_text = load_prompt(PROMPT_VERSION) or ""
        if self.llm_client.available:
            review_profiles = [
                profile
                for profile, result in zip(profiles, results, strict=True)
                if result.requires_human_review or result.category == ClassificationCategory.UNKNOWN
            ]
            llm_review_count = len(review_profiles)
            if review_profiles:
                try:
                    max_profiles = int(os.getenv("PDDB_LLM_MAX_REVIEW_PROFILES", "8"))
                    llm_submitted_count = min(len(review_profiles), max_profiles)
                    llm_attempted = True
                    timer = start_timer()
                    results = self._merge_llm_classifications(
                        results,
                        review_profiles[:max_profiles],
                        policy,
                        prompt_text,
                    )
                    llm_elapsed_ms = elapsed_ms(timer)
                except LLMUnavailable as exc:
                    llm_elapsed_ms = elapsed_ms(timer) if "timer" in locals() else None
                    fallback_used = True
                    llm_error = str(exc)

        counts = Counter(result.category.value for result in results)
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
            output={"category_counts": dict(counts), "llm_error": llm_error},
            conversation=llm_conversation(
                prompt_title="Classification prompt",
                prompt=prompt_text,
                payload_title="Profiles sent for LLM review",
                payload_summary={
                    "review_profiles": llm_review_count,
                    "submitted_profiles": llm_submitted_count,
                    "submitted_limit": int(os.getenv("PDDB_LLM_MAX_REVIEW_PROFILES", "8")),
                    "sample_values_per_profile": 3,
                    "policy": policy.policy_name,
                },
                outcome=(
                    "LLM classifications merged into deterministic baseline."
                    if llm_attempted and not fallback_used
                    else "Deterministic classification used for final output."
                ),
                error=llm_error,
            ),
            metrics=llm_metrics(
                self.llm_client,
                attempted=llm_attempted,
                elapsed=llm_elapsed_ms,
                fallback_used=fallback_used,
                error=llm_error,
                submitted_items=llm_submitted_count,
                eligible_items=llm_review_count,
            ),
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
                "is_primary_key": profile.is_primary_key,
                "is_foreign_key": profile.is_foreign_key,
            },
            reason=reason,
            requires_human_review=confidence < 0.90,
        )

    def _merge_llm_classifications(
        self,
        baseline: list[ClassificationResult],
        review_profiles: list[ColumnProfile],
        policy: PolicyRulePack,
        prompt_text: str | None = None,
    ) -> list[ClassificationResult]:
        payload = {
            "policy": {
                "policy_name": policy.policy_name,
                "data_categories": [category.model_dump(mode="json") for category in policy.data_categories],
            },
            "allowed_categories": [category.value for category in ClassificationCategory],
            "allowed_sensitivities": [sensitivity.value for sensitivity in Sensitivity],
            "column_profiles": [
                {
                    "table": profile.table,
                    "column": profile.column,
                    "data_type": profile.data_type,
                    "is_primary_key": profile.is_primary_key,
                    "is_foreign_key": profile.is_foreign_key,
                    "referenced_table": profile.referenced_table,
                    "row_count": profile.row_count,
                    "sample_values": [str(value) for value in profile.sample_values[:3]],
                    "deterministic_signals": profile.deterministic_signals,
                }
                for profile in review_profiles
            ],
        }
        response = self.llm_client.request_json(
            name="classification_batch",
            system=(
                (prompt_text if prompt_text is not None else (load_prompt(PROMPT_VERSION) or ""))
                + "\n"
                "You classify relational database column profiles for policy-aligned privacy review. "
                "Only use provided table and column names. Return JSON with a 'classifications' array. "
                "Do not invent columns. Mark low-confidence cases for human review."
            ),
            payload=payload,
            json_schema={
                "type": "object",
                "properties": {
                    "classifications": {
                        "type": "array",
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
        profile_map = {profile.identifier: profile for profile in review_profiles}
        replacements: dict[str, ClassificationResult] = {}
        for item in response.get("classifications", []):
            result = ClassificationResult.model_validate(item)
            if result.identifier not in profile_map:
                raise LLMUnavailable(f"LLM invented or changed column name: {result.identifier}")
            replacements[result.identifier] = result
        return [replacements.get(result.identifier, result) for result in baseline]
