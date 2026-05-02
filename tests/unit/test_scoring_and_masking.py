import unittest

from app.agents.classification_agent import PersonalDataClassificationAgent
from app.agents.compliance_scoring_agent import ComplianceRiskScoringAgent
from app.schemas.column_profile import ColumnProfile
from app.schemas.policy import MaskingAction
from app.services.deterministic_signals import apply_deterministic_signals
from app.services.masking_service import MaskingService
from app.services.policy_loader import load_policy_pack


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


if __name__ == "__main__":
    unittest.main()

