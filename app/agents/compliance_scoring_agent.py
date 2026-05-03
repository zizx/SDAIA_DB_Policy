from __future__ import annotations

from collections import Counter, defaultdict

from app.schemas.classification import ClassificationResult
from app.schemas.common import RiskLevel
from app.schemas.compliance import ComplianceFinding, RiskScores
from app.schemas.debug import DebugRecord
from app.schemas.policy import PolicyRulePack
from app.services.agent_trace import (
    assessment,
    elapsed_ms,
    llm_conversation,
    llm_metrics,
    start_timer,
)
from app.services.agent_context import classification_handoff, classification_summary, finding_handoff, policy_handoff
from app.services.llm_client import LLMClient, LLMUnavailable
from app.services.prompt_loader import load_prompt, prompt_metadata


PROMPT_VERSION = "compliance_scoring_agent_v2.0"


class ComplianceRiskScoringAgent:
    def __init__(self, llm_client: LLMClient | None = None) -> None:
        self.llm_client = llm_client or LLMClient()

    def run(
        self,
        scan_id: str,
        classifications: list[ClassificationResult],
        policy: PolicyRulePack,
        purpose: str,
        previous_agent_context: dict | None = None,
    ) -> tuple[list[ComplianceFinding], RiskScores, DebugRecord]:
        previous_agent_context = previous_agent_context or {}
        findings: list[ComplianceFinding] = []
        column_scores: dict[str, int] = {}
        risk_lookup = {
            (rule.category, rule.purpose): rule for rule in policy.risk_rules
        }
        principles = [principle.name for principle in policy.principles]

        for result in classifications:
            key = f"{result.table}.{result.column}"
            rule = risk_lookup.get((result.category.value, purpose))
            if not result.personal_data:
                column_scores[key] = 95
                findings.append(
                    ComplianceFinding(
                        principle="data_minimization",
                        table=result.table,
                        column=result.column,
                        status="pass",
                        risk_level=RiskLevel.LOW,
                        score_impact=0,
                        reason="Column is not classified as personal data.",
                        recommendation="Preserve unless a later business review says otherwise.",
                    )
                )
                continue

            impact = rule.score_impact if rule else 10
            risk_level = rule.risk_level if rule else RiskLevel.MEDIUM
            reason = rule.reason if rule else "Personal data needs purpose-specific review."
            status = "needs_remediation" if impact >= 18 else "needs_review"
            if result.requires_human_review:
                status = "needs_review"
            column_scores[key] = max(0, 100 - impact)
            findings.append(
                ComplianceFinding(
                    principle="data_minimization",
                    table=result.table,
                    column=result.column,
                    status=status,
                    risk_level=risk_level,
                    score_impact=impact,
                    reason=reason,
                    recommendation=self._recommendation(result.category.value, purpose),
                )
            )
            findings.append(
                ComplianceFinding(
                    principle="proper_storage",
                    table=result.table,
                    column=result.column,
                    status="not_assessable",
                    risk_level=risk_level,
                    score_impact=5,
                    reason="Storage controls cannot be verified from schema and sample values alone.",
                    recommendation="Verify encryption, access controls, logging, and retention policy evidence.",
                )
            )

        principle_scores = self._principle_scores(principles, findings)
        column_average = (
            sum(column_scores.values()) / len(column_scores) if column_scores else 100.0
        )
        principle_average = (
            sum(principle_scores.values()) / len(principle_scores)
            if principle_scores
            else 100.0
        )
        overall_score = round(column_average)
        if principle_scores:
            overall_score = round((column_average + principle_average) / 2)
        explanations = self._score_explanations(
            classifications=classifications,
            findings=findings,
            column_average=column_average,
            principle_average=principle_average,
            principle_scores=principle_scores,
            overall_score=overall_score,
            column_count=len(column_scores),
        )
        scores = RiskScores(
            column_scores=column_scores,
            principle_scores=principle_scores,
            overall_score=max(0, min(100, overall_score)),
            explanations=explanations,
        )
        fallback_used = False
        llm_error = None
        llm_attempted = False
        llm_elapsed_ms = None
        llm_response: dict | None = None
        prompt_text = load_prompt(PROMPT_VERSION) or ""
        if self.llm_client.available and findings:
            try:
                llm_attempted = True
                timer = start_timer()
                scores, llm_response = self._enhance_explanations(
                    classifications,
                    findings,
                    scores,
                    policy,
                    purpose,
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
            agent_name="Compliance & Risk Scoring Agent",
            prompt_version=PROMPT_VERSION,
            model=self.llm_client.config.model if self.llm_client.available else "deterministic-risk-scorer-v1",
            input_summary={
                "classifications": len(classifications),
                "purpose": purpose,
                "llm_available": self.llm_client.available,
                **prompt_metadata(PROMPT_VERSION),
            },
            output={
                "findings": len(findings),
                "overall_score": scores.overall_score,
                "llm_payload_preview": self._scoring_payload(
                    classifications,
                    findings,
                    scores,
                    policy,
                    purpose,
                    previous_agent_context,
                ),
                "llm_error": llm_error,
                "llm_response": llm_response,
            },
            conversation=llm_conversation(
                prompt_title="Risk scoring explanation prompt",
                prompt=prompt_text,
                payload_title="Scorecard context sent for explanation",
                payload_summary={
                    "purpose": purpose,
                    "overall_score": scores.overall_score,
                    "principle_scores": scores.principle_scores,
                    "finding_samples": min(len(findings), 12),
                    "policy_handoff": policy_handoff(policy),
                    "previous_agent_context": previous_agent_context,
                    "classification_categories": classification_summary(classifications),
                },
                outcome=(
                    "LLM explanations merged into scorecard."
                    if llm_attempted and not fallback_used
                    else "Deterministic score explanations used for final output."
                ),
                error=llm_error,
            ),
            metrics=llm_metrics(
                self.llm_client,
                attempted=llm_attempted,
                elapsed=llm_elapsed_ms,
                fallback_used=fallback_used,
                error=llm_error,
                submitted_items=min(len(findings), 12) if llm_attempted else 0,
                eligible_items=len(findings),
            ),
            product_assessment=assessment(
                attempted=llm_attempted,
                fallback_used=fallback_used,
                error=llm_error,
                deterministic_quality="Deterministic scoring applies purpose-specific policy rules and keeps numeric scores stable.",
            ),
            validation_status="passed",
            fallback_used=fallback_used,
            error=llm_error,
        )
        return findings, scores, debug

    def _principle_scores(
        self, principles: list[str], findings: list[ComplianceFinding]
    ) -> dict[str, int]:
        impacts: dict[str, list[int]] = defaultdict(list)
        for finding in findings:
            impacts[finding.principle].append(finding.score_impact)
        scores: dict[str, int] = {}
        for principle in principles:
            principle_impacts = impacts.get(principle, [])
            if not principle_impacts:
                scores[principle] = 85 if principle in {"purpose_limitation", "storage_limitation", "accountability"} else 100
            else:
                scores[principle] = max(0, 100 - round(sum(principle_impacts) / len(principle_impacts)))
        return scores

    def _score_explanations(
        self,
        classifications: list[ClassificationResult],
        findings: list[ComplianceFinding],
        column_average: float,
        principle_average: float,
        principle_scores: dict[str, int],
        overall_score: int,
        column_count: int,
    ) -> dict[str, str]:
        impacts: dict[str, list[int]] = defaultdict(list)
        for finding in findings:
            impacts[finding.principle].append(finding.score_impact)
        category_counts = Counter(result.category.value for result in classifications)
        personal_count = sum(1 for result in classifications if result.personal_data)
        non_personal_count = len(classifications) - personal_count
        explanations = {
            "overall": (
                f"Overall = round(({column_average:.1f} column average + "
                f"{principle_average:.1f} principle average) / 2) = {overall_score}/100."
            ),
            "column_score_method": (
                f"{column_count} column scores start at 100. Each personal-data column subtracts "
                "the active policy risk-rule impact for the selected processing purpose; non-personal "
                "columns are scored at 95 because they still require business confirmation."
            ),
            "principle_score_method": (
                "Each principle score is 100 minus the average score impact of findings mapped to "
                "that principle. Principles without direct schema evidence use a conservative "
                "evidence-gap score where configured."
            ),
            "classification_summary": (
                f"{personal_count} personal-data columns and {non_personal_count} non-personal/business/unknown "
                f"columns were classified out of {len(classifications)} profiled columns. Category counts: "
                + ", ".join(f"{category}={count}" for category, count in sorted(category_counts.items()))
                + "."
            ),
        }
        for principle, score in principle_scores.items():
            principle_impacts = impacts.get(principle, [])
            if principle_impacts:
                average_impact = sum(principle_impacts) / len(principle_impacts)
                explanations[principle] = (
                    f"{principle}: {len(principle_impacts)} findings, average impact "
                    f"{average_impact:.1f}; score = 100 - round({average_impact:.1f}) = {score}/100."
                )
            else:
                explanations[principle] = (
                    f"{principle}: no direct schema/sample finding was available, so the score is "
                    f"{score}/100 to reflect remaining evidence gaps."
                )
        return explanations

    def _recommendation(self, category: str, purpose: str) -> str:
        if purpose == "development_testing":
            return f"Mask or replace {category} before use in development/testing."
        return f"Confirm {category} is necessary for {purpose} and document the lawful purpose."

    def _enhance_explanations(
        self,
        classifications: list[ClassificationResult],
        findings: list[ComplianceFinding],
        scores: RiskScores,
        policy: PolicyRulePack,
        purpose: str,
        prompt_text: str | None = None,
        previous_agent_context: dict | None = None,
    ) -> tuple[RiskScores, dict]:
        payload = self._scoring_payload(
            classifications,
            findings,
            scores,
            policy,
            purpose,
            previous_agent_context or {},
        )
        response = self.llm_client.request_json(
            name="risk_explanations",
            system=(
                (prompt_text if prompt_text is not None else (load_prompt(PROMPT_VERSION) or ""))
                + "\n"
                "You explain compliance risk scores for a database privacy assessment. "
                "Do not change numeric scores. Return concise JSON explanations only."
            ),
            payload=payload,
            json_schema={
                "type": "object",
                "properties": {
                    "explanations": {
                        "type": "object",
                        "additionalProperties": {"type": "string"},
                    }
                },
                "required": ["explanations"],
                "additionalProperties": False,
            },
        )
        explanations = dict(scores.explanations)
        locked_keys = {"overall", "column_score_method", "principle_score_method", "classification_summary"}
        for key, value in response.get("explanations", {}).items():
            if key not in locked_keys:
                explanations[key] = value
        for key in locked_keys:
            explanations[key] = scores.explanations[key]
        return scores.model_copy(update={"explanations": explanations}), response

    def _scoring_payload(
        self,
        classifications: list[ClassificationResult],
        findings: list[ComplianceFinding],
        scores: RiskScores,
        policy: PolicyRulePack,
        purpose: str,
        previous_agent_context: dict | None = None,
    ) -> dict:
        return {
            "previous_agent_context": previous_agent_context or {},
            "policy_handoff": policy_handoff(policy),
            "purpose": purpose,
            "overall_score": scores.overall_score,
            "principle_scores": scores.principle_scores,
            "score_explanations": scores.explanations,
            "classification_summary": classification_summary(classifications),
            "classification_samples": classification_handoff(classifications, limit=24),
            "finding_samples": finding_handoff(findings, limit=12),
        }
