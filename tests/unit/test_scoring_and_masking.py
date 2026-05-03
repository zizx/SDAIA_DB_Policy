import unittest
from types import SimpleNamespace

from app.agents.classification_agent import PersonalDataClassificationAgent
from app.agents.compliance_scoring_agent import ComplianceRiskScoringAgent
from app.schemas.column_profile import ColumnProfile
from app.schemas.debug import ReviewItem, ReviewStatus
from app.schemas.policy import MaskingAction
from app.services.deterministic_signals import apply_deterministic_signals
from app.services.masking_service import MaskingService
from app.services.policy_loader import load_policy_pack
from app.services.report_renderer import ReportRenderer


class WrongCountLLMClient:
    available = True
    config = SimpleNamespace(model="test-model")

    def request_json(self, **kwargs):
        return {
            "explanations": {
                "classification_summary": "999 personal-data records were found.",
                "data_minimization": "LLM wording may improve this principle.",
            }
        }


class ScoringAndMaskingTests(unittest.TestCase):
    def test_risk_scoring_and_masking_plan(self):
        policy = load_policy_pack()
        profiles = apply_deterministic_signals(
            [
                ColumnProfile(
                    table="Employees",
                    column="HomePhone",
                    data_type="varchar",
                    is_nullable=True,
                    row_count=9,
                    sample_values=["(206) 555-9857"],
                ),
                ColumnProfile(
                    table="Orders",
                    column="OrderID",
                    data_type="integer",
                    is_nullable=False,
                    is_primary_key=True,
                    row_count=830,
                    sample_values=[10248],
                ),
            ],
            policy,
        )
        classifications, _ = PersonalDataClassificationAgent().run("scan-1", profiles, policy)
        findings, scores, _ = ComplianceRiskScoringAgent().run(
            "scan-1", classifications, policy, "development_testing"
        )
        masking_plan = MaskingService().generate_plan(profiles, classifications, policy)

        self.assertLess(scores.column_scores["Employees.HomePhone"], 100)
        self.assertEqual(scores.column_scores["Orders.OrderID"], 95)
        self.assertTrue(any(finding.status == "needs_remediation" for finding in findings))
        plan_by_column = {item.column: item for item in masking_plan}
        self.assertEqual(plan_by_column["HomePhone"].action, MaskingAction.MASK)
        self.assertEqual(plan_by_column["OrderID"].action, MaskingAction.PRESERVE)
        self.assertFalse(any(item.modifies_original_database for item in masking_plan))

    def test_report_uses_actual_review_queue_count_when_available(self):
        policy = load_policy_pack()
        profiles = apply_deterministic_signals(
            [
                ColumnProfile(
                    table="Orders",
                    column="OrderID",
                    data_type="integer",
                    is_nullable=False,
                    is_primary_key=True,
                    row_count=830,
                    sample_values=[10248],
                )
            ],
            policy,
        )
        classifications, _ = PersonalDataClassificationAgent().run("scan-1", profiles, policy)
        findings, scores, _ = ComplianceRiskScoringAgent().run(
            "scan-1", classifications, policy, "development_testing"
        )
        masking_plan = MaskingService().generate_plan(profiles, classifications, policy)
        review_items = [
            ReviewItem(
                review_id="scan-1:orders.order_id",
                scan_id="scan-1",
                review_type="classification",
                table="Orders",
                column="OrderID",
                reason="Critic requested review even though the baseline classification is not flagged.",
                proposed_output={
                    "category": classifications[0].category.value,
                    "confidence": classifications[0].confidence,
                },
                status=ReviewStatus.PENDING,
            )
        ]

        report = ReportRenderer().render(
            policy=policy,
            purpose="development_testing",
            timeline=[],
            classifications=classifications,
            findings=findings,
            scores=scores,
            masking_plan=masking_plan,
            review_items=review_items,
        )

        self.assertEqual(report.human_review_summary["pending_count"], 1)
        self.assertEqual(report.database_overview["human_review_required"], 1)
        self.assertEqual(report.database_overview["profiled_columns"], 1)
        self.assertIn("1 classification decision is pending human review", report.executive_summary)

    def test_llm_cannot_override_structured_classification_counts(self):
        policy = load_policy_pack()
        profiles = apply_deterministic_signals(
            [
                ColumnProfile(
                    table="Employees",
                    column="HomePhone",
                    data_type="varchar",
                    is_nullable=True,
                    row_count=9,
                    sample_values=["(206) 555-9857"],
                ),
                ColumnProfile(
                    table="Products",
                    column="ProductName",
                    data_type="varchar",
                    is_nullable=False,
                    row_count=1,
                    sample_values=["Chai"],
                ),
            ],
            policy,
        )
        classifications, _ = PersonalDataClassificationAgent().run("scan-1", profiles, policy)

        _, scores, _ = ComplianceRiskScoringAgent(WrongCountLLMClient()).run(
            "scan-1", classifications, policy, "development_testing"
        )

        self.assertIn("1 personal-data columns", scores.explanations["classification_summary"])
        self.assertNotIn("999", scores.explanations["classification_summary"])
        self.assertEqual(scores.explanations["data_minimization"], "LLM wording may improve this principle.")


if __name__ == "__main__":
    unittest.main()
