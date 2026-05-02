from __future__ import annotations

from app.schemas.scan import ReplayRequest, ScanState
from app.workflows.graph import ComplianceWorkflow


REPLAY_STEPS = {
    "classification",
    "compliance",
    "remediation",
    "reporting",
}


class ReplayService:
    def __init__(self, workflow: ComplianceWorkflow | None = None) -> None:
        self.workflow = workflow or ComplianceWorkflow()

    def replay(self, state: ScanState, request: ReplayRequest) -> ScanState:
        if request.from_step not in REPLAY_STEPS:
            raise ValueError(f"Unsupported replay step: {request.from_step}")
        if not state.column_profiles or state.policy_rule_pack is None:
            raise ValueError("Replay requires saved column profiles and policy rule pack")

        state.errors = []
        if request.from_step == "classification":
            state.classification_results = []
            state.compliance_results = []
            state.masking_plan = []
            state.masking_preview = []
            state.report = None
            self.workflow._run_classification_node(state)
            self.workflow._run_scoring_node(state)
            self.workflow._run_reporting_node(state)
        elif request.from_step == "compliance":
            state.compliance_results = []
            state.masking_plan = []
            state.masking_preview = []
            state.report = None
            self.workflow._run_scoring_node(state)
            self.workflow._run_reporting_node(state)
        else:
            state.masking_plan = []
            state.masking_preview = []
            state.report = None
            self.workflow._run_reporting_node(state)
        return state

