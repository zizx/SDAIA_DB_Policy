from __future__ import annotations

from collections import Counter

from app.schemas.classification import ClassificationResult
from app.schemas.compliance import ComplianceFinding, RiskScores
from app.schemas.debug import TimelineEvent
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
    ) -> ComplianceReport:
        summary = Counter(result.category.value for result in classifications)
        key_risks = [
            f"{finding.table}.{finding.column}: {finding.reason}"
            for finding in findings
            if finding.status == "needs_remediation"
        ][:10]
        remediation_actions = list(
            dict.fromkeys(finding.recommendation for finding in findings)
        )[:10]
        limitations = [
            "Encryption at rest cannot be verified from database schema and samples.",
            "Retention rules require operational metadata not available in column samples.",
            "Masking preview is illustrative and does not modify the original database.",
        ]
        display_purpose = purpose.replace("_", " ")
        executive_summary = (
            f"{policy.policy_name} scan for {display_purpose} produced an overall score of "
            f"{scores.overall_score}/100 with {len(findings)} compliance findings."
        )
        markdown = self._markdown(
            executive_summary,
            policy,
            purpose,
            summary,
            findings,
            scores,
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
                "findings": len(findings),
            },
            classification_summary=dict(summary),
            compliance_findings=[finding.model_dump(mode="json") for finding in findings],
            risk_scores=scores.model_dump(mode="json"),
            key_risks=key_risks,
            remediation_actions=remediation_actions,
            masking_plan=[item.model_dump(mode="json") for item in masking_plan],
            limitations=limitations,
            markdown=markdown,
        )

    def _markdown(
        self,
        executive_summary: str,
        policy: PolicyRulePack,
        purpose: str,
        summary: Counter[str],
        findings: list[ComplianceFinding],
        scores: RiskScores,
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
