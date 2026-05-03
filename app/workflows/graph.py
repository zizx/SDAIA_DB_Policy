from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import os
from typing import Any, Callable
from uuid import uuid4

from app.agents.classification_agent import PersonalDataClassificationAgent
from app.agents.compliance_scoring_agent import ComplianceRiskScoringAgent
from app.agents.policy_rule_agent import PolicyRuleEngineeringAgent
from app.agents.remediation_reporting_agent import RemediationMaskingReportingAgent
from app.schemas.classification import ClassificationCategory, ClassificationResult
from app.schemas.common import ValidationStatus, WorkflowStatus
from app.schemas.debug import (
    BranchDecision,
    BranchDecisionValue,
    DebugRecord,
    ReviewItem,
    TimelineEvent,
    ToolCallRecord,
    ValidationEvent,
)
from app.schemas.scan import SUPPORTED_PURPOSES, ScanRequest, ScanState
from app.services.artifact_writer import artifact_writer
from app.services.db_adapters import DatabaseAdapterRegistry
from app.services.model_factory import create_langchain_agent
from app.services.agent_trace import assessment, elapsed_ms, llm_conversation, llm_metrics, start_timer
from app.services.agent_context import (
    classification_handoff,
    classification_summary,
    masking_handoff,
    policy_handoff,
    profile_summary,
    review_handoff,
    score_handoff,
)
from app.services.llm_client import LLMClient, LLMUnavailable
from app.services.prompt_loader import active_prompt_version, load_prompt
from app.services.schema_profiler import DatabaseProfiler
from app.workflows.validators import (
    ValidationError,
    validate_classifications,
    validate_findings,
    validate_masking_plan,
)


WORKFLOW_STEPS = [
    ("Policy Rule Engineering Agent", "agent"),
    ("Policy Validation Gate", "validator"),
    ("Database Discovery Agent", "agent"),
    ("Personal Data Classification Agent", "agent"),
    ("Classification Validation Gate", "validator"),
    ("Classification Critic Agent", "critic"),
    ("Classification Repair Agent", "repair"),
    ("Human Review Gate", "human_review"),
    ("Compliance & Risk Scoring Agent", "agent"),
    ("Scoring Validation Gate", "validator"),
    ("Remediation & Masking Agent", "agent"),
    ("Masking Validation Gate", "validator"),
    ("Report Agent", "agent"),
]

WORKFLOW_TASKS = {
    "Policy Rule Engineering Agent": "Deriving policy rules from source policy",
    "Policy Validation Gate": "Validating policy output and route",
    "Database Discovery Agent": "Using safe tools to profile schema and samples",
    "Personal Data Classification Agent": "Classifying column profiles",
    "Classification Validation Gate": "Checking classification schema and known columns",
    "Classification Critic Agent": "Critiquing classification confidence and evidence",
    "Classification Repair Agent": "Repairing invalid classification output",
    "Human Review Gate": "Creating review items for unresolved classifications",
    "Compliance & Risk Scoring Agent": "Scoring compliance risk",
    "Scoring Validation Gate": "Validating findings and scores",
    "Remediation & Masking Agent": "Generating remediation and masking preview",
    "Masking Validation Gate": "Validating masking safety",
    "Report Agent": "Finalizing report and run artifacts",
}


