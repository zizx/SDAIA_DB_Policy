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
        state.status = "running"
        if request.from_step == "classification":
            state.prompt_versions["classification_agent"] = request.prompt_version
            state.classification_results = []
            state.compliance_results = []
            state.masking_plan = []
            state.masking_preview = []
            state.report = None
            self.workflow._run_classification_node(state)
            self.workflow._validate_classification_node(state)
            self.workflow._run_classification_critic_node(state)
            self.workflow._run_human_review_node(state)
            self.workflow._run_scoring_node(state)
            self.workflow._validate_scoring_node(state)
            self.workflow._run_remediation_node(state)
            self.workflow._validate_masking_node(state)
            self.workflow._run_report_node(state)
        elif request.from_step == "compliance":
            state.prompt_versions["compliance_scoring_agent"] = request.prompt_version
            state.compliance_results = []
            state.masking_plan = []
            state.masking_preview = []
            state.report = None
            self.workflow._run_scoring_node(state)
            self.workflow._validate_scoring_node(state)
            self.workflow._run_remediation_node(state)
            self.workflow._validate_masking_node(state)
            self.workflow._run_report_node(state)
        else:
            state.prompt_versions["remediation_reporting_agent"] = request.prompt_version
            state.masking_plan = []
            state.masking_preview = []
            state.report = None
            self.workflow._run_remediation_node(state)
            self.workflow._validate_masking_node(state)
            self.workflow._run_report_node(state)
        return state
