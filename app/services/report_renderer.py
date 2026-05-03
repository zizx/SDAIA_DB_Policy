from __future__ import annotations

from collections import Counter

from app.schemas.classification import ClassificationResult
from app.schemas.compliance import ComplianceFinding, RiskScores
from app.schemas.debug import ReviewItem, ReviewStatus, TimelineEvent
from app.schemas.masking import MaskingPlanItem
from app.schemas.policy import PolicyRulePack
from app.schemas.report import ComplianceReport


class ReportRenderer:
    def render(
        self,
        policy: PolicyRulePack,
        purpose: str,
        timeline: list[TimelineEvent],
        classifications: list[ClassificationResult],
        findings: list[ComplianceFinding],
        scores: RiskScores,
        masking_plan: list[MaskingPlanItem],
        review_items: list[ReviewItem] | None = None,
    ) -> ComplianceReport:
        summary = Counter(result.category.value for result in classifications)
        pending_review_items = [
            item for item in (review_items or []) if item.status == ReviewStatus.PENDING
        ]
        review_required = [
            result
            for result in classifications
            if result.requires_human_review or result.category.value == "unknown"
        ]
        review_count = len(pending_review_items) if review_items is not None else len(review_required)
        review_category_counts = (
            Counter(str(item.proposed_output.get("category", "unknown")) for item in pending_review_items)
            if review_items is not None
            else Counter(result.category.value for result in review_required)
        )
        review_examples = (
            [
                {
                    "table": item.table,
                    "column": item.column,
                    "category": item.proposed_output.get("category", "unknown"),
                    "confidence": item.proposed_output.get("confidence"),
                    "reason": item.reason,
                }
                for item in pending_review_items[:10]
            ]
            if review_items is not None
            else [
                {
                    "table": result.table,
                    "column": result.column,
                    "category": result.category.value,
                    "confidence": result.confidence,
                    "reason": result.reason,
                }
                for result in review_required[:10]
            ]
        )
        review_summary = {
            "pending_count": review_count,
            "category_counts": dict(review_category_counts),
            "examples": review_examples,
        }
        llm_warnings = [
            warning
            for event in timeline
            for warning in event.warnings
        ]
        score_explanation = self._score_explanation(scores)
        key_risks = [
            f"{finding.table}.{finding.column}: {finding.reason}"
            for finding in findings
            if finding.status == "needs_remediation"
        ][:10]
        if review_count:
            key_risks.insert(
                0,
                f"{review_count} {self._plural(review_count, 'column', 'columns')} require human review before the assessment should be treated as final.",
            )
        remediation_actions = list(
            dict.fromkeys(finding.recommendation for finding in findings)
        )[:10]
        if review_count:
            remediation_actions.insert(
                0,
                "Resolve pending human-review classification items, then resume or replay scoring before delivery.",
            )
        limitations = [
            "Encryption at rest cannot be verified from database schema and samples.",
            "Retention rules require operational metadata not available in column samples.",
            "Masking preview is illustrative and does not modify the original database.",
        ]
        if review_count:
            limitations.append(
                f"{review_count} classification {self._plural(review_count, 'decision', 'decisions')} require human review; risk scores may change after review."
            )
        if llm_warnings:
            limitations.append(
                "One or more LLM calls used fallback behavior; review the Agent Trace before relying on the report."
            )
        display_purpose = purpose.replace("_", " ")
        executive_summary = (
            f"{policy.policy_name} scan for {display_purpose} produced an overall score of "
            f"{scores.overall_score}/100 with {len(findings)} compliance findings."
        )
        if review_count:
            executive_summary += (
                f" {review_count} classification {self._plural(review_count, 'decision is', 'decisions are')} "
                "pending human review."
            )
        markdown = self._markdown(
            executive_summary,
            policy,
            purpose,
            summary,
            findings,
            scores,
            score_explanation,
            review_summary,
            llm_warnings,
            key_risks,
            remediation_actions,
            limitations,
        )
        return ComplianceReport(
            executive_summary=executive_summary,
            active_policy_pack=f"{policy.policy_name} {policy.policy_version}",
            processing_purpose=purpose,
            agent_timeline=[event.model_dump(mode="json") for event in timeline],
            database_overview={
                "classified_columns": len(classifications),
                "profiled_columns": len(classifications),
                "findings": len(findings),
                "human_review_required": review_count,
            },
            classification_summary=dict(summary),
            compliance_findings=[finding.model_dump(mode="json") for finding in findings],
            risk_scores=scores.model_dump(mode="json"),
            score_explanation=score_explanation,
            human_review_summary=review_summary,
            llm_warnings=llm_warnings,
            key_risks=key_risks,
            remediation_actions=remediation_actions,
            masking_plan=[item.model_dump(mode="json") for item in masking_plan],
            limitations=limitations,
            markdown=markdown,
        )

    def _plural(self, count: int, singular: str, plural: str) -> str:
        return singular if count == 1 else plural

    def _markdown(
        self,
        executive_summary: str,
        policy: PolicyRulePack,
        purpose: str,
        summary: Counter[str],
        findings: list[ComplianceFinding],
        scores: RiskScores,
        score_explanation: dict[str, str],
        review_summary: dict[str, object],
        llm_warnings: list[str],
        key_risks: list[str],
        remediation_actions: list[str],
        limitations: list[str],
    ) -> str:
        lines = [
            "# Compliance Report",
            "",
            f"**Policy:** {policy.policy_name} {policy.policy_version}",
            f"**Purpose:** {purpose}",
            f"**Overall score:** {scores.overall_score}/100",
            "",
            "## Executive Summary",
            executive_summary,
            "",
            "## Classification Summary",
        ]
        lines.extend(f"- {category}: {count}" for category, count in sorted(summary.items()))
        lines.extend(["", "## Human Review"])
        pending_count = int(review_summary.get("pending_count", 0) or 0)
        if pending_count:
            lines.append(
                f"- {pending_count} classification {self._plural(pending_count, 'decision requires', 'decisions require')} human review before the score should be treated as final."
            )
            category_counts = review_summary.get("category_counts", {})
            if isinstance(category_counts, dict) and category_counts:
                lines.append(
                    "- Review categories: "
                    + ", ".join(f"{category}: {count}" for category, count in sorted(category_counts.items()))
                )
            examples = review_summary.get("examples", [])
            if isinstance(examples, list) and examples:
                lines.append("- Example review items:")
                for item in examples[:5]:
                    if not isinstance(item, dict):
                        continue
                    lines.append(
                        f"  - {item.get('table')}.{item.get('column')}: "
                        f"{item.get('category')} at confidence {item.get('confidence')}"
                    )
        else:
            lines.append("- No pending human-review classification items.")
        lines.extend(["", "## Score Calculation"])
        if score_explanation:
            preferred_keys = ["overall", "column_score_method", "classification_summary", "principle_score_method"]
            for key in preferred_keys:
                if key in score_explanation:
                    lines.append(f"- {score_explanation[key]}")
            for key, value in score_explanation.items():
                if key not in preferred_keys:
                    lines.append(f"- {key}: {value}")
        else:
            lines.append("- Score explanation was not available.")
        if llm_warnings:
            lines.extend(["", "## LLM Warnings"])
            lines.extend(f"- {warning}" for warning in llm_warnings)
        lines.extend(["", "## Key Risks"])
        lines.extend(f"- {risk}" for risk in key_risks or ["No key risks identified."])
        lines.extend(["", "## Recommendations"])
        lines.extend(f"- {action}" for action in remediation_actions or ["No action required."])
        lines.extend(["", "## Limitations"])
        lines.extend(f"- {limitation}" for limitation in limitations)
        lines.extend(["", "## Findings"])
        for finding in findings[:25]:
            lines.append(
                f"- {finding.table}.{finding.column} [{finding.principle}] "
                f"{finding.status}: {finding.reason}"
            )
        return "\n".join(lines)

    def _score_explanation(self, scores: RiskScores) -> dict[str, str]:
        explanations = dict(scores.explanations)
        if "overall" not in explanations:
            explanations["overall"] = (
                f"Overall score is {scores.overall_score}/100 based on column-level risk "
                "and principle-level finding impacts."
            )
        return explanations