class ComplianceWorkflow:
    def __init__(
        self,
        profiler: DatabaseProfiler | None = None,
        policy_agent: PolicyRuleEngineeringAgent | None = None,
        classification_agent: PersonalDataClassificationAgent | None = None,
        scoring_agent: ComplianceRiskScoringAgent | None = None,
        reporting_agent: RemediationMaskingReportingAgent | None = None,
        llm_client: LLMClient | None = None,
    ) -> None:
        self.llm_client = llm_client or LLMClient()
        self.profiler = profiler or DatabaseProfiler()
        self.db_adapters = DatabaseAdapterRegistry(self.profiler)
        self.policy_agent = policy_agent or PolicyRuleEngineeringAgent(llm_client=self.llm_client)
        self.classification_agent = classification_agent or PersonalDataClassificationAgent(llm_client=self.llm_client)
        self.scoring_agent = scoring_agent or ComplianceRiskScoringAgent(llm_client=self.llm_client)
        self.reporting_agent = reporting_agent or RemediationMaskingReportingAgent(llm_client=self.llm_client)

    def start(self, request: ScanRequest) -> ScanState:
        state = self.initialize(request)
        return self.run(state)

    def initialize(self, request: ScanRequest) -> ScanState:
        if request.purpose not in SUPPORTED_PURPOSES:
            raise ValueError(f"Unsupported purpose: {request.purpose}")
        prompt_versions = {
            "policy_rule_agent": active_prompt_version("policy_rule_agent", "policy_rule_agent_v2.0"),
            "database_discovery_agent": active_prompt_version("database_discovery_agent", "database_discovery_agent_v2.0"),
            "classification_agent": active_prompt_version("classification_agent", "classification_agent_v2.0"),
            "classification_critic_agent": active_prompt_version("classification_critic_agent", "classification_critic_agent_v2.0"),
            "classification_repair_agent": active_prompt_version("classification_repair_agent", "classification_repair_agent_v2.0"),
            "compliance_scoring_agent": active_prompt_version("compliance_scoring_agent", "compliance_scoring_agent_v2.0"),
            "remediation_reporting_agent": active_prompt_version("remediation_reporting_agent", "remediation_reporting_agent_v2.0"),
        }
        return ScanState(
            scan_id=str(uuid4()),
            status="initialized",
            policy_source={"policy_id": request.policy},
            purpose=request.purpose,
            privacy_mode=request.privacy_mode,
            scan_config=request.model_dump(mode="json"),
            prompt_versions=prompt_versions,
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
        state.status = "running"
        if self._ai_required(state) and not self._langgraph_available():
            error = "Required AI-agent mode cannot run because LangGraph is not installed."
            state.errors.append(error)
            state.status = "failed"
            self._mark_current_failed(state, error)
            if on_update:
                on_update(state)
            return state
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
        graph.add_node("policy_agent", make_node(self._run_policy_node, "Policy Rule Engineering Agent"))
        graph.add_node("policy_validator", make_node(self._validate_policy_node, "Policy Validation Gate"))
        graph.add_node("database_discovery", make_node(self._run_database_discovery_node, "Database Discovery Agent"))
        graph.add_node("classification_agent", make_node(self._run_classification_node, "Personal Data Classification Agent"))
        graph.add_node("classification_validator", make_node(self._validate_classification_node, "Classification Validation Gate"))
        graph.add_node("classification_repair", make_node(self._run_classification_repair_node, "Classification Repair Agent"))
        graph.add_node("classification_critic", make_node(self._run_classification_critic_node, "Classification Critic Agent"))
        graph.add_node("human_review", make_node(self._run_human_review_node, "Human Review Gate"))
        graph.add_node("scoring_agent", make_node(self._run_scoring_node, "Compliance & Risk Scoring Agent"))
        graph.add_node("scoring_validator", make_node(self._validate_scoring_node, "Scoring Validation Gate"))
        graph.add_node("remediation_agent", make_node(self._run_remediation_node, "Remediation & Masking Agent"))
        graph.add_node("masking_validator", make_node(self._validate_masking_node, "Masking Validation Gate"))
        graph.add_node("report_agent", make_node(self._run_report_node, "Report Agent"))
        graph.set_entry_point("policy_agent")
        graph.add_edge("policy_agent", "policy_validator")
        graph.add_edge("policy_validator", "database_discovery")
        graph.add_edge("database_discovery", "classification_agent")
        graph.add_edge("classification_agent", "classification_validator")
        graph.add_conditional_edges(
            "classification_validator",
            self._route_classification_validation,
            {
                "valid": "classification_critic",
                "repair": "classification_repair",
                "fail": END,
            },
        )
        graph.add_edge("classification_repair", "classification_validator")
        graph.add_conditional_edges(
            "classification_critic",
            self._route_classification_critic,
            {
                "human_review": "human_review",
                "scoring": "scoring_agent",
            },
        )
        graph.add_edge("human_review", "scoring_agent")
        graph.add_edge("scoring_agent", "scoring_validator")
        graph.add_conditional_edges(
            "scoring_validator",
            self._route_scoring_validation,
            {
                "valid": "remediation_agent",
                "fail": END,
            },
        )
        graph.add_edge("remediation_agent", "masking_validator")
        graph.add_conditional_edges(
            "masking_validator",
            self._route_masking_validation,
            {
                "valid": "report_agent",
                "fail": END,
            },
        )
        graph.add_edge("report_agent", END)
        app = graph.compile()
        try:
            final_state = app.invoke(state.model_dump(mode="python"))
            return ScanState.model_validate(final_state)
        except Exception as exc:
            latest_state.errors.append(str(exc))
            latest_state.status = "failed"
            self._mark_current_failed(latest_state, str(exc))
            if on_update:
                on_update(latest_state)
            return latest_state

    def _run_direct(
        self,
        state: ScanState,
        on_update: Callable[[ScanState], None] | None = None,
    ) -> ScanState:
        steps = [
            ("Policy Rule Engineering Agent", self._run_policy_node),
            ("Policy Validation Gate", self._validate_policy_node),
            ("Database Discovery Agent", self._run_database_discovery_node),
            ("Personal Data Classification Agent", self._run_classification_node),
            ("Classification Validation Gate", self._validate_classification_node),
            ("Classification Critic Agent", self._run_classification_critic_node),
            ("Human Review Gate", self._run_human_review_node),
            ("Compliance & Risk Scoring Agent", self._run_scoring_node),
            ("Scoring Validation Gate", self._validate_scoring_node),
            ("Remediation & Masking Agent", self._run_remediation_node),
            ("Masking Validation Gate", self._validate_masking_node),
            ("Report Agent", self._run_report_node),
        ]
        try:
            for step_name, handler in steps:
                self._mark_step_started(state, step_name)
                handler(state)
                if on_update:
                    on_update(state)
                if state.status == "failed":
                    break
        except Exception as exc:
            state.errors.append(str(exc))
            state.status = "failed"
            self._mark_current_failed(state, str(exc))
            if on_update:
                on_update(state)
        return state

    def _agent_context(self, state: ScanState, *keys: str) -> dict[str, Any]:
        return {
            key: state.agent_handoffs[key]
            for key in keys
            if key in state.agent_handoffs
        }

    def _set_handoff(
        self,
        state: ScanState,
        key: str,
        agent_name: str,
        prompt_version: str,
        payload: dict[str, Any],
    ) -> None:
        state.agent_handoffs[key] = {
            "agent_name": agent_name,
            "prompt_version": prompt_version,
            "payload": payload,
        }

    def _run_policy_node(self, state: ScanState) -> None:
        event = self._begin(state, "Policy Rule Engineering Agent", "Deriving policy rules from source policy")
        self._prepare_create_agent(state, "Policy Rule Engineering Agent", "policy_rule_agent")
        policy, debug = self.policy_agent.run(state.scan_id, state.policy_source["policy_id"])
        state.policy_rule_pack = policy
        state.debug_records.append(debug)
        self._record_tool(
            state,
            "Policy Rule Engineering Agent",
            "load_default_policy_pack_tool",
            {"policy_id": state.policy_source["policy_id"]},
            {"policy_name": policy.policy_name, "policy_version": policy.policy_version},
        )
        self._attach_agent_warning(event, debug)
        self._enforce_required_ai_agent_success(state, event, debug)
        self._set_handoff(
            state,
            "policy_rule_agent",
            event.name,
            debug.prompt_version,
            {
                "policy_summary": {
                    "policy_id": policy.policy_id,
                    "policy_name": policy.policy_name,
                    "policy_version": policy.policy_version,
                    "principles": [principle.name for principle in policy.principles],
                    "data_categories": [category.name for category in policy.data_categories],
                    "detection_rule_count": len(policy.detection_rules),
                    "risk_rule_count": len(policy.risk_rules),
                },
                "policy_interpretation": debug.output.get("policy_interpretation"),
                "risk_focus": debug.output.get("risk_focus", []),
                "feasibility_notes": debug.output.get("feasibility_notes", []),
                "rule_inventory": debug.output.get("rule_inventory", {}),
            },
        )
        self._complete(event, f"Prepared {policy.policy_name} {policy.policy_version}")
        self._branch(state, event.name, BranchDecisionValue.VALID, "Policy Validation Gate", "Policy pack generated or loaded.")

    def _validate_policy_node(self, state: ScanState) -> None:
        event = self._begin(state, "Policy Validation Gate", "Validating policy output and route")
        errors = []
        if state.policy_rule_pack is None:
            errors.append("Missing policy rule pack.")
        self._validation_event(
            state,
            event.name,
            "validate_policy_pack_tool",
            ValidationStatus.FAILED if errors else ValidationStatus.PASSED,
            errors,
            next_route="safe_stop" if errors else "database_discovery",
        )
        if errors:
            state.errors.extend(errors)
            state.status = "failed"
            self._complete_failed(event, "; ".join(errors))
            self._branch(state, event.name, BranchDecisionValue.SAFE_STOP, "END", "; ".join(errors))
            return
        self._record_tool(
            state,
            event.name,
            "validate_policy_pack_tool",
            {"policy_id": state.policy_source.get("policy_id")},
            {"valid": True},
        )
        self._complete(event, "Policy validation passed")
        self._branch(state, event.name, BranchDecisionValue.VALID, "Database Discovery Agent", "Policy validation passed.")

    def _run_database_discovery_node(self, state: ScanState) -> None:
        event = self._begin(state, "Database Discovery Agent", "Using safe tools to profile schema and samples")
        assert state.policy_rule_pack is not None
        self._prepare_create_agent(state, event.name, "database_discovery_agent")
        adapter = self.db_adapters.get(
            state.scan_config.get("database", "northwind"),
            bool(state.scan_config.get("demo_mode")),
        )
        try:
            profiles = adapter.profile(
                state.policy_rule_pack,
                sample_size=int(state.scan_config.get("sample_size", 5)),
            )
        except Exception as exc:
            self._record_tool(
                state,
                event.name,
                "profile_database_schema_tool",
                {"database": state.scan_config.get("database")},
                {},
                ValidationStatus.FAILED,
                str(exc),
            )
            raise
        state.column_profiles = profiles
        tables = sorted({profile.table for profile in profiles})
        signal_count = sum(len(profile.deterministic_signals) for profile in profiles)
        signal_summary = self._deterministic_signal_summary(
            state.policy_rule_pack,
            profiles,
        )
        prompt_version = state.prompt_versions.get("database_discovery_agent", "database_discovery_agent_v2.0")
        prompt_text = load_prompt(prompt_version) or ""
        llm_attempted = False
        llm_elapsed_ms = None
        llm_error = None
        llm_response = None
        fallback_used = False
        discovery_retry_count = 0
        rejected_llm_outputs: list[dict] = []
        discovery_interpretation = self._local_discovery_interpretation(profiles, tables, signal_count)
        discovery_deadline_seconds = int(os.getenv("PDDB_DISCOVERY_LLM_TIMEOUT_SECONDS", "60"))
        previous_context = self._agent_context(state, "policy_rule_agent")
        discovery_payload = {
            "previous_agent_context": previous_context,
            "database": state.scan_config.get("database"),
            "privacy_mode": state.privacy_mode.value,
            "sample_size": state.scan_config.get("sample_size"),
            "tables": tables,
            "column_count": len(profiles),
            "signal_count": signal_count,
            "policy_handoff": policy_handoff(state.policy_rule_pack, detection_limit=12, risk_limit=8),
            "profile_samples": self._discovery_profile_samples(profiles),
            "response_contract": {
                "discovery_summary": "one sentence, <= 220 characters",
                "classification_handoff": "3-6 short strings, each <= 160 characters",
                "risk_focus_tables": "table names only, max 8",
                "evidence_gaps": "0-5 short strings",
            },
        }
        if self.llm_client.available and state.privacy_mode.value != "local_only":
            llm_attempted = True
            timer = start_timer()
            try:
                response = self.llm_client.request_json(
                    name="database_discovery_interpretation",
                    system=(
                        prompt_text
                        + "\n"
                        "Interpret the already-collected database discovery evidence for the next agent. "
                        "Do not invent tables, columns, values, relationships, or SQL behavior. "
                        "Return one compact JSON object only. Do not include full policy rules or full table lists."
                    ),
                    payload=discovery_payload,
                    json_schema=self._discovery_response_schema(),
                    max_tokens=1200,
                    timeout_seconds=discovery_deadline_seconds,
                )
                llm_response = response
                discovery_interpretation = self._compact_discovery_response(response, discovery_interpretation)
                llm_elapsed_ms = elapsed_ms(timer)
            except LLMUnavailable as first_exc:
                discovery_retry_count = 1
                rejected_llm_outputs.append({"error": str(first_exc)})
                retry_payload = {
                    **discovery_payload,
                    "previous_error": str(first_exc),
                    "retry_instruction": (
                        "Your previous output was not valid JSON. Return only the four required keys. "
                        "Keep every value compact and do not add prose outside JSON."
                    ),
                }
                try:
                    response = self.llm_client.request_json(
                        name="database_discovery_interpretation_retry",
                        system=(
                            prompt_text
                            + "\nYour previous discovery response failed JSON parsing. "
                            "Return exactly one compact JSON object with keys discovery_summary, "
                            "classification_handoff, risk_focus_tables, and evidence_gaps. "
                            "No Markdown. No extra text."
                        ),
                        payload=retry_payload,
                        json_schema=self._discovery_response_schema(),
                        max_tokens=900,
                        timeout_seconds=discovery_deadline_seconds,
                    )
                    llm_response = response
                    discovery_interpretation = self._compact_discovery_response(response, discovery_interpretation)
                    discovery_payload = {"initial": discovery_payload, "retry": retry_payload}
                    llm_elapsed_ms = elapsed_ms(timer)
                except LLMUnavailable as exc:
                    llm_elapsed_ms = elapsed_ms(timer) if "timer" in locals() else None
                    llm_error = str(exc)
                    rejected_llm_outputs.append({"error": str(exc)})
                    fallback_used = True
        self._record_tool(
            state,
            event.name,
            "profile_database_schema_tool",
            {
                "database": state.scan_config.get("database"),
                "sample_size": state.scan_config.get("sample_size"),
                "adapter": adapter.adapter_id,
            },
            {"tables": len(tables), "column_profiles": len(profiles), "deterministic_signals": signal_count},
        )
        self._record_tool(
            state,
            event.name,
            "run_deterministic_signals_tool",
            {
                "regex_rules": len(signal_summary["regex_rules_available"]),
                "keyword_rules": len(signal_summary["keyword_rules_available"]),
                "column_profiles": len(profiles),
            },
            signal_summary,
        )
        state.debug_records.append(
            DebugRecord(
                scan_id=state.scan_id,
                agent_name=event.name,
                prompt_version=prompt_version,
                model=self.llm_client.config.model if self.llm_client.available else adapter.__class__.__name__,
                input_summary={
                    "database": state.scan_config.get("database"),
                    "sample_size": state.scan_config.get("sample_size"),
                    "privacy_mode": state.privacy_mode.value,
                    "llm_available": self.llm_client.available,
                },
                output={
                    "tables": tables,
                    "column_profiles": len(profiles),
                    "deterministic_signals": signal_count,
                    "deterministic_signal_summary": signal_summary,
                    "discovery_interpretation": discovery_interpretation,
                    "llm_payload_preview": discovery_payload,
                    "rejected_llm_outputs": rejected_llm_outputs,
                    "discovery_retry_count": discovery_retry_count,
                    "llm_error": llm_error,
                    "llm_response": llm_response,
                },
                conversation=llm_conversation(
                    prompt_title="Database discovery prompt",
                    prompt=prompt_text,
                    payload_title="Schema profile summary sent for discovery interpretation",
                    payload_summary={
                        "tables": len(tables),
                        "column_profiles": len(profiles),
                        "deterministic_signals": signal_count,
                        "profile_samples": min(len(profiles), 18),
                        "previous_agent_context": previous_context,
                        "policy_handoff": policy_handoff(state.policy_rule_pack, detection_limit=12, risk_limit=8),
                        "privacy_mode": state.privacy_mode.value,
                        "retry_count": discovery_retry_count,
                    },
                    outcome=(
                        "LLM discovery interpretation produced the classification handoff."
                        if llm_attempted and not fallback_used
                        else (
                            "Safe DB profiling completed; local discovery interpretation was used after LLM fallback."
                            if llm_attempted
                            else "Safe DB profiling completed; local discovery interpretation was used."
                        )
                    ),
                    error=llm_error,
                ),
                metrics={
                    **llm_metrics(
                        self.llm_client,
                        attempted=llm_attempted,
                        elapsed=llm_elapsed_ms,
                        fallback_used=fallback_used,
                        error=llm_error,
                        deadline_seconds=discovery_deadline_seconds,
                        submitted_items=min(len(profiles), 18) if llm_attempted else 0,
                        eligible_items=len(profiles),
                    ),
                    "tools_available": ["profile_database_schema_tool", "run_deterministic_signals_tool"],
                    "discovery_retry_count": discovery_retry_count,
                },
                product_assessment=assessment(
                    attempted=llm_attempted,
                    fallback_used=fallback_used,
                    error=llm_error,
                    deterministic_quality="Safe DB profiling uses a read-only adapter, preserves schema/sample evidence, and never allows arbitrary SQL.",
                ),
                validation_status=ValidationStatus.PASSED,
                retry_count=discovery_retry_count,
                fallback_used=fallback_used,
                error=llm_error,
            )
        )
        self._set_handoff(
            state,
            "database_discovery_agent",
            event.name,
            prompt_version,
            {
                "profile_summary": profile_summary(profiles),
                "discovery_interpretation": discovery_interpretation,
                "signal_summary": {
                    "columns_with_signals": signal_summary["columns_with_signals"],
                    "top_signals": signal_summary["top_signals"],
                    "regex_rule_count": len(signal_summary["regex_rules_available"]),
                    "keyword_rule_count": len(signal_summary["keyword_rules_available"]),
                },
            },
        )
        self._attach_agent_warning(event, state.debug_records[-1])
        self._enforce_required_ai_agent_success(state, event, state.debug_records[-1])
        self._complete(event, f"Profiled {len(profiles)} columns through {adapter.adapter_id}")
        self._branch(state, event.name, BranchDecisionValue.VALID, "Personal Data Classification Agent", "Database discovery completed.")

    def _discovery_response_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "discovery_summary": {"type": "string", "maxLength": 260},
                "classification_handoff": {
                    "type": "array",
                    "items": {"type": "string", "maxLength": 180},
                    "maxItems": 6,
                },
                "risk_focus_tables": {
                    "type": "array",
                    "items": {"type": "string", "maxLength": 80},
                    "maxItems": 8,
                },
                "evidence_gaps": {
                    "type": "array",
                    "items": {"type": "string", "maxLength": 180},
                    "maxItems": 5,
                },
            },
            "required": ["discovery_summary", "classification_handoff", "risk_focus_tables", "evidence_gaps"],
            "additionalProperties": False,
        }

    def _compact_discovery_response(
        self,
        response: dict,
        fallback: dict[str, list[str] | str],
    ) -> dict[str, list[str] | str]:
        def string_list(value: object, fallback_value: object, *, limit: int, max_length: int) -> list[str]:
            items = value if isinstance(value, list) else fallback_value
            if not isinstance(items, list):
                return []
            return [str(item)[:max_length] for item in items[:limit]]

        return {
            "discovery_summary": str(response.get("discovery_summary", fallback["discovery_summary"]))[:260],
            "classification_handoff": string_list(
                response.get("classification_handoff"),
                fallback["classification_handoff"],
                limit=6,
                max_length=180,
            ),
            "risk_focus_tables": string_list(
                response.get("risk_focus_tables"),
                fallback["risk_focus_tables"],
                limit=8,
                max_length=80,
            ),
            "evidence_gaps": string_list(
                response.get("evidence_gaps"),
                fallback["evidence_gaps"],
                limit=5,
                max_length=180,
            ),
        }

    def _deterministic_signal_summary(self, policy, profiles: list) -> dict:
        regex_rules = [
            {
                "name": rule.name,
                "category": rule.data_category,
                "pattern": rule.pattern,
                "confidence": rule.confidence,
            }
            for rule in policy.detection_rules
            if rule.type == "regex" and rule.pattern
        ]
        keyword_rules = [
            {
                "name": rule.name,
                "category": rule.data_category,
                "keywords": rule.keywords[:8],
                "confidence": rule.confidence,
            }
            for rule in policy.detection_rules
            if rule.type == "keyword"
        ]
        signal_counts: Counter[str] = Counter()
        regex_matches: Counter[str] = Counter()
        keyword_matches: Counter[str] = Counter()
        column_matches = []
        for profile in profiles:
            if not profile.deterministic_signals:
                continue
            signal_counts.update(profile.deterministic_signals)
            regex_hits = [signal for signal in profile.deterministic_signals if signal.startswith("regex:")]
            keyword_hits = [signal for signal in profile.deterministic_signals if signal.startswith("keyword:")]
            regex_matches.update(signal.removeprefix("regex:") for signal in regex_hits)
            keyword_matches.update(signal.split(":", 2)[1] for signal in keyword_hits if ":" in signal)
            if len(column_matches) < 24:
                column_matches.append(
                    {
                        "table": profile.table,
                        "column": profile.column,
                        "signals": profile.deterministic_signals[:8],
                        "sample_count": len(profile.sample_values),
                    }
                )
        return {
            "regex_rules_available": regex_rules,
            "keyword_rules_available": keyword_rules,
            "regex_matches": dict(regex_matches),
            "keyword_matches": dict(keyword_matches),
            "top_signals": dict(signal_counts.most_common(20)),
            "columns_with_signals": sum(1 for profile in profiles if profile.deterministic_signals),
            "column_signal_examples": column_matches,
        }

    def _local_discovery_interpretation(
        self,
        profiles: list,
        tables: list[str],
        signal_count: int,
    ) -> dict[str, list[str] | str]:
        table_signal_counts = Counter(
            profile.table
            for profile in profiles
            if profile.deterministic_signals
            and not any("business_identifier" in signal for signal in profile.deterministic_signals)
        )
        focus_tables = [table for table, _ in table_signal_counts.most_common(6)]
        review_candidates = [
            profile.identifier
            for profile in profiles
            if not profile.sample_values or profile.deterministic_signals
        ][:8]
        return {
            "discovery_summary": (
                f"Profiled {len(tables)} tables and {len(profiles)} columns with {signal_count} policy/schema signals. "
                "The handoff preserves schema evidence, sample availability, key hints, and deterministic policy signals for classification."
            ),
            "classification_handoff": [
                "Classify direct identifiers, contact fields, addresses, dates, free text, images, employee identifiers, and business identifiers separately.",
                "Use key metadata to distinguish operational IDs from employee/person identifiers.",
                "Treat missing samples, unknown text columns, and conflicting signals as review candidates.",
                *[f"Review evidence for {identifier}." for identifier in review_candidates[:5]],
            ][:8],
            "risk_focus_tables": focus_tables or tables[:6],
            "evidence_gaps": [
                f"{sum(1 for profile in profiles if not profile.sample_values)} columns have no sample values available.",
                "Storage controls, retention rules, and access controls are not visible from schema profiling alone.",
            ],
        }

    def _discovery_profile_samples(self, profiles: list) -> list[dict]:
        selected = sorted(
            profiles,
            key=lambda profile: (
                not bool(profile.deterministic_signals),
                not profile.is_primary_key,
                not profile.is_foreign_key,
                profile.table,
                profile.column,
            ),
        )[:18]
        return [
            {
                "table": profile.table,
                "column": profile.column,
                "data_type": profile.data_type,
                "nullable": profile.is_nullable,
                "primary_key": profile.is_primary_key,
                "foreign_key": profile.is_foreign_key,
                "referenced_table": profile.referenced_table,
                "row_count": profile.row_count,
                "sample_count": len(profile.sample_values),
                "sample_shapes": [self._sample_shape(value) for value in profile.sample_values[:3]],
                "deterministic_signals": profile.deterministic_signals[:6],
            }
            for profile in selected
        ]

    def _sample_shape(self, value: object) -> dict[str, object]:
        text = "" if value is None else str(value)
        return {
            "type": type(value).__name__,
            "length": len(text),
            "has_digits": any(char.isdigit() for char in text),
            "has_at_symbol": "@" in text,
            "has_whitespace": any(char.isspace() for char in text),
        }

    def _run_classification_node(self, state: ScanState) -> None:
        event = self._begin(state, "Personal Data Classification Agent", "Classifying column profiles")
        assert state.policy_rule_pack is not None
        self._prepare_create_agent(state, event.name, "classification_agent")
        previous_context = self._agent_context(
            state,
            "policy_rule_agent",
            "database_discovery_agent",
        )
        results, debug = self.classification_agent.run(
            state.scan_id,
            state.column_profiles,
            state.policy_rule_pack,
            previous_agent_context=previous_context,
        )
        state.classification_results = results
        debug.prompt_version = state.prompt_versions.get("classification_agent", debug.prompt_version)
        state.debug_records.append(debug)
        self._attach_agent_warning(event, debug)
        self._enforce_required_ai_agent_success(state, event, debug)
        self._set_handoff(
            state,
            "classification_agent",
            event.name,
            debug.prompt_version,
            {
                "classification_summary": classification_summary(results),
                "classification_samples": classification_handoff(results, limit=36),
                "review_required_identifiers": [
                    result.identifier
                    for result in results
                    if result.requires_human_review or result.category == ClassificationCategory.UNKNOWN
                ],
            },
        )
        self._complete(event, f"Classified {len(results)} columns")
        self._branch(state, event.name, BranchDecisionValue.VALID, "Classification Validation Gate", "Classification output produced.")

    def _validate_classification_node(self, state: ScanState) -> None:
        event = self._begin(state, "Classification Validation Gate", "Checking classification schema and known columns")
        errors: list[str] = []
        try:
            validate_classifications(state.column_profiles, state.classification_results)
        except ValidationError as exc:
            errors.append(str(exc))
        attempts = state.validation_attempts.get(event.name, 0)
        retry_available = bool(errors and attempts < 1)
        state.validation_attempts[event.name] = attempts + (1 if errors else 0)
        route = "classification_repair" if retry_available else ("safe_stop" if errors else "classification_critic")
        self._validation_event(
            state,
            event.name,
            "validate_classifications_tool",
            ValidationStatus.FAILED if errors else ValidationStatus.PASSED,
            errors,
            retry_available=retry_available,
            next_route=route,
        )
        if errors:
            self._complete_failed(event, "; ".join(errors))
            if not retry_available:
                state.errors.extend(errors)
                state.status = "failed"
                self._branch(state, event.name, BranchDecisionValue.SAFE_STOP, "END", "; ".join(errors))
            else:
                self._branch(state, event.name, BranchDecisionValue.REPAIR, "Classification Repair Agent", "; ".join(errors))
            return
        self._record_tool(
            state,
            event.name,
            "validate_classifications_tool",
            {"profiles": len(state.column_profiles), "classifications": len(state.classification_results)},
            {"valid": True},
        )
        self._complete(event, "Classification validation passed")
        self._branch(state, event.name, BranchDecisionValue.VALID, "Classification Critic Agent", "Classification validation passed.")

    def _run_classification_repair_node(self, state: ScanState) -> None:
        event = self._begin(state, "Classification Repair Agent", "Repairing invalid classification output")
        known = {profile.identifier: profile for profile in state.column_profiles}
        existing = {result.identifier: result for result in state.classification_results if result.identifier in known}
        for identifier, profile in known.items():
            if identifier not in existing:
                existing[identifier] = ClassificationResult(
                    table=profile.table,
                    column=profile.column,
                    category=ClassificationCategory.UNKNOWN,
                    personal_data=False,
                    sensitivity="low",
                    confidence=0.35,
                    evidence={"repair": "missing classification filled by repair agent"},
                    reason="Classification was missing or invalid and requires human review.",
                    requires_human_review=True,
                )
        state.classification_results = [existing[key] for key in known]
        debug = DebugRecord(
            scan_id=state.scan_id,
            agent_name=event.name,
            prompt_version=state.prompt_versions.get("classification_repair_agent", "classification_repair_agent_v2.0"),
            model="classification-repair-agent-v1",
            input_summary={"profiles": len(state.column_profiles)},
            output={"classifications": len(state.classification_results), "repair_strategy": "fill_missing_unknown"},
            metrics={"tools_available": ["validate_classifications_tool"]},
            validation_status=ValidationStatus.PASSED,
        )
        state.debug_records.append(debug)
        self._complete(event, "Repaired classification set for validation retry")
        self._branch(state, event.name, BranchDecisionValue.RETRY, "Classification Validation Gate", "Classification repair completed.")

    def _run_classification_critic_node(self, state: ScanState) -> None:
        event = self._begin(state, "Classification Critic Agent", "Critiquing classification confidence and evidence")
        review_candidates = [
            result for result in state.classification_results
            if result.requires_human_review
            or result.category == ClassificationCategory.UNKNOWN
        ]
        known_classifications = {result.identifier: result for result in state.classification_results}
        allowed_review_identifiers = sorted(known_classifications)
        required_review_identifiers = [result.identifier for result in review_candidates]
        critic_items = self._critic_classification_summaries(state.classification_results)
        prompt_version = state.prompt_versions.get("classification_critic_agent", "classification_critic_agent_v2.0")
        prompt_text = load_prompt(prompt_version) or ""
        previous_context = self._agent_context(
            state,
            "policy_rule_agent",
            "database_discovery_agent",
            "classification_agent",
        )
        llm_attempted = False
        llm_elapsed_ms = None
        llm_error = None
        llm_output: dict = {}
        rejected_llm_outputs: list[dict] = []
        critic_retry_count = 0
        if self.llm_client.available and state.classification_results:
            llm_attempted = True
            timer = start_timer()
            try:
                llm_output = self.llm_client.request_json(
                    name="classification_critic",
                    system=(
                        prompt_text
                        + "\nReview classification quality for the active privacy-policy database scan. "
                        "Return JSON only. You may add review items, but you must not remove "
                        "items that fail confidence, unknown-category, or validation guardrails."
                    ),
                    payload={
                        "previous_agent_context": previous_context,
                        "policy": state.policy_rule_pack.policy_name if state.policy_rule_pack else "unknown",
                        "policy_handoff": policy_handoff(state.policy_rule_pack) if state.policy_rule_pack else {},
                        "purpose": state.purpose,
                        "classification_summary": dict(Counter(result.category.value for result in state.classification_results)),
                        "allowed_review_identifiers": allowed_review_identifiers,
                        "required_review_identifiers": required_review_identifiers,
                        "classification_items": critic_items,
                        "guardrail_review_candidates": [
                            {
                                "identifier": result.identifier,
                                "category": result.category.value,
                                "confidence": result.confidence,
                                "reason": result.reason,
                                "requires_human_review": result.requires_human_review,
                            }
                            for result in review_candidates[:40]
                        ],
                    },
                    json_schema=self._critic_response_schema(allowed_review_identifiers),
                    max_tokens=1200,
                )
                try:
                    added = self._merge_critic_review_identifiers(
                        llm_output,
                        known_classifications,
                        review_candidates,
                    )
                except LLMUnavailable as validation_exc:
                    critic_retry_count = 1
                    rejected_llm_outputs.append(
                        {
                            "error": str(validation_exc),
                            "response": llm_output,
                        }
                    )
                    llm_output = self.llm_client.request_json(
                        name="classification_critic_repair",
                        system=(
                            prompt_text
                            + "\nYour previous response failed validation. Return JSON only. "
                            "The `review_identifiers` array must contain exact values copied from "
                            "`allowed_review_identifiers`. Do not return category names, risk labels, "
                            "table names by themselves, or explanations in that array."
                        ),
                        payload={
                            "previous_agent_context": previous_context,
                            "validation_error": str(validation_exc),
                            "previous_invalid_response": rejected_llm_outputs[-1]["response"],
                            "policy_handoff": policy_handoff(state.policy_rule_pack) if state.policy_rule_pack else {},
                            "allowed_review_identifiers": allowed_review_identifiers,
                            "required_review_identifiers": required_review_identifiers,
                            "classification_items": critic_items,
                        },
                        json_schema=self._critic_response_schema(allowed_review_identifiers),
                        max_tokens=900,
                    )
                    added = self._merge_critic_review_identifiers(
                        llm_output,
                        known_classifications,
                        review_candidates,
                    )
                llm_output["accepted_added_review_identifiers"] = added
                state.classification_results = [
                    known_classifications.get(result.identifier, result)
                    for result in state.classification_results
                ]
                llm_elapsed_ms = elapsed_ms(timer)
            except LLMUnavailable as exc:
                llm_elapsed_ms = elapsed_ms(timer) if "timer" in locals() else None
                llm_error = str(exc)
        event.critic_result = "human_review_required" if review_candidates else "pass"
        debug = DebugRecord(
            scan_id=state.scan_id,
            agent_name=event.name,
            prompt_version=prompt_version,
            model=self.llm_client.config.model if self.llm_client.available else "classification-critic-agent-v1",
            input_summary={
                "classifications": len(state.classification_results),
                "review_threshold": "category_aware",
                "review_policy": "requires_human_review flag or unknown category",
                "llm_available": self.llm_client.available,
            },
            output={
                "decision": event.critic_result,
                "review_items": len(review_candidates),
                "columns": [result.identifier for result in review_candidates[:20]],
                "llm_payload_preview": {
                    "previous_agent_context": previous_context,
                    "policy_handoff": policy_handoff(state.policy_rule_pack) if state.policy_rule_pack else {},
                    "allowed_review_identifiers": allowed_review_identifiers,
                    "required_review_identifiers": required_review_identifiers,
                    "classification_items": critic_items,
                },
                "llm_error": llm_error,
                "llm_output": llm_output,
            },
            conversation=llm_conversation(
                prompt_title="Classification critic prompt",
                prompt=prompt_text,
                payload_title="Classification review candidates",
                payload_summary={
                    "classifications": len(state.classification_results),
                    "guardrail_review_candidates": len(review_candidates),
                    "allowed_review_identifiers": len(allowed_review_identifiers),
                    "classification_items": len(critic_items),
                    "previous_agent_context": previous_context,
                    "policy_handoff": policy_handoff(state.policy_rule_pack) if state.policy_rule_pack else {},
                    "review_policy": "requires_human_review flag or unknown category",
                    "category_counts": dict(Counter(result.category.value for result in state.classification_results)),
                },
                outcome=(
                    "LLM critic output was repaired after validation retry and merged with guardrail review candidates."
                    if llm_attempted and not llm_error and critic_retry_count
                    else (
                        "LLM critic output was merged with guardrail review candidates."
                        if llm_attempted and not llm_error
                        else "Guardrail critic route used for final output."
                    )
                ),
                error=llm_error,
            ),
            metrics={
                **llm_metrics(
                    self.llm_client,
                    attempted=llm_attempted,
                    elapsed=llm_elapsed_ms,
                    fallback_used=bool(llm_error),
                    error=llm_error,
                    submitted_items=len(critic_items) if llm_attempted else 0,
                    eligible_items=len(state.classification_results),
                ),
                "tools_available": ["validate_classifications_tool", "request_human_review_tool"],
                "critic_retry_count": critic_retry_count,
            },
            product_assessment=assessment(
                attempted=llm_attempted,
                fallback_used=bool(llm_error),
                error=llm_error,
                deterministic_quality="Guardrails require review for unknown, low-confidence, or explicitly flagged classifications.",
            ),
            validation_status=ValidationStatus.PASSED,
            retry_count=critic_retry_count,
            fallback_used=bool(llm_error),
            error=llm_error,
        )
        if rejected_llm_outputs:
            debug.output["rejected_llm_outputs"] = rejected_llm_outputs
            debug.output["critic_retry_count"] = critic_retry_count
        state.debug_records.append(debug)
        self._attach_agent_warning(event, debug)
        self._enforce_required_ai_agent_success(state, event, debug)
        self._set_handoff(
            state,
            "classification_critic_agent",
            event.name,
            prompt_version,
            {
                "decision": event.critic_result,
                "review_identifiers": [result.identifier for result in review_candidates],
                "accepted_added_review_identifiers": llm_output.get("accepted_added_review_identifiers", []),
                "llm_rationale": llm_output.get("rationale"),
            },
        )
        self._complete(event, f"Critic decision: {event.critic_result}")
        target = "Human Review Gate" if review_candidates else "Compliance & Risk Scoring Agent"
        decision = BranchDecisionValue.HUMAN_REVIEW if review_candidates else BranchDecisionValue.VALID
        self._branch(state, event.name, decision, target, f"{len(review_candidates)} classifications require review.")

    def _critic_response_schema(self, allowed_review_identifiers: list[str]) -> dict:
        identifier_schema: dict[str, object] = {"type": "string"}
        if allowed_review_identifiers:
            identifier_schema["enum"] = allowed_review_identifiers
        return {
            "type": "object",
            "properties": {
                "decision": {"type": "string"},
                "review_identifiers": {"type": "array", "items": identifier_schema},
                "rationale": {"type": "string"},
            },
            "required": ["decision", "review_identifiers", "rationale"],
            "additionalProperties": False,
        }

    def _merge_critic_review_identifiers(
        self,
        llm_output: dict,
        known_classifications: dict[str, ClassificationResult],
        review_candidates: list[ClassificationResult],
    ) -> list[str]:
        invalid_identifiers: list[str] = []
        added: list[str] = []
        existing = {result.identifier for result in review_candidates}
        for raw_identifier in llm_output.get("review_identifiers", []):
            identifier = str(raw_identifier)
            if identifier not in known_classifications:
                invalid_identifiers.append(identifier)
                continue
            if identifier not in existing:
                result = known_classifications[identifier]
                rationale = str(llm_output.get("rationale") or "Classification critic requested human review.")
                evidence = dict(result.evidence or {})
                evidence["critic_review"] = {
                    "requested_by": "Classification Critic Agent",
                    "rationale": rationale[:500],
                }
                updated = result.model_copy(
                    update={
                        "requires_human_review": True,
                        "evidence": evidence,
                        "reason": (
                            f"{result.reason} Critic requested human review: {rationale[:180]}"
                        ),
                    }
                )
                known_classifications[identifier] = updated
                review_candidates.append(updated)
                existing.add(identifier)
                added.append(identifier)
        if invalid_identifiers:
            preview = ", ".join(invalid_identifiers[:8])
            raise LLMUnavailable(f"Critic invented column identifier(s): {preview}")
        return added

    def _critic_classification_summaries(
        self,
        classifications: list[ClassificationResult],
        limit: int = 120,
    ) -> list[dict]:
        items = []
        for result in classifications[:limit]:
            evidence = result.evidence or {}
            items.append(
                {
                    "identifier": result.identifier,
                    "category": result.category.value,
                    "personal_data": result.personal_data,
                    "confidence": result.confidence,
                    "requires_human_review": result.requires_human_review,
                    "signals": list(evidence.get("deterministic_signals") or [])[:6],
                    "sample_values": [str(value)[:80] for value in list(evidence.get("sample_values") or [])[:3]],
                    "reason": result.reason[:240],
                }
            )
        return items

    def _run_human_review_node(self, state: ScanState) -> None:
        event = self._begin(state, "Human Review Gate", "Creating review items for unresolved classifications")
        existing = {f"{item.table}.{item.column}" for item in state.pending_review_items if item.table and item.column}
        profile_map = {profile.identifier: profile for profile in state.column_profiles}
        created = 0
        for result in state.classification_results:
            if (
                not result.requires_human_review
                and result.category != ClassificationCategory.UNKNOWN
            ):
                continue
            if result.identifier in existing:
                continue
            profile = profile_map.get(result.identifier)
            evidence = dict(result.evidence or {})
            if profile is not None:
                evidence.setdefault("data_type", profile.data_type)
                evidence.setdefault("sample_values", [str(value) for value in profile.sample_values[:5]])
                evidence.setdefault("sample_shapes", [self._sample_shape(value) for value in profile.sample_values[:5]])
                evidence.setdefault("deterministic_signals", profile.deterministic_signals[:8])
                evidence.setdefault(
                    "schema_context",
                    {
                        "primary_key": profile.is_primary_key,
                        "foreign_key": profile.is_foreign_key,
                        "referenced_table": profile.referenced_table,
                        "nullable": profile.is_nullable,
                        "row_count": profile.row_count,
                    },
                )
            state.pending_review_items.append(
                ReviewItem(
                    review_id=f"{state.scan_id}:{result.identifier}",
                    scan_id=state.scan_id,
                    review_type="classification",
                    table=result.table,
                    column=result.column,
                    reason=result.reason,
                    evidence=evidence,
                    proposed_output=result.model_dump(mode="json"),
                )
            )
            created += 1
        event.human_review_status = "pending" if state.pending_review_items else "none"
        self._record_tool(
            state,
            event.name,
            "request_human_review_tool",
            {"classification_results": len(state.classification_results)},
            {"created": created, "pending": len(state.pending_review_items)},
        )
        state.debug_records.append(
            DebugRecord(
                scan_id=state.scan_id,
                agent_name=event.name,
                prompt_version="human_review_gate_v1.0",
                model="human-review-router",
                input_summary={"review_candidates": created},
                output={"pending_review_items": len(state.pending_review_items)},
                validation_status=ValidationStatus.PASSED,
            )
        )
        self._set_handoff(
            state,
            "human_review_gate",
            event.name,
            "human_review_gate_v1.0",
            review_handoff(state.pending_review_items),
        )
        self._complete(event, f"Created {created} review items")
        self._branch(state, event.name, BranchDecisionValue.VALID, "Compliance & Risk Scoring Agent", "Review items recorded; scan continues with review flags.")

    def _run_scoring_node(self, state: ScanState) -> None:
        event = self._begin(state, "Compliance & Risk Scoring Agent", "Scoring compliance risk")
        assert state.policy_rule_pack is not None
        self._prepare_create_agent(state, event.name, "compliance_scoring_agent")
        previous_context = self._agent_context(
            state,
            "policy_rule_agent",
            "database_discovery_agent",
            "classification_agent",
            "classification_critic_agent",
            "human_review_gate",
        )
        findings, scores, debug = self.scoring_agent.run(
            state.scan_id,
            state.classification_results,
            state.policy_rule_pack,
            state.purpose,
            previous_agent_context=previous_context,
        )
        state.compliance_results = findings
        state.risk_scores = scores
        debug.prompt_version = state.prompt_versions.get("compliance_scoring_agent", debug.prompt_version)
        state.debug_records.append(debug)
        self._attach_agent_warning(event, debug)
        self._enforce_required_ai_agent_success(state, event, debug)
        self._set_handoff(
            state,
            "compliance_scoring_agent",
            event.name,
            debug.prompt_version,
            {
                "risk_scores": scores.model_dump(mode="json"),
                "score_handoff": score_handoff(findings),
            },
        )
        self._complete(event, f"Generated {len(findings)} findings; score {scores.overall_score}/100")
        self._branch(state, event.name, BranchDecisionValue.VALID, "Scoring Validation Gate", "Scoring output produced.")

    def _validate_scoring_node(self, state: ScanState) -> None:
        event = self._begin(state, "Scoring Validation Gate", "Validating findings and scores")
        errors: list[str] = []
        try:
            assert state.risk_scores is not None
            validate_findings(state.column_profiles, state.compliance_results, state.risk_scores)
        except Exception as exc:  # noqa: BLE001 - validation errors are routed through graph state.
            errors.append(str(exc))
        self._validation_event(
            state,
            event.name,
            "validate_compliance_findings_tool",
            ValidationStatus.FAILED if errors else ValidationStatus.PASSED,
            errors,
            next_route="safe_stop" if errors else "remediation_agent",
        )
        if errors:
            state.errors.extend(errors)
            state.status = "failed"
            self._complete_failed(event, "; ".join(errors))
            self._branch(state, event.name, BranchDecisionValue.SAFE_STOP, "END", "; ".join(errors))
            return
        self._complete(event, "Scoring validation passed")
        self._branch(state, event.name, BranchDecisionValue.VALID, "Remediation & Masking Agent", "Scoring validation passed.")

    def _run_remediation_node(self, state: ScanState) -> None:
        event = self._begin(state, "Remediation & Masking Agent", "Generating remediation and masking preview")
        assert state.policy_rule_pack is not None
        assert state.risk_scores is not None
        self._prepare_create_agent(state, event.name, "remediation_reporting_agent")
        previous_context = self._agent_context(
            state,
            "policy_rule_agent",
            "database_discovery_agent",
            "classification_agent",
            "classification_critic_agent",
            "human_review_gate",
            "compliance_scoring_agent",
        )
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
            pending_review_items=state.pending_review_items,
            previous_agent_context=previous_context,
        )
        state.masking_plan = plan
        state.masking_preview = preview
        state.report = report
        debug.agent_name = event.name
        debug.prompt_version = state.prompt_versions.get("remediation_reporting_agent", debug.prompt_version)
        state.debug_records.append(debug)
        self._attach_agent_warning(event, debug)
        self._enforce_required_ai_agent_success(state, event, debug)
        self._set_handoff(
            state,
            "remediation_reporting_agent",
            event.name,
            debug.prompt_version,
            {
                "masking_handoff": masking_handoff(plan),
                "report_summary": {
                    "overall_score": report.risk_scores.get("overall_score"),
                    "human_review_summary": report.human_review_summary,
                    "llm_warnings": report.llm_warnings,
                    "key_risks": report.key_risks[:8],
                    "remediation_actions": report.remediation_actions[:8],
                },
            },
        )
        self._complete(event, f"Generated {len(plan)} masking decisions")
        self._branch(state, event.name, BranchDecisionValue.VALID, "Masking Validation Gate", "Masking output produced.")

    def _validate_masking_node(self, state: ScanState) -> None:
        event = self._begin(state, "Masking Validation Gate", "Validating masking safety")
        errors: list[str] = []
        try:
            validate_masking_plan(state.column_profiles, state.masking_plan)
        except ValidationError as exc:
            errors.append(str(exc))
        self._validation_event(
            state,
            event.name,
            "validate_masking_plan_tool",
            ValidationStatus.FAILED if errors else ValidationStatus.PASSED,
            errors,
            next_route="safe_stop" if errors else "report_agent",
        )
        if errors:
            state.errors.extend(errors)
            state.status = "failed"
            self._complete_failed(event, "; ".join(errors))
            self._branch(state, event.name, BranchDecisionValue.SAFE_STOP, "END", "; ".join(errors))
            return
        self._complete(event, "Masking validation passed")
        self._branch(state, event.name, BranchDecisionValue.VALID, "Report Agent", "Masking validation passed.")

    def _run_report_node(self, state: ScanState) -> None:
        event = self._begin(state, "Report Agent", "Finalizing report and run artifacts")
        for pending in state.agent_timeline:
            if pending.status == WorkflowStatus.PENDING:
                pending.status = WorkflowStatus.COMPLETED
                pending.current_task = "Skipped by graph route"
                pending.end_time = datetime.now(timezone.utc)
        state.status = "completed"
        self._complete(event, "Final report and artifacts ready")
        self._branch(state, event.name, BranchDecisionValue.COMPLETE, "END", "Workflow completed.")
        if state.report is not None:
            llm_warnings = [
                warning
                for timeline_event in state.agent_timeline
                for warning in timeline_event.warnings
            ]
            limitations = [
                limitation
                for limitation in state.report.limitations
                if not limitation.startswith("Privacy mode:")
            ]
            privacy_limitation = (
                f"Privacy mode: {state.privacy_mode.value}. Sample persistence and external LLM use should be reviewed before non-demo use."
            )
            fallback_warnings = [
                warning
                for warning in llm_warnings
                if any(
                    marker in warning.lower()
                    for marker in ("fallback", "failed", "unavailable", "required llm call failed")
                )
            ]
            slow_warnings = [warning for warning in llm_warnings if "slow" in warning.lower()]
            if fallback_warnings and not any("fallback" in limitation.lower() for limitation in limitations):
                limitations.append("One or more LLM calls used fallback behavior; review the Agent Trace before relying on the report.")
            if slow_warnings and not any("slow" in limitation.lower() for limitation in limitations):
                limitations.append("One or more LLM calls were slow; review agent timing before using this configuration for a live demo.")
            markdown = state.report.markdown
            if llm_warnings and "## LLM Warnings" not in markdown:
                markdown = "\n".join([markdown, "", "## LLM Warnings", *[f"- {warning}" for warning in llm_warnings]])
            if privacy_limitation not in markdown:
                markdown = "\n".join([markdown, "", "## Privacy Mode", f"- {privacy_limitation}"])
            state.report = state.report.model_copy(
                update={
                    "agent_timeline": [
                        timeline_event.model_dump(mode="json")
                        for timeline_event in state.agent_timeline
                    ],
                    "llm_warnings": llm_warnings,
                    "limitations": [*limitations, privacy_limitation],
                    "markdown": markdown,
                }
            )
        previous_context = self._agent_context(
            state,
            "policy_rule_agent",
            "database_discovery_agent",
            "classification_agent",
            "classification_critic_agent",
            "human_review_gate",
            "compliance_scoring_agent",
            "remediation_reporting_agent",
        )
        self._set_handoff(
            state,
            "report_agent",
            event.name,
            "report_agent_v1.0",
            {
                "status": state.status,
                "overall_score": state.risk_scores.overall_score if state.risk_scores else None,
                "pending_review_items": len(state.pending_review_items),
                "artifact_outputs": [
                    "run_manifest.json",
                    "workflow_state_snapshot.json",
                    "agent_handoffs.json",
                    "agent_traces/*.json",
                    "exports/report.md",
                    "exports/report.json",
                ],
            },
        )
        state.debug_records.append(
            DebugRecord(
                scan_id=state.scan_id,
                agent_name=event.name,
                prompt_version="report_agent_v1.0",
                model="report-finalizer",
                input_summary={"report_available": state.report is not None},
                output={
                    "overall_score": state.risk_scores.overall_score if state.risk_scores else None,
                    "previous_agent_context": previous_context,
                },
                validation_status=ValidationStatus.PASSED,
            )
        )
        artifact_writer.write_all(state)

    def _route_classification_validation(self, raw_state: dict) -> str:
        state = ScanState.model_validate(raw_state)
        if state.errors or state.status == "failed":
            return "fail"
        latest = next((item for item in reversed(state.branch_decisions) if item.from_node == "Classification Validation Gate"), None)
        return "repair" if latest and latest.decision == BranchDecisionValue.REPAIR else "valid"

    def _route_classification_critic(self, raw_state: dict) -> str:
        state = ScanState.model_validate(raw_state)
        latest = next((item for item in reversed(state.branch_decisions) if item.from_node == "Classification Critic Agent"), None)
        return "human_review" if latest and latest.decision == BranchDecisionValue.HUMAN_REVIEW else "scoring"

    def _route_scoring_validation(self, raw_state: dict) -> str:
        state = ScanState.model_validate(raw_state)
        return "fail" if state.errors or state.status == "failed" else "valid"

    def _route_masking_validation(self, raw_state: dict) -> str:
        state = ScanState.model_validate(raw_state)
        return "fail" if state.errors or state.status == "failed" else "valid"

    def _prepare_create_agent(self, state: ScanState, agent_name: str, prompt_key: str) -> None:
        prompt_version = state.prompt_versions.get(prompt_key, "")
        prompt = load_prompt(prompt_version)
        _, runtime = create_langchain_agent(
            system_prompt=prompt or agent_name,
            tools=[],
            llm_client=self.llm_client,
        )
        self._record_tool(
            state,
            agent_name,
            "create_agent_runtime",
            {"prompt_version": prompt_version},
            runtime.__dict__,
            ValidationStatus.PASSED if runtime.available else ValidationStatus.NOT_RUN,
            runtime.reason,
        )
        if self._ai_required(state) and not runtime.available:
            error = (
                f"{agent_name} could not initialize the required LangChain create_agent runtime"
                f": {runtime.reason or 'runtime unavailable'}"
            )
            event = next((item for item in state.agent_timeline if item.name == agent_name), None)
            if event:
                event.warnings.append(self._short_warning(error))
                self._complete_failed(event, error)
            raise RuntimeError(error)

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

    def _complete_failed(self, event: TimelineEvent, error: str) -> None:
        event.status = WorkflowStatus.FAILED
        event.current_task = "Failed"
        event.end_time = datetime.now(timezone.utc)
        event.validation_result = ValidationStatus.FAILED
        event.error = error

    def _attach_agent_warning(self, event: TimelineEvent, debug: DebugRecord) -> None:
        if debug.validation_status == ValidationStatus.FAILED and debug.error:
            event.warnings.append(self._short_warning(debug.error))
            return
        if debug.fallback_used:
            if debug.error:
                event.warnings.append(
                    f"LLM call failed: {self._short_warning(debug.error)} Validated fallback output was used."
                )
            else:
                event.warnings.append("Agent used validated fallback output.")
            return
        metrics = debug.metrics or {}
        retry_count = debug.retry_count or metrics.get("critic_retry_count") or 0
        if retry_count:
            event.warnings.append(
                f"LLM output required {retry_count} validation retry before it was accepted."
            )
        elapsed = metrics.get("llm_elapsed_ms")
        if not metrics.get("llm_attempted") or not isinstance(elapsed, int):
            return
        warning_threshold_ms = int(os.getenv("PDDB_LLM_SLOW_WARNING_MS", "60000"))
        if elapsed < warning_threshold_ms:
            return
        call_count = metrics.get("llm_call_count") or debug.output.get("llm_batches") or 1
        call_note = (
            f" across {call_count} LLM calls"
            if isinstance(call_count, int) and call_count > 1
            else ""
        )
        event.warnings.append(
            f"LLM call was slow: {elapsed / 1000:.1f}s total{call_note}. Consider a faster model, smaller batch size, or a higher timeout for live demos."
        )

    def _ai_required(self, state: ScanState) -> bool:
        return bool(state.scan_config.get("require_ai_agents", True))

    def _enforce_required_ai_agent_success(
        self,
        state: ScanState,
        event: TimelineEvent,
        debug: DebugRecord,
    ) -> None:
        if not self._ai_required(state):
            return
        metrics = debug.metrics or {}
        if metrics.get("cache_hit") is True:
            return
        error = None
        if not metrics.get("llm_available"):
            error = f"{debug.agent_name} cannot run in required AI-agent mode because the LLM is unavailable."
        elif debug.error:
            error = f"{debug.agent_name} required LLM call failed: {debug.error}"
        elif debug.fallback_used or metrics.get("fallback_used"):
            error = f"{debug.agent_name} used fallback output in required AI-agent mode."
        elif not metrics.get("llm_attempted") and metrics.get("llm_eligible_items", 0) > 0:
            error = f"{debug.agent_name} did not call the LLM even though AI-agent mode is required."
        if not error:
            return
        warning = self._short_warning(error)
        if warning not in event.warnings:
            event.warnings.append(warning)
        self._complete_failed(event, error)
        self._branch(state, event.name, BranchDecisionValue.SAFE_STOP, "END", warning)
        raise RuntimeError(error)

    def _short_warning(self, warning: str, limit: int = 220) -> str:
        compact = " ".join(str(warning).split())
        if len(compact) <= limit:
            return compact
        return f"{compact[: limit - 1].rstrip()}..."

    def _mark_current_failed(self, state: ScanState, error: str) -> None:
        for event in state.agent_timeline:
            if event.status == WorkflowStatus.RUNNING:
                self._complete_failed(event, error)
                return

    def _record_tool(
        self,
        state: ScanState,
        agent_name: str,
        tool_name: str,
        input_summary: dict,
        output_summary: dict,
        status: ValidationStatus = ValidationStatus.PASSED,
        error: str | None = None,
    ) -> None:
        state.tool_call_records.append(
            ToolCallRecord(
                scan_id=state.scan_id,
                agent_name=agent_name,
                tool_name=tool_name,
                input_summary=input_summary,
                output_summary=output_summary,
                status=status,
                error=error,
            )
        )
        event = next((item for item in state.agent_timeline if item.name == agent_name), None)
        if event and tool_name not in event.tools_used:
            event.tools_used.append(tool_name)

    def _validation_event(
        self,
        state: ScanState,
        agent_name: str,
        validator_name: str,
        status: ValidationStatus,
        errors: list[str],
        warnings: list[str] | None = None,
        retry_available: bool = False,
        next_route: str = "",
    ) -> None:
        state.validation_events.append(
            ValidationEvent(
                scan_id=state.scan_id,
                agent_name=agent_name,
                validator_name=validator_name,
                status=status,
                errors=errors,
                warnings=warnings or [],
                retry_available=retry_available,
                next_route=next_route,
            )
        )

    def _branch(
        self,
        state: ScanState,
        from_node: str,
        decision: BranchDecisionValue,
        to_node: str,
        reason: str,
    ) -> None:
        state.branch_decisions.append(
            BranchDecision(
                scan_id=state.scan_id,
                from_node=from_node,
                decision=decision,
                to_node=to_node,
                reason=reason,
                state_summary={
                    "profiles": len(state.column_profiles),
                    "classifications": len(state.classification_results),
                    "findings": len(state.compliance_results),
                    "pending_review_items": len(state.pending_review_items),
                },
            )
        )
        event = next((item for item in state.agent_timeline if item.name == from_node), None)
        if event:
            event.branch_decision = decision.value
