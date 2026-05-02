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
from app.services.llm_client import LLMClient, LLMUnavailable
from app.services.prompt_loader import load_prompt, prompt_metadata


PROMPT_VERSION = "compliance_scoring_agent_v1.0"


class ComplianceRiskScoringAgent:
    def __init__(self, llm_client: LLMClient | None = None) -> None:
        self.llm_client = llm_client or LLMClient()

    def run(
        self,
        scan_id: str,
        classifications: list[ClassificationResult],
        policy: PolicyRulePack,
        purpose: str,
    ) -> tuple[list[ComplianceFinding], RiskScores, DebugRecord]:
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
        overall_score = (
            round(sum(column_scores.values()) / len(column_scores)) if column_scores else 100
        )
        if principle_scores:
            overall_score = round((overall_score + sum(principle_scores.values()) / len(principle_scores)) / 2)
        explanations = {
            "overall": "Score combines column-level personal-data risk with principle-level findings.",
            **{
                principle: f"{principle} score reflects associated finding impacts."
                for principle in principle_scores
            },
        }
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
        prompt_text = load_prompt(PROMPT_VERSION) or ""
        if self.llm_client.available and findings:
            try:
                llm_attempted = True
                timer = start_timer()
                scores = self._enhance_explanations(
                    classifications,
                    findings,
                    scores,
                    policy,
                    purpose,
                    prompt_text,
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
                "llm_error": llm_error,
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
                    "classification_categories": dict(Counter(result.category.value for result in classifications)),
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
    ) -> RiskScores:
        response = self.llm_client.request_json(
            name="risk_explanations",
            system=(
                (prompt_text if prompt_text is not None else (load_prompt(PROMPT_VERSION) or ""))
                + "\n"
                "You explain compliance risk scores for a database privacy assessment. "
                "Do not change numeric scores. Return concise JSON explanations only."
            ),
            payload={
                "policy": policy.policy_name,
                "purpose": purpose,
                "overall_score": scores.overall_score,
                "principle_scores": scores.principle_scores,
                "classification_summary": Counter(result.category.value for result in classifications),
                "finding_samples": [finding.model_dump(mode="json") for finding in findings[:12]],
            },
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
        explanations.update(response.get("explanations", {}))
        return scores.model_copy(update={"explanations": explanations})
