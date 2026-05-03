from __future__ import annotations

from app.schemas.classification import ClassificationResult
from app.schemas.column_profile import ColumnProfile
from app.schemas.compliance import ComplianceFinding, RiskScores
from app.schemas.debug import DebugRecord, ReviewItem, TimelineEvent
from app.schemas.masking import MaskingPlanItem
from app.schemas.policy import PolicyRulePack
from app.schemas.report import ComplianceReport
from app.services.agent_trace import (
    assessment,
    elapsed_ms,
    llm_conversation,
    llm_metrics,
    start_timer,
)
from app.services.llm_client import LLMClient, LLMUnavailable
from app.services.masking_service import MaskingService
from app.services.prompt_loader import load_prompt, prompt_metadata
from app.services.report_renderer import ReportRenderer


PROMPT_VERSION = "remediation_reporting_agent_v2.0"


class RemediationMaskingReportingAgent:
    def __init__(
        self,
        masking_service: MaskingService | None = None,
        report_renderer: ReportRenderer | None = None,
        llm_client: LLMClient | None = None,
    ) -> None:
        self.masking_service = masking_service or MaskingService()
        self.report_renderer = report_renderer or ReportRenderer()
        self.llm_client = llm_client or LLMClient()

    def run(
        self,
        scan_id: str,
        profiles: list[ColumnProfile],
        classifications: list[ClassificationResult],
        findings: list[ComplianceFinding],
        scores: RiskScores,
        policy: PolicyRulePack,
        purpose: str,
        timeline: list[TimelineEvent],
        enable_masking_preview: bool,
        pending_review_items: list[ReviewItem] | None = None,
        previous_agent_context: dict | None = None,
    ) -> tuple[list[MaskingPlanItem], list[MaskingPlanItem], ComplianceReport, DebugRecord]:
        previous_agent_context = previous_agent_context or {}
        masking_plan = self.masking_service.generate_plan(profiles, classifications, policy)
        masking_preview = masking_plan if enable_masking_preview else []
        report = self.report_renderer.render(
            policy=policy,
            purpose=purpose,
            timeline=timeline,
            classifications=classifications,
            findings=findings,
            scores=scores,
            masking_plan=masking_plan,
            review_items=pending_review_items,
        )
        fallback_used = False
        llm_error = None
        llm_attempted = False
        llm_elapsed_ms = None
        llm_response: dict | None = None
        prompt_text = load_prompt(PROMPT_VERSION) or ""
        if self.llm_client.available:
            try:
                llm_attempted = True
                timer = start_timer()
                report, llm_response = self._enhance_report(
                    report,
                    prompt_text,
                    previous_agent_context,
                )
                llm_elapsed_ms = elapsed_ms(timer)
            except LLMUnavailable as exc:
                llm_elapsed_ms = elapsed_ms(timer) if "timer" in locals() else None
                fallback_used = True
                llm_error = str(exc)
        debug = DebugRecord(
            scan_id=scan_id,
            agent_name="Remediation, Masking & Reporting Agent",
            prompt_version=PROMPT_VERSION,
            model=self.llm_client.config.model if self.llm_client.available else "deterministic-remediation-reporter-v1",
            input_summary={
                "findings": len(findings),
                "classifications": len(classifications),
                "enable_masking_preview": enable_masking_preview,
                "llm_available": self.llm_client.available,
                **prompt_metadata(PROMPT_VERSION),
            },
            output={
                "masking_plan_items": len(masking_plan),
                "report_overall_score": report.risk_scores.get("overall_score"),
                "llm_payload_preview": self._report_payload(report, previous_agent_context),
                "llm_error": llm_error,
                "llm_response": llm_response,
            },
            conversation=llm_conversation(
                prompt_title="Executive report wording prompt",
                prompt=prompt_text,
                payload_title="Report draft sent for wording enhancement",
                payload_summary={
                    "executive_summary_chars": len(report.executive_summary),
                    "key_risks": len(report.key_risks),
                    "remediation_actions": len(report.remediation_actions),
                    "limitations": len(report.limitations),
                    "human_review_summary": report.human_review_summary,
                    "previous_agent_context": previous_agent_context,
                },
                outcome=(
                    "LLM wording merged into final report."
                    if llm_attempted and not fallback_used
                    else "Deterministic report wording used for final output."
                ),
                error=llm_error,
            ),
            metrics=llm_metrics(
                self.llm_client,
                attempted=llm_attempted,
                elapsed=llm_elapsed_ms,
                fallback_used=fallback_used,
                error=llm_error,
                submitted_items=1 if llm_attempted else 0,
                eligible_items=1,
            ),
            product_assessment=assessment(
                attempted=llm_attempted,
                fallback_used=fallback_used,
                error=llm_error,
                deterministic_quality="Deterministic reporting keeps scores, findings, masking decisions, and limitations traceable to prior agents.",
            ),
            validation_status="passed",
            fallback_used=fallback_used,
            error=llm_error,
        )
        return masking_plan, masking_preview, report, debug

    def _enhance_report(
        self,
        report: ComplianceReport,
        prompt_text: str | None = None,
        previous_agent_context: dict | None = None,
    ) -> tuple[ComplianceReport, dict]:
        payload = self._report_payload(report, previous_agent_context or {})
        response = self.llm_client.request_json(
            name="report_wording",
            system=(
                (prompt_text if prompt_text is not None else (load_prompt(PROMPT_VERSION) or ""))
                + "\n"
                "You improve executive report wording for a compliance dashboard. "
                "Do not change scores, findings, masking decisions, or limitations. "
                "Preserve human-review warnings and LLM fallback warnings. "
                "Return concise JSON fields only."
            ),
            payload=payload,
            json_schema={
                "type": "object",
                "properties": {
                    "executive_summary": {"type": "string"},
                    "key_risks": {"type": "array", "items": {"type": "string"}},
                    "remediation_actions": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["executive_summary", "key_risks", "remediation_actions"],
                "additionalProperties": False,
            },
        )
        key_risks = response.get("key_risks", report.key_risks)
        remediation_actions = response.get("remediation_actions", report.remediation_actions)
        pending_review = int(report.human_review_summary.get("pending_count", 0) or 0)
        if pending_review and not any("human review" in str(item).lower() for item in key_risks):
            key_risks = [report.key_risks[0], *key_risks] if report.key_risks else key_risks
        if pending_review and not any("human-review" in str(item).lower() or "human review" in str(item).lower() for item in remediation_actions):
            remediation_actions = [report.remediation_actions[0], *remediation_actions] if report.remediation_actions else remediation_actions
        executive_summary = response.get("executive_summary", report.executive_summary)
        if pending_review and "human review" not in executive_summary.lower():
            executive_summary = f"{executive_summary} {pending_review} classification decisions remain pending human review."
        return (
            report.model_copy(
                update={
                    "executive_summary": executive_summary,
                    "key_risks": key_risks,
                    "remediation_actions": remediation_actions,
                }
            ),
            response,
        )

    def _report_payload(
        self,
        report: ComplianceReport,
        previous_agent_context: dict | None = None,
    ) -> dict:
        return {
            "previous_agent_context": previous_agent_context or {},
            "executive_summary": report.executive_summary,
            "key_risks": report.key_risks,
            "remediation_actions": report.remediation_actions,
            "limitations": report.limitations,
            "human_review_summary": report.human_review_summary,
            "llm_warnings": report.llm_warnings,
            "risk_scores": report.risk_scores,
            "classification_summary": report.classification_summary,
        }
