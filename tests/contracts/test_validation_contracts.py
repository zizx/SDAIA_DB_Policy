import unittest

from app.agents.classification_agent import PersonalDataClassificationAgent
from app.schemas.column_profile import ColumnProfile
from app.services.deterministic_signals import apply_deterministic_signals
from app.services.policy_loader import load_policy_pack
from app.workflows.validators import validate_classifications


class ValidationContractTests(unittest.TestCase):
    def test_classification_contract_rejects_unknown_columns(self):
        policy = load_policy_pack()
        profiles = apply_deterministic_signals(
            [
                ColumnProfile(
                    table="Employees",
                    column="FirstName",
                    data_type="varchar",
                    is_nullable=False,
                    row_count=9,
                    sample_values=["Nancy"],
                )
            ],
            policy,
        )
        results, _ = PersonalDataClassificationAgent().run("scan-1", profiles, policy)
        bad_result = results[0].model_copy(update={"column": "InventedColumn"})

        with self.assertRaises(Exception):
            validate_classifications(profiles, [bad_result])


if __name__ == "__main__":
    unittest.main()

