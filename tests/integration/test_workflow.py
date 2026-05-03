import unittest

from app.schemas.column_profile import ColumnProfile
from app.schemas.common import ValidationStatus, WorkflowStatus
from app.schemas.debug import DebugRecord, TimelineEvent
from app.schemas.scan import ScanRequest
from app.api.scans import _debug_record, _display_warning
from app.services.deterministic_signals import apply_deterministic_signals
from app.workflows.graph import ComplianceWorkflow


class FakeProfiler:
    def profile(self, policy, sample_size=5):
        profiles = [
            ColumnProfile(
                table="Employees",
                column="FirstName",
                data_type="varchar",
                is_nullable=False,
                row_count=9,
                sample_values=["Nancy"],
            ),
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
        ]
        return apply_deterministic_signals(profiles, policy)


class WorkflowIntegrationTests(unittest.TestCase):
    def test_full_workflow_with_fake_profiler(self):
        workflow = ComplianceWorkflow(profiler=FakeProfiler())
        state = workflow.start(
            ScanRequest(
                database="northwind",
                policy="saudi_pdpl_default",
                purpose="development_testing",
                sample_size=5,
                enable_masking_preview=True,
                privacy_mode="local_only",
                llm_model=None,
                require_ai_agents=False,
            )
        )

        self.assertEqual(state.errors, [])
        self.assertEqual(len(state.column_profiles), 3)
        self.assertEqual(len(state.classification_results), 3)
        self.assertIsNotNone(state.risk_scores)
        self.assertEqual(len(state.masking_plan), 3)
        self.assertIsNotNone(state.report)
        self.assertTrue(all(event.status == "completed" for event in state.agent_timeline))

    def test_demo_mode_completes_without_postgres(self):
        workflow = ComplianceWorkflow()
        state = workflow.start(
            ScanRequest(
                database="demo_northwind",
                policy="saudi_pdpl_default",
                purpose="development_testing",
                sample_size=5,
                enable_masking_preview=True,
                demo_mode=True,
                privacy_mode="local_only",
                llm_model=None,
                require_ai_agents=False,
            )
        )

        self.assertEqual(state.errors, [])
        self.assertGreaterEqual(len(state.column_profiles), 10)
        self.assertIsNotNone(state.report)

    def test_passed_fallback_agent_warning_is_product_readable(self):
        workflow = ComplianceWorkflow()
        event = TimelineEvent(
            name="Policy Rule Engineering Agent",
            kind="agent",
            status=WorkflowStatus.RUNNING,
            current_task="Deriving policy rules from source policy",
        )
        debug = DebugRecord(
            scan_id="scan-1",
            agent_name="Policy Rule Engineering Agent",
            prompt_version="policy_rule_agent_v1.0",
            model="fake-llm",
            validation_status=ValidationStatus.PASSED,
            fallback_used=True,
            error="48 validation errors for PolicyRulePack detection_rules.0.pattern Field required",
        )

        workflow._attach_agent_warning(event, debug)

        self.assertEqual(
            event.warnings,
            [
                "LLM call failed: 48 validation errors for PolicyRulePack "
                "detection_rules.0.pattern Field required Validated fallback output was used."
            ],
        )
        self.assertIn("LLM call failed", event.warnings[0])

    def test_required_ai_agent_failure_marks_event_failed(self):
        workflow = ComplianceWorkflow()
        state = workflow.initialize(
            ScanRequest(
                database="demo_northwind",
                demo_mode=True,
                privacy_mode="external_llm_limited",
                llm_model="inclusionai/ling-2.6-1t:free",
                require_ai_agents=True,
            )
        )
        event = state.agent_timeline[0]
        debug = DebugRecord(
            scan_id=state.scan_id,
            agent_name=event.name,
            prompt_version="policy_rule_agent_v1.0",
            model="fake-llm",
            metrics={"llm_available": True, "llm_attempted": True, "llm_eligible_items": 1},
            validation_status=ValidationStatus.PASSED,
            fallback_used=True,
            error="provider timeout",
        )

        with self.assertRaises(RuntimeError):
            workflow._enforce_required_ai_agent_success(state, event, debug)

        self.assertEqual(event.status, WorkflowStatus.FAILED)
        self.assertIn("required LLM call failed", event.error)

    def test_persisted_passed_policy_validation_warning_is_sanitized_for_api(self):
        warning = "48 validation errors for PolicyRulePack detection_rules.0.pattern Field required"

        display_warning = _display_warning(warning, ValidationStatus.PASSED)

        self.assertEqual(display_warning, "LLM output was rejected; validated fallback output was used.")

    def test_policy_debug_deadline_reflects_agent_override(self):
        debug = DebugRecord(
            scan_id="scan-1",
            agent_name="Policy Rule Engineering Agent",
            prompt_version="policy_rule_agent_v1.0",
            model="fake-llm",
            metrics={"llm_deadline_seconds": 120, "error": "LLM request exceeded 180s hard deadline"},
            validation_status=ValidationStatus.PASSED,
            fallback_used=True,
            error="LLM request exceeded 180s hard deadline",
        )

        payload = _debug_record(debug)

        self.assertEqual(payload["metrics"]["llm_deadline_seconds"], 180)


if __name__ == "__main__":
    unittest.main()
