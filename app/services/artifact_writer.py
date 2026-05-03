from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.schemas.debug import AgentTraceArtifact
from app.schemas.scan import ScanState


class RunArtifactWriter:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or Path(".data") / "runs"

    def write_all(self, state: ScanState) -> None:
        run_dir = self._run_dir(state.scan_id)
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "agent_traces").mkdir(exist_ok=True)
        (run_dir / "exports").mkdir(exist_ok=True)
        self._write_json(run_dir / "run_manifest.json", self._manifest(state))
        self._write_json(run_dir / "workflow_state_snapshot.json", state.model_dump(mode="json"))
        self._write_jsonl(run_dir / "tool_calls.jsonl", [item.model_dump(mode="json") for item in state.tool_call_records])
        self._write_jsonl(run_dir / "validation_events.jsonl", [item.model_dump(mode="json") for item in state.validation_events])
        self._write_jsonl(run_dir / "branch_decisions.jsonl", [item.model_dump(mode="json") for item in state.branch_decisions])
        self._write_json(run_dir / "agent_handoffs.json", state.agent_handoffs)
        self._write_json(run_dir / "human_review_items.json", [item.model_dump(mode="json") for item in state.pending_review_items])
        self._write_json(run_dir / "replay_comparisons.json", state.replay_comparisons)
        self._write_json(run_dir / "prompt_eval_summary.json", self._prompt_eval_summary(state))
        self._write_json(run_dir / "improvement_recommendations.json", self._improvement_recommendations(state))
        if state.report is not None:
            self._write_json(run_dir / "exports" / "report.json", state.report.model_dump(mode="json"))
            (run_dir / "exports" / "report.md").write_text(state.report.markdown, encoding="utf-8")
        if state.masking_plan:
            self._write_json(
                run_dir / "exports" / "masking-plan.json",
                {"masking_plan": [item.model_dump(mode="json") for item in state.masking_plan]},
            )
        state.agent_artifact_paths = {"run_dir": str(run_dir)}
        for index, record in enumerate(state.debug_records, start=1):
            filename = f"{index:02d}_{self._slug(record.agent_name)}.json"
            artifact = AgentTraceArtifact(
                scan_id=state.scan_id,
                agent_name=record.agent_name,
                agent_role=record.agent_name,
                prompt_version=record.prompt_version,
                model=record.model,
                input_summary=record.input_summary,
                tools_available=record.metrics.get("tools_available", []),
                tool_calls=[
                    item.model_dump(mode="json")
                    for item in state.tool_call_records
                    if item.agent_name == record.agent_name
                ],
                structured_output=record.output,
                validation_events=[
                    item.model_dump(mode="json")
                    for item in state.validation_events
                    if item.agent_name == record.agent_name
                ],
                branch_decision=next(
                    (
                        item.model_dump(mode="json")
                        for item in reversed(state.branch_decisions)
                        if item.from_node == record.agent_name
                    ),
                    {},
                ),
                retry_count=record.retry_count,
                fallback_used=record.fallback_used,
                human_review_created=any(
                    item.review_type in record.agent_name.lower().replace(" ", "_")
                    for item in state.pending_review_items
                ),
                privacy_notes=[f"privacy_mode={state.privacy_mode.value}"],
                latency_ms=record.metrics.get("llm_elapsed_ms"),
                error=record.error,
            )
            path = run_dir / "agent_traces" / filename
            self._write_json(path, artifact.model_dump(mode="json"))
            state.agent_artifact_paths[record.agent_name] = str(path)

    def _run_dir(self, scan_id: str) -> Path:
        return self.root / scan_id

    def _manifest(self, state: ScanState) -> dict[str, Any]:
        return {
            "scan_id": state.scan_id,
            "scan_label": state.scan_label,
            "database": state.scan_config.get("database"),
            "policy": state.policy_source.get("policy_id"),
            "purpose": state.purpose,
            "privacy_mode": state.privacy_mode.value,
            "prompt_versions": state.prompt_versions,
            "agents_enabled": [event.name for event in state.agent_timeline if event.kind == "agent"],
            "tools_enabled": sorted({record.tool_name for record in state.tool_call_records}),
            "handoffs_recorded": sorted(state.agent_handoffs),
            "status": state.status,
            "overall_score": state.risk_scores.overall_score if state.risk_scores else None,
            "artifact_version": "multi-agent-demo-v1",
        }

    def _prompt_eval_summary(self, state: ScanState) -> dict[str, Any]:
        return {
            "scan_id": state.scan_id,
            "main_task_alignment": {
                "northwind_connected": bool(state.column_profiles),
                "pdpl_policy_used": state.policy_source.get("policy_id") == "saudi_pdpl_default",
                "tables_and_columns_scanned": bool(state.column_profiles),
                "personal_data_classified": bool(state.classification_results),
                "compliance_principles_evaluated": bool(state.compliance_results),
                "report_generated": state.report is not None,
                "multi_agent_branches_visible": bool(state.branch_decisions),
            },
            "known_issues": state.errors,
            "prompt_improvement_candidates": [
                "Review low-confidence classifications and critic notes before changing prompts."
            ],
            "privacy_risks_observed": [
                "External LLM mode may send limited sample values."
                if state.privacy_mode.value == "external_llm_limited"
                else "Raw samples are restricted by privacy mode."
            ],
        }

    def _improvement_recommendations(self, state: ScanState) -> dict[str, Any]:
        recommendations = []
        if state.pending_review_items:
            recommendations.append(
                {
                    "priority": "high",
                    "area": "prompt",
                    "problem": "Some classifications required human review.",
                    "evidence": {"pending_review_items": len(state.pending_review_items)},
                    "recommended_change": "Tune classification prompt and policy signals for recurring low-confidence columns.",
                    "expected_effect": "Fewer unresolved classifications without weakening validation.",
                    "main_task_alignment_risk": "Low if expected Northwind regression cases remain protected.",
                }
            )
        if not recommendations:
            recommendations.append(
                {
                    "priority": "medium",
                    "area": "test",
                    "problem": "No blocking run issues were observed.",
                    "evidence": {"overall_score": state.risk_scores.overall_score if state.risk_scores else None},
                    "recommended_change": "Add captured LLM fixture tests for this run.",
                    "expected_effect": "Improves regression safety for prompt iteration.",
                    "main_task_alignment_risk": "None.",
                }
            )
        return {
            "scan_id": state.scan_id,
            "priority_ordered_recommendations": recommendations,
            "do_not_change": [
                "Keep Northwind Saudi PDPL compliance assessment as the main task.",
                "Keep LangGraph multi-agent branching visible in workflow output.",
            ],
        }

    def _write_json(self, path: Path, payload: Any) -> None:
        path.write_text(json.dumps(payload, indent=2, sort_keys=True, default=str), encoding="utf-8")

    def _write_jsonl(self, path: Path, rows: list[dict[str, Any]]) -> None:
        path.write_text(
            "".join(json.dumps(row, sort_keys=True, default=str) + "\n" for row in rows),
            encoding="utf-8",
        )

    def _slug(self, value: str) -> str:
        return "".join(ch.lower() if ch.isalnum() else "_" for ch in value).strip("_")


artifact_writer = RunArtifactWriter()
