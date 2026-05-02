from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable
from uuid import uuid4

from app.agents.classification_agent import PersonalDataClassificationAgent
from app.agents.compliance_scoring_agent import ComplianceRiskScoringAgent
from app.agents.policy_rule_agent import PolicyRuleEngineeringAgent
from app.agents.remediation_reporting_agent import RemediationMaskingReportingAgent
from app.schemas.common import ValidationStatus, WorkflowStatus
from app.schemas.debug import DebugRecord, TimelineEvent
from app.schemas.scan import SUPPORTED_PURPOSES, ScanRequest, ScanState
from app.services.demo_profiler import DemoNorthwindProfiler
from app.services.schema_profiler import DatabaseProfiler
from app.workflows.validators import (
    validate_classifications,
    validate_findings,
    validate_masking_plan,
)


WORKFLOW_STEPS = [
    ("Policy Rule Engineering Agent", "agent"),
    ("Database Profiling Service", "service"),
    ("Personal Data Classification Agent", "agent"),
    ("Compliance & Risk Scoring Agent", "agent"),
    ("Remediation, Masking & Reporting Agent", "agent"),
]

WORKFLOW_TASKS = {
    "Policy Rule Engineering Agent": "Deriving policy rules from source policy",
    "Database Profiling Service": "Profiling PostgreSQL schema and samples",
    "Personal Data Classification Agent": "Classifying column profiles",
    "Compliance & Risk Scoring Agent": "Scoring compliance risk",
    "Remediation, Masking & Reporting Agent": "Generating masking plan, preview, and report",
}


