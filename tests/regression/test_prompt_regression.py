import json
from pathlib import Path

from app.agents.classification_agent import PersonalDataClassificationAgent
from app.schemas.column_profile import ColumnProfile
from app.services.deterministic_signals import apply_deterministic_signals
from app.services.policy_loader import load_policy_pack


def test_northwind_classification_regression_fixture():
    fixture = json.loads(
        (Path(__file__).parent / "northwind_classification_fixture.json").read_text()
    )
    policy = load_policy_pack()
    profiles = [
        ColumnProfile(
            table=case["table"],
            column=case["column"],
            data_type=case["data_type"],
            is_nullable=True,
            is_primary_key=case["is_primary_key"],
            row_count=10,
            sample_values=case["samples"],
        )
        for case in fixture["cases"]
    ]

    profiles = apply_deterministic_signals(profiles, policy)
    results, _ = PersonalDataClassificationAgent().run("scan-1", profiles, policy)
    actual = {result.identifier: result.category.value for result in results}

    for case in fixture["cases"]:
        assert actual[f"{case['table']}.{case['column']}"] == case["expected_category"]
