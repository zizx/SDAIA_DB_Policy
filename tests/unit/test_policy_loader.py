import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from app.agents.policy_rule_agent import PolicyRuleEngineeringAgent
from app.services.policy_rule_cache import PolicyRuleCache
from app.services.policy_loader import load_policy_pack


class PolicyLoaderTests(unittest.TestCase):
    def test_default_policy_pack_validates(self):
        policy = load_policy_pack("saudi_pdpl_default")

        self.assertEqual(policy.policy_id, "saudi_pdpl_default")
        self.assertGreaterEqual(len(policy.data_categories), 8)
        self.assertIn("data_minimization", {principle.name for principle in policy.principles})

    def test_policy_rule_agent_uses_valid_generated_rule_pack(self):
        generated_pack = load_policy_pack("saudi_pdpl_default").model_dump(mode="json")
        generated_pack["policy_version"] = "agent-generated-test"
        generated_pack["data_categories"][0]["regex_rules"] = ["saudi_national_id"]
        generated_pack["detection_rules"].append(
            {
                "name": "saudi_national_id",
                "type": "regex",
                "pattern": "^[12][0-9]{9}$",
                "data_category": "direct_identifier",
                "confidence": 0.82,
            }
        )

        class FakeLLMClient:
            class Config:
                provider = "openrouter"
                model = "fake-policy-model"
                timeout_seconds = 120

            config = Config()
            available = True

            def request_json(self, **kwargs):
                return {
                    "policy_rule_pack": generated_pack,
                    "policy_interpretation": "Generated technical detectors from the policy source.",
                    "risk_focus": ["direct identifiers", "contact data"],
                    "feasibility_notes": ["Generated regexes passed validation."],
                }

        policy, debug = PolicyRuleEngineeringAgent(FakeLLMClient()).run(
            "scan-1",
            "saudi_pdpl_default",
        )

        self.assertEqual(policy.policy_id, "saudi_pdpl_default")
        self.assertEqual(policy.policy_version, "agent-generated-test")
        self.assertIn("saudi_national_id", {rule.name for rule in policy.detection_rules})
        self.assertEqual(debug.model, "fake-policy-model")
        self.assertTrue(debug.metrics["llm_attempted"])
        self.assertFalse(debug.fallback_used)
        self.assertEqual(debug.output["generation_mode"], "llm_generated_validated")
        self.assertIn("policy_interpretation", debug.output)
        self.assertGreater(debug.output["rule_inventory"]["total_detection_rules"], 0)
        self.assertIn("regex_rules", debug.output["rule_inventory"])
        self.assertGreaterEqual(len(debug.conversation), 3)

    def test_policy_rule_agent_reuses_validated_cache_for_same_source_prompt_and_model(self):
        generated_pack = load_policy_pack("saudi_pdpl_default").model_dump(mode="json")
        generated_pack["policy_version"] = "agent-generated-cache-test"

        class CacheableLLMClient:
            class Config:
                provider = "openrouter"
                model = "fake-cache-model"
                timeout_seconds = 120

            config = Config()
            available = True
            calls = 0

            def request_json(self, **kwargs):
                self.calls += 1
                return {
                    "policy_rule_pack": generated_pack,
                    "policy_interpretation": "Generated cacheable policy pack.",
                    "risk_focus": ["contact data"],
                    "feasibility_notes": ["Cacheable."],
                }

        class ExplodingLLMClient(CacheableLLMClient):
            def request_json(self, **kwargs):
                raise AssertionError("Cache hit should avoid a second LLM call")

        with TemporaryDirectory() as tmp:
            cache = PolicyRuleCache(Path(tmp) / "policy_cache.json")
            first_client = CacheableLLMClient()
            first_policy, first_debug = PolicyRuleEngineeringAgent(
                first_client,
                cache=cache,
                cache_enabled=True,
            ).run("scan-1", "saudi_pdpl_default")
            second_policy, second_debug = PolicyRuleEngineeringAgent(
                ExplodingLLMClient(),
                cache=cache,
                cache_enabled=True,
            ).run("scan-2", "saudi_pdpl_default")

        self.assertEqual(first_policy.policy_version, "agent-generated-cache-test")
        self.assertEqual(first_client.calls, 1)
        self.assertEqual(second_policy.policy_version, "agent-generated-cache-test")
        self.assertEqual(second_debug.output["generation_mode"], "llm_generated_cached")
        self.assertTrue(second_debug.output["cache_hit"])
        self.assertFalse(second_debug.metrics["llm_attempted"])

    def test_policy_rule_agent_rejects_invalid_generated_regex(self):
        generated_pack = load_policy_pack("saudi_pdpl_default").model_dump(mode="json")
        generated_pack["policy_version"] = "invalid-agent-pack"
        generated_pack["detection_rules"].append(
            {
                "name": "bad_regex",
                "type": "regex",
                "pattern": "(",
                "data_category": "contact_data",
                "confidence": 0.5,
            }
        )

        class BadRegexLLMClient:
            class Config:
                provider = "openrouter"
                model = "fake-policy-model"
                timeout_seconds = 120

            config = Config()
            available = True

            def request_json(self, **kwargs):
                return {
                    "policy_rule_pack": generated_pack,
                    "policy_interpretation": "Generated an invalid regex.",
                    "risk_focus": ["contact data"],
                    "feasibility_notes": ["This should be rejected."],
                }

        policy, debug = PolicyRuleEngineeringAgent(BadRegexLLMClient()).run(
            "scan-1",
            "saudi_pdpl_default",
        )

        self.assertEqual(policy.policy_version, "source-derived-mvp-1.0")
        self.assertTrue(debug.fallback_used)
        self.assertEqual(debug.output["generation_mode"], "source_derived_validated_fallback")
        self.assertIn("Invalid regex", debug.error)
        self.assertGreater(len(debug.output["validation_errors"]), 0)

    def test_policy_rule_agent_canonicalizes_non_regex_patterns(self):
        generated_pack = load_policy_pack("saudi_pdpl_default").model_dump(mode="json")
        generated_pack["policy_version"] = "canonicalized-agent-pack"
        generated_pack["detection_rules"].append(
            {
                "name": "data_type_image",
                "type": "data_type",
                "pattern": "bytea|blob|image",
                "keywords": ["bytea", "blob", "image"],
                "data_category": "image_or_photo_data",
                "confidence": 0.8,
            }
        )

        class NonRegexPatternLLMClient:
            class Config:
                provider = "openrouter"
                model = "fake-policy-model"
                timeout_seconds = 120

            config = Config()
            available = True

            def request_json(self, **kwargs):
                return {
                    "policy_rule_pack": generated_pack,
                    "policy_interpretation": "Generated a pack with a harmless non-regex pattern issue.",
                    "risk_focus": ["image data"],
                    "feasibility_notes": ["Canonicalization should remove the non-regex pattern."],
                }

        policy, debug = PolicyRuleEngineeringAgent(NonRegexPatternLLMClient()).run(
            "scan-1",
            "saudi_pdpl_default",
        )

        self.assertEqual(policy.policy_version, "canonicalized-agent-pack")
        self.assertFalse(debug.fallback_used)
        self.assertEqual(debug.output["generation_mode"], "llm_generated_validated")
        self.assertGreater(len(debug.output["normalization_notes"]), 0)
        data_type_rule = next(rule for rule in policy.detection_rules if rule.name == "data_type_image")
        self.assertIsNone(data_type_rule.pattern)

    def test_policy_rule_agent_repairs_common_full_pack_shape_drift(self):
        generated_pack = load_policy_pack("saudi_pdpl_default").model_dump(mode="json")
        generated_pack["policy_version"] = "shape-drift-agent-pack"
        generated_pack["data_categories"][1]["regex_rules"] = [
            *generated_pack["data_categories"][1]["regex_rules"],
            "phone_drift",
        ]
        generated_pack["detection_rules"].append(
            {
                "name": "phone_drift",
                "detector_type": "regex_rule",
                "regex_pattern": "\\+?[0-9][0-9 .()/-]{6,}",
                "keyword": "phone",
                "category": "contact_data",
                "confidence_score": 88,
                "case_sensitive": False,
                "rationale": "Phone values are contact data.",
            }
        )

        class ShapeDriftLLMClient:
            class Config:
                provider = "openrouter"
                model = "fake-policy-model"
                timeout_seconds = 120

            config = Config()
            available = True

            def request_json(self, **kwargs):
                return {
                    "policy_rule_pack": generated_pack,
                    "policy_interpretation": "Generated a pack with common LLM field aliases.",
                    "risk_focus": ["contact data"],
                    "feasibility_notes": ["Shape drift should be repaired before validation."],
                }

        policy, debug = PolicyRuleEngineeringAgent(ShapeDriftLLMClient()).run(
            "scan-1",
            "saudi_pdpl_default",
        )

        rule = next(rule for rule in policy.detection_rules if rule.name == "phone_drift")
        self.assertEqual(rule.type, "regex")
        self.assertEqual(rule.pattern, "\\+?[0-9][0-9 .()/-]{6,}")
        self.assertEqual(rule.keywords, ["phone"])
        self.assertEqual(rule.data_category, "contact_data")
        self.assertEqual(rule.confidence, 0.88)
        self.assertFalse(debug.fallback_used)
        self.assertEqual(debug.output["generation_mode"], "llm_generated_validated")
        self.assertTrue(any("detector_type" in note for note in debug.output["normalization_notes"]))
        self.assertTrue(any("unsupported field case_sensitive" in note for note in debug.output["normalization_notes"]))

    def test_policy_rule_agent_builds_pack_from_rule_extraction(self):
        class ExtractionLLMClient:
            class Config:
                provider = "openrouter"
                model = "fake-policy-model"
                timeout_seconds = 120

            config = Config()
            available = True
            last_request = None

            def request_json(self, **kwargs):
                self.last_request = kwargs
                return {
                    "generated_detection_rules": [
                        {
                            "name": "saudi_mobile_compact",
                            "type": "regex",
                            "pattern": "^(?:\\+966|0)?5[0-9]{8}$",
                            "keywords": [],
                            "data_category": "contact_data",
                            "confidence": 0.9,
                        }
                    ],
                    "category_updates": [
                        {
                            "name": "contact_data",
                            "keywords": ["mobile_number"],
                            "regex_rules": ["saudi_mobile_compact"],
                        }
                    ],
                    "policy_interpretation": "Extracted contact-data detectors from the policy source.",
                    "risk_focus": ["contact data"],
                    "feasibility_notes": ["Regex compiled."],
                }

        client = ExtractionLLMClient()
        policy, debug = PolicyRuleEngineeringAgent(client).run(
            "scan-1",
            "saudi_pdpl_default",
        )

        self.assertNotIn("needed_regexes", client.last_request["payload"])
        self.assertIn("allowed_categories", client.last_request["payload"])
        self.assertIn("allowed_detector_types", client.last_request["payload"])
        self.assertEqual(policy.policy_version, "agent-generated-mvp-1.0")
        self.assertIn("saudi_mobile_compact", {rule.name for rule in policy.detection_rules})
        contact = next(category for category in policy.data_categories if category.name == "contact_data")
        self.assertIn("saudi_mobile_compact", contact.regex_rules)
        self.assertFalse(debug.fallback_used)
        self.assertEqual(debug.output["generation_mode"], "llm_generated_validated")

    def test_policy_rule_agent_normalizes_confidence_labels(self):
        class LabelConfidenceLLMClient:
            class Config:
                provider = "openrouter"
                model = "fake-policy-model"
                timeout_seconds = 120

            config = Config()
            available = True

            def request_json(self, **kwargs):
                return {
                    "generated_detection_rules": [
                        {
                            "name": "email_candidate",
                            "type": "regex",
                            "pattern": "^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$",
                            "keywords": None,
                            "data_category": "contact_data",
                            "confidence": "high",
                        }
                    ],
                    "category_updates": [
                        {"name": "contact_data", "regex_rules": ["email_candidate"]}
                    ],
                    "policy_interpretation": "Extracted email detector.",
                    "risk_focus": ["contact data"],
                    "feasibility_notes": ["Confidence label should normalize."],
                }

        policy, debug = PolicyRuleEngineeringAgent(LabelConfidenceLLMClient()).run(
            "scan-1",
            "saudi_pdpl_default",
        )

        rule = next(rule for rule in policy.detection_rules if rule.name == "email_candidate")
        self.assertEqual(rule.confidence, 0.88)
        self.assertEqual(rule.keywords, [])
        self.assertFalse(debug.fallback_used)
        self.assertEqual(debug.output["generation_mode"], "llm_generated_validated")
        self.assertGreaterEqual(len(debug.output["normalization_notes"]), 2)

    def test_policy_rule_agent_accepts_common_llm_aliases(self):
        class AliasLLMClient:
            class Config:
                provider = "openrouter"
                model = "fake-policy-model"
                timeout_seconds = 120

            config = Config()
            available = True

            def request_json(self, **kwargs):
                return {
                    "generated_detection_rules": [
                        {
                            "rule_name": "phone_candidate",
                            "type": "regex",
                            "pattern": "\\+?[0-9][0-9 .()/-]{6,}",
                            "keywords": ["phone"],
                            "category": "contact_data",
                            "confidence": "medium",
                        }
                    ],
                    "category_updates": [
                        {"category": "contact_data", "regex_rules": ["phone_candidate"]}
                    ],
                    "policy_interpretation": "Extracted phone detector.",
                    "risk_focus": ["contact data"],
                    "feasibility_notes": ["Aliases should normalize."],
                }

        policy, debug = PolicyRuleEngineeringAgent(AliasLLMClient()).run(
            "scan-1",
            "saudi_pdpl_default",
        )

        rule = next(rule for rule in policy.detection_rules if rule.name == "phone_candidate")
        self.assertEqual(rule.data_category, "contact_data")
        self.assertEqual(rule.confidence, 0.72)
        contact = next(category for category in policy.data_categories if category.name == "contact_data")
        self.assertIn("phone_candidate", contact.regex_rules)
        self.assertFalse(debug.fallback_used)


if __name__ == "__main__":
    unittest.main()