class ComplianceWorkflow:
    def __init__(
        self,
        profiler: DatabaseProfiler | None = None,
        policy_agent: PolicyRuleEngineeringAgent | None = None,
        classification_agent: PersonalDataClassificationAgent | None = None,
        scoring_agent: ComplianceRiskScoringAgent | None = None,
        reporting_agent: RemediationMaskingReportingAgent | None = None,
    ) -> None:
        self.profiler = profiler or DatabaseProfiler()
        self.policy_agent = policy_agent or PolicyRuleEngineeringAgent()
        self.classification_agent = classification_agent or PersonalDataClassificationAgent()
        self.scoring_agent = scoring_agent or ComplianceRiskScoringAgent()
        self.reporting_agent = reporting_agent or RemediationMaskingReportingAgent()

    def start(self, request: ScanRequest) -> ScanState:
        state = self.initialize(request)
        return self.run(state)

    def initialize(self, request: ScanRequest) -> ScanState:
        if request.purpose not in SUPPORTED_PURPOSES:
            raise ValueError(f"Unsupported purpose: {request.purpose}")
        return ScanState(
            scan_id=str(uuid4()),
            policy_source={"policy_id": request.policy},
            purpose=request.purpose,
            scan_config=request.model_dump(mode="json"),
            agent_timeline=[
                TimelineEvent(
                    name=name,
                    kind=kind,
                    status=WorkflowStatus.PENDING,
                    current_task="Waiting",
                )
                for name, kind in WORKFLOW_STEPS
            ],
        )

    def run(
        self,
        state: ScanState,
        on_update: Callable[[ScanState], None] | None = None,
    ) -> ScanState:
        if self._langgraph_available():
            return self._run_langgraph(state, on_update=on_update)
        return self._run_direct(state, on_update=on_update)

    def _langgraph_available(self) -> bool:
        try:
            import langgraph  # noqa: F401
        except ModuleNotFoundError:
            return False
        return True

    def _run_langgraph(
        self,
        state: ScanState,
        on_update: Callable[[ScanState], None] | None = None,
    ) -> ScanState:
        from langgraph.graph import END, StateGraph

        latest_state = state

        def make_node(handler, step_name: str):
            def node(raw_state: dict) -> dict:
                nonlocal latest_state
                typed_state = ScanState.model_validate(raw_state)
                latest_state = typed_state
                try:
                    self._mark_step_started(typed_state, step_name)
                    if on_update:
                        on_update(latest_state)
                    handler(typed_state)
                finally:
                    latest_state = typed_state
                    if on_update:
                        on_update(latest_state)
                return latest_state.model_dump(mode="python")

            return node

        graph = StateGraph(dict)
        graph.add_node("policy", make_node(self._run_policy_node, "Policy Rule Engineering Agent"))
        graph.add_node("profile", make_node(self._run_database_profile_node, "Database Profiling Service"))
        graph.add_node("classification", make_node(self._run_classification_node, "Personal Data Classification Agent"))
        graph.add_node("scoring", make_node(self._run_scoring_node, "Compliance & Risk Scoring Agent"))
        graph.add_node("reporting", make_node(self._run_reporting_node, "Remediation, Masking & Reporting Agent"))
        graph.set_entry_point("policy")
        graph.add_edge("policy", "profile")
        graph.add_edge("profile", "classification")
        graph.add_edge("classification", "scoring")
        graph.add_edge("scoring", "reporting")
        graph.add_edge("reporting", END)
        app = graph.compile()
        try:
            final_state = app.invoke(state.model_dump(mode="python"))
            return ScanState.model_validate(final_state)
        except Exception as exc:
            latest_state.errors.append(str(exc))
            self._mark_current_failed(latest_state, str(exc))
            if on_update:
                on_update(latest_state)
            return latest_state

    def _run_direct(
        self,
        state: ScanState,
        on_update: Callable[[ScanState], None] | None = None,
    ) -> ScanState:
        try:
            self._run_policy_node(state)
            if on_update:
                on_update(state)
            self._mark_step_started(state, "Database Profiling Service")
            if on_update:
                on_update(state)
            self._run_database_profile_node(state)
            if on_update:
                on_update(state)
            self._mark_step_started(state, "Personal Data Classification Agent")
            if on_update:
                on_update(state)
            self._run_classification_node(state)
            if on_update:
                on_update(state)
            self._mark_step_started(state, "Compliance & Risk Scoring Agent")
            if on_update:
                on_update(state)
            self._run_scoring_node(state)
            if on_update:
                on_update(state)
            self._mark_step_started(state, "Remediation, Masking & Reporting Agent")
            if on_update:
                on_update(state)
            self._run_reporting_node(state)
            if on_update:
                on_update(state)
        except Exception as exc:
            state.errors.append(str(exc))
            self._mark_current_failed(state, str(exc))
            if on_update:
                on_update(state)
        return state

    def _run_policy_node(self, state: ScanState) -> None:
        event = self._begin(state, "Policy Rule Engineering Agent", "Deriving policy rules from source policy")
        policy, debug = self.policy_agent.run(state.scan_id, state.policy_source["policy_id"])
        state.policy_rule_pack = policy
        state.debug_records.append(debug)
        self._attach_agent_warning(event, debug)
        self._complete(event, f"Prepared {policy.policy_name} {policy.policy_version}")

    def _run_database_profile_node(self, state: ScanState) -> None:
        event = self._begin(state, "Database Profiling Service", "Profiling PostgreSQL schema and samples")
        assert state.policy_rule_pack is not None
        profiler = (
            DemoNorthwindProfiler()
            if state.scan_config.get("demo_mode") or state.scan_config.get("database") == "demo_northwind"
            else self.profiler
        )
        event.current_task = (
            "Profiling demo Northwind schema and samples"
            if profiler.__class__.__name__ == "DemoNorthwindProfiler"
            else event.current_task
        )
        try:
            profiles = profiler.profile(
                state.policy_rule_pack,
                sample_size=int(state.scan_config.get("sample_size", 5)),
            )
        except Exception as exc:
            state.debug_records.append(
                DebugRecord(
                    scan_id=state.scan_id,
                    agent_name="Database Profiling Service",
                    prompt_version="deterministic_service_v1.0",
                    model=profiler.__class__.__name__,
                    input_summary={
                        "database": state.scan_config.get("database"),
                        "sample_size": state.scan_config.get("sample_size"),
                        "demo_mode": state.scan_config.get("demo_mode", False),
                        "policy_rules": len(state.policy_rule_pack.detection_rules),
                    },
                    output={},
                    validation_status=ValidationStatus.FAILED,
                    error=str(exc),
                )
            )
            raise
        state.column_profiles = profiles
        tables = sorted({profile.table for profile in profiles})
        signal_count = sum(len(profile.deterministic_signals) for profile in profiles)
        state.debug_records.append(
            DebugRecord(
                scan_id=state.scan_id,
                agent_name="Database Profiling Service",
                prompt_version="deterministic_service_v1.0",
                model=profiler.__class__.__name__,
                input_summary={
                    "database": state.scan_config.get("database"),
                    "sample_size": state.scan_config.get("sample_size"),
                    "demo_mode": state.scan_config.get("demo_mode", False),
                    "policy_rules": len(state.policy_rule_pack.detection_rules),
                },
                output={
                    "tables": tables,
                    "column_profiles": len(profiles),
                    "deterministic_signals": signal_count,
                    "sample_columns": [
                        {
                            "table": profile.table,
                            "column": profile.column,
                            "signals": profile.deterministic_signals,
                        }
                        for profile in profiles[:8]
                    ],
                },
                validation_status=ValidationStatus.PASSED,
            )
        )
        self._complete(event, f"Profiled {len(profiles)} columns")

    def _run_classification_node(self, state: ScanState) -> None:
        event = self._begin(state, "Personal Data Classification Agent", "Classifying column profiles")
        assert state.policy_rule_pack is not None
        results, debug = self.classification_agent.run(
            state.scan_id,
            state.column_profiles,
            state.policy_rule_pack,
        )
        validate_classifications(state.column_profiles, results)
        state.classification_results = results
        state.debug_records.append(debug)
        self._attach_agent_warning(event, debug)
        self._complete(event, f"Classified {len(results)} columns")

    def _run_scoring_node(self, state: ScanState) -> None:
        event = self._begin(state, "Compliance & Risk Scoring Agent", "Scoring compliance risk")
        assert state.policy_rule_pack is not None
        findings, scores, debug = self.scoring_agent.run(
            state.scan_id,
            state.classification_results,
            state.policy_rule_pack,
            state.purpose,
        )
        validate_findings(state.column_profiles, findings, scores)
        state.compliance_results = findings
        state.risk_scores = scores
        state.debug_records.append(debug)
        self._attach_agent_warning(event, debug)
        self._complete(event, f"Generated {len(findings)} findings; score {scores.overall_score}/100")

    def _run_reporting_node(self, state: ScanState) -> None:
        event = self._begin(
            state,
            "Remediation, Masking & Reporting Agent",
            "Generating masking plan, preview, and report",
        )
        assert state.policy_rule_pack is not None
        assert state.risk_scores is not None
        plan, preview, report, debug = self.reporting_agent.run(
            scan_id=state.scan_id,
            profiles=state.column_profiles,
            classifications=state.classification_results,
            findings=state.compliance_results,
            scores=state.risk_scores,
            policy=state.policy_rule_pack,
            purpose=state.purpose,
            timeline=state.agent_timeline,
            enable_masking_preview=bool(state.scan_config.get("enable_masking_preview", True)),
        )
        validate_masking_plan(state.column_profiles, plan)
        state.masking_plan = plan
        state.masking_preview = preview
        state.report = report
        state.debug_records.append(debug)
        self._attach_agent_warning(event, debug)
        self._complete(event, f"Generated {len(plan)} masking actions and report")
        state.report = state.report.model_copy(
            update={
                "agent_timeline": [
                    timeline_event.model_dump(mode="json")
                    for timeline_event in state.agent_timeline
                ]
            }
        )

    def _begin(self, state: ScanState, name: str, task: str) -> TimelineEvent:
        event = next(item for item in state.agent_timeline if item.name == name)
        event.status = WorkflowStatus.RUNNING
        event.current_task = task
        event.start_time = event.start_time or datetime.now(timezone.utc)
        return event

    def _mark_step_started(self, state: ScanState, name: str) -> None:
        event = next(item for item in state.agent_timeline if item.name == name)
        if event.status == WorkflowStatus.PENDING:
            event.status = WorkflowStatus.RUNNING
            event.current_task = WORKFLOW_TASKS.get(name, "Starting")
            event.start_time = datetime.now(timezone.utc)

    def _complete(self, event: TimelineEvent, summary: str) -> None:
        event.status = WorkflowStatus.COMPLETED
        event.current_task = "Completed"
        event.end_time = datetime.now(timezone.utc)
        event.validation_result = ValidationStatus.PASSED
        event.output_summary = summary

    def _attach_agent_warning(self, event: TimelineEvent, debug: DebugRecord) -> None:
        if debug.validation_status == ValidationStatus.FAILED and debug.error:
            event.warnings.append(self._short_warning(debug.error))
            return
        if debug.fallback_used:
            if debug.error:
                event.warnings.append("LLM output was rejected; validated fallback output was used.")
            else:
                event.warnings.append("Agent used validated fallback output.")

    def _short_warning(self, warning: str, limit: int = 220) -> str:
        compact = " ".join(str(warning).split())
        if len(compact) <= limit:
            return compact
        return f"{compact[: limit - 1].rstrip()}..."

    def _mark_current_failed(self, state: ScanState, error: str) -> None:
        for event in state.agent_timeline:
            if event.status == WorkflowStatus.RUNNING:
                event.status = WorkflowStatus.FAILED
                event.end_time = datetime.now(timezone.utc)
                event.validation_result = ValidationStatus.FAILED
                event.error = error
                return
