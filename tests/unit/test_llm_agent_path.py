import unittest
from unittest.mock import patch

from app.agents.classification_agent import PersonalDataClassificationAgent
from app.schemas.classification import ClassificationCategory
from app.schemas.column_profile import ColumnProfile
from app.services.llm_client import LLMUnavailable
from app.services.policy_loader import load_policy_pack


class FakeLLMClient:
    class Config:
        model = "fake-llm"

    config = Config()
    available = True

    def request_json(self, **kwargs):
        return {
            "classifications": [
                {
                    "table": "Orders",
                    "column": "ShipName",
                    "category": "direct_identifier",
                    "personal_data": True,
                    "sensitivity": "high",
                    "confidence": 0.91,
                    "evidence": {"source": "fake_llm"},
                    "reason": "Shipping recipient name may identify a person or organization.",
                    "requires_human_review": False,
                }
            ]
        }


class TimeoutLLMClient(FakeLLMClient):
    def request_json(self, **kwargs):
        raise LLMUnavailable("LLM request exceeded 25s hard deadline")


class RateLimitThenSuccessLLMClient(FakeLLMClient):
    def __init__(self):
        self.calls = 0

    def request_json(self, **kwargs):
        self.calls += 1
        if self.calls == 1:
            raise LLMUnavailable("OpenRouter request failed: 429 temporarily rate-limited upstream")
        return super().request_json(**kwargs)


class MissingReasonLLMClient(FakeLLMClient):
    def request_json(self, **kwargs):
        return {
            "classifications": [
                {
                    "table": "Orders",
                    "column": "ShipName",
                    "category": "direct_identifier",
                    "personal_data": True,
                    "sensitivity": "high",
                    "confidence": 0.91,
                    "evidence": {"source": "fake_llm"},
                    "requires_human_review": False,
                }
            ]
        }


class DynamicNonPersonalLLMClient(FakeLLMClient):
    def __init__(self):
        self.submitted_identifiers = []

    def request_json(self, **kwargs):
        rows = []
        for profile in kwargs["payload"]["column_profiles"]:
            self.submitted_identifiers.append(f"{profile['table']}.{profile['column']}")
            rows.append(
                {
                    "table": profile["table"],
                    "column": profile["column"],
                    "category": "non_personal",
                    "personal_data": False,
                    "sensitivity": "low",
                    "confidence": 0.93,
                    "evidence": {"source": "fake_llm"},
                    "reason": "Agent resolved this as non-personal from table context and samples.",
                    "requires_human_review": False,
                }
            )
        return {"classifications": rows}


class LLMAgentPathTests(unittest.TestCase):
    def test_classification_agent_merges_llm_review_result(self):
        policy = load_policy_pack()
        profiles = [
            ColumnProfile(
                table="Orders",
                column="ShipName",
                data_type="varchar",
                is_nullable=True,
                row_count=830,
                sample_values=["Maria Anders"],
            )
        ]

        results, debug = PersonalDataClassificationAgent(FakeLLMClient()).run(
            "scan-1", profiles, policy
        )

        self.assertEqual(results[0].category, ClassificationCategory.DIRECT_IDENTIFIER)
        self.assertEqual(results[0].confidence, 0.91)
        self.assertEqual(debug.model, "fake-llm")
        self.assertFalse(debug.fallback_used)
        self.assertTrue(debug.metrics["llm_attempted"])
        self.assertEqual(debug.metrics["llm_submitted_items"], 1)
        self.assertGreaterEqual(len(debug.conversation), 3)
        self.assertIn("quality", debug.product_assessment)

    def test_classification_agent_records_llm_timeout_fallback_trace(self):
        policy = load_policy_pack()
        profiles = [
            ColumnProfile(
                table="Orders",
                column="ShipName",
                data_type="varchar",
                is_nullable=True,
                row_count=830,
                sample_values=["Maria Anders"],
            )
        ]

        results, debug = PersonalDataClassificationAgent(TimeoutLLMClient()).run(
            "scan-1", profiles, policy
        )

        self.assertEqual(results[0].category, ClassificationCategory.UNKNOWN)
        self.assertTrue(debug.fallback_used)
        self.assertEqual(debug.metrics["llm_attempted"], True)
        self.assertIn("25s hard deadline", debug.error)
        self.assertIn("Fallback reason", [turn["title"] for turn in debug.conversation])
        self.assertIn("fallback", debug.product_assessment["efficiency"].lower())

    def test_classification_agent_retries_transient_rate_limit(self):
        policy = load_policy_pack()
        profiles = [
            ColumnProfile(
                table="Orders",
                column="ShipName",
                data_type="varchar",
                is_nullable=True,
                row_count=830,
                sample_values=["Maria Anders"],
            )
        ]
        llm_client = RateLimitThenSuccessLLMClient()

        with patch.dict(
            "os.environ",
            {"PDDB_LLM_BATCH_RETRIES": "1", "PDDB_LLM_BATCH_RETRY_DELAY_SECONDS": "0"},
        ):
            results, debug = PersonalDataClassificationAgent(llm_client).run(
                "scan-1", profiles, policy
            )

        self.assertEqual(results[0].category, ClassificationCategory.DIRECT_IDENTIFIER)
        self.assertFalse(debug.fallback_used)
        self.assertEqual(llm_client.calls, 2)
        self.assertEqual(debug.metrics["llm_retry_count"], 1)
        self.assertEqual(debug.metrics["llm_call_count"], 2)
        self.assertEqual(debug.output["llm_batch_timings"][0]["attempts"], 2)

    def test_classification_agent_repairs_missing_llm_reason(self):
        policy = load_policy_pack()
        profiles = [
            ColumnProfile(
                table="Orders",
                column="ShipName",
                data_type="varchar",
                is_nullable=True,
                row_count=830,
                sample_values=["Maria Anders"],
            )
        ]

        results, debug = PersonalDataClassificationAgent(MissingReasonLLMClient()).run(
            "scan-1", profiles, policy
        )

        self.assertEqual(results[0].category, ClassificationCategory.DIRECT_IDENTIFIER)
        self.assertTrue(results[0].requires_human_review)
        self.assertIn("LLM omitted reason", results[0].reason)
        self.assertFalse(debug.fallback_used)
        self.assertIn("Filled missing reason", " ".join(debug.output["llm_normalization_notes"]))

    def test_classification_agent_submits_more_than_first_twelve_review_profiles(self):
        policy = load_policy_pack()
        profiles = [
            ColumnProfile(
                table="Audit",
                column=f"Mystery{i}",
                data_type="varchar",
                is_nullable=True,
                row_count=10,
                sample_values=[f"value-{i}"],
            )
            for i in range(13)
        ]
        llm_client = DynamicNonPersonalLLMClient()

        results, debug = PersonalDataClassificationAgent(llm_client).run(
            "scan-1", profiles, policy
        )

        self.assertEqual(debug.metrics["llm_submitted_items"], 13)
        self.assertEqual(len(llm_client.submitted_identifiers), 13)
        self.assertTrue(all(result.category == ClassificationCategory.NON_PERSONAL for result in results))
        self.assertEqual(debug.output["llm_skipped_review_profiles"], 0)


if __name__ == "__main__":
    unittest.main()
