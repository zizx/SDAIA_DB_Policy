from __future__ import annotations

from app.schemas.classification import ClassificationResult
from app.schemas.column_profile import ColumnProfile
from app.schemas.compliance import ComplianceFinding, RiskScores
from app.schemas.debug import DebugRecord, TimelineEvent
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


PROMPT_VERSION = "remediation_reporting_agent_v1.0"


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
    ) -> tuple[list[MaskingPlanItem], list[MaskingPlanItem], ComplianceReport, DebugRecord]:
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
        )
        fallback_used = False
        llm_error = None
        llm_attempted = False
        llm_elapsed_ms = None
        prompt_text = load_prompt(PROMPT_VERSION) or ""
        if self.llm_client.available:
            try:
                llm_attempted = True
                timer = start_timer()
                report = self._enhance_report(report, prompt_text)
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
                "llm_error": llm_error,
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
                deterministic_quality="Deterministic reporting keeps scores, findings, masking actions, and limitations traceable to prior agents.",
            ),
            validation_status="passed",
            fallback_used=fallback_used,
            error=llm_error,
        )
        return masking_plan, masking_preview, report, debug

    def _enhance_report(self, report: ComplianceReport, prompt_text: str | None = None) -> ComplianceReport:
        response = self.llm_client.request_json(
            name="report_wording",
            system=(
                (prompt_text if prompt_text is not None else (load_prompt(PROMPT_VERSION) or ""))
                + "\n"
                "You improve executive report wording for a compliance dashboard. "
                "Do not change scores, findings, masking actions, or limitations. "
                "Return concise JSON fields only."
            ),
            payload={
                "executive_summary": report.executive_summary,
                "key_risks": report.key_risks,
                "remediation_actions": report.remediation_actions,
                "limitations": report.limitations,
            },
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
        return report.model_copy(
            update={
                "executive_summary": response.get("executive_summary", report.executive_summary),
                "key_risks": response.get("key_risks", report.key_risks),
                "remediation_actions": response.get(
                    "remediation_actions", report.remediation_actions
                ),
            }
        )
