import unittest

from app.schemas.column_profile import ColumnProfile
from app.services.deterministic_signals import apply_deterministic_signals
from app.services.policy_loader import load_policy_pack


class DeterministicSignalsTests(unittest.TestCase):
    def test_keyword_and_regex_signals_are_added(self):
        policy = load_policy_pack()
        profiles = [
            ColumnProfile(
                table="Employees",
                column="HomePhone",
                data_type="varchar",
                is_nullable=True,
                row_count=9,
                sample_values=["(206) 555-9857"],
            )
        ]

        result = apply_deterministic_signals(profiles, policy)[0]

        self.assertTrue(any(signal.startswith("keyword:") for signal in result.deterministic_signals))
        self.assertIn("regex:general_phone", result.deterministic_signals)

    def test_date_values_do_not_match_phone_regex(self):
        policy = load_policy_pack()
        profiles = [
            ColumnProfile(
                table="Orders",
                column="OrderDate",
                data_type="date",
                is_nullable=True,
                row_count=9,
                sample_values=["1996-09-09", "1997-10-28"],
            )
        ]

        result = apply_deterministic_signals(profiles, policy)[0]

        self.assertIn("regex:date_like", result.deterministic_signals)
        self.assertNotIn("regex:general_phone", result.deterministic_signals)
        self.assertNotIn("regex:general_phone_regex", result.deterministic_signals)


if __name__ == "__main__":
    unittest.main()
