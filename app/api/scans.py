from __future__ import annotations

import csv
import io
import json
from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import PlainTextResponse, Response

from app.schemas.classification import ClassificationCategory
from app.schemas.common import Sensitivity
from app.schemas.debug import DebugRecord, PrivacyMode
from app.schemas.debug import ReviewStatus
from app.schemas.scan import HumanCorrectionRequest, ReplayRequest, ReviewResolutionRequest, ScanRequest
from app.services.llm_client import LLMClient, LLMConfig
from app.services.replay_service import ReplayService
from app.services.scan_store import scan_store
from app.workflows.graph import ComplianceWorkflow


router = APIRouter(prefix="/scans", tags=["scans"])
workflow = ComplianceWorkflow()
replay_service = ReplayService(workflow)


@router.get("")
def list_scans() -> dict:
    states = scan_store.list()
    return {
        "scans": [
            {
                "scan_id": state.scan_id,
                "scan_label": state.scan_label or _short_scan_id(state.scan_id),
                "status": _scan_status(state),
                "current_step": _current_step(state),
                "progress": _progress(state),
                "database": state.scan_config.get("database"),
                "purpose": state.purpose,
                "policy": state.policy_source.get("policy_id"),
                "llm_model": state.scan_config.get("llm_model"),
                "overall_score": state.risk_scores.overall_score if state.risk_scores else None,
                "findings": len(state.compliance_results),
                "started_at": _started_at(state),
                "ended_at": _ended_at(state),
            }
            for state in states
        ],
        "latest_scan_id": states[0].scan_id if states else None,
    }


@router.post("")
def start_scan(request: ScanRequest, background_tasks: BackgroundTasks) -> dict:
    try:
        _validate_required_ai_agents(request)
        state = workflow.initialize(request)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    state.scan_label = scan_store.next_scan_label()
    scan_store.save(state)
    background_tasks.add_task(_run_scan_background, state.scan_id)
    return {
        "scan_id": state.scan_id,
        "scan_label": state.scan_label,
        "status": "running",
        "errors": state.errors,
        "current_step": _current_step(state),
    }


@router.get("/{scan_id}/status")
def get_scan_status(scan_id: str) -> dict:
    state = _get_state(scan_id)
    return {
        "scan_id": state.scan_id,
        "scan_label": state.scan_label or _short_scan_id(state.scan_id),
        "current_step": _current_step(state),
        "agent_service_statuses": _timeline_events(state),
        "progress": _progress(state),
        "validation_status": "failed" if state.errors else "passed",
        "status": _scan_status(state),
        "privacy_mode": state.privacy_mode.value,
        "llm_model": state.scan_config.get("llm_model"),
        "pending_review_items": len([item for item in state.pending_review_items if item.status == ReviewStatus.PENDING]),
        "warnings": _warnings(state),
        "errors": state.errors,
    }


@router.get("/{scan_id}/findings")
def get_findings(scan_id: str) -> dict:
    state = _get_state(scan_id)
    return {
        "findings": [result.model_dump(mode="json") for result in state.classification_results],
        "compliance_findings": [
            finding.model_dump(mode="json") for finding in state.compliance_results
        ],
    }


@router.get("/{scan_id}/report")
def get_report(scan_id: str) -> dict:
    state = _get_state(scan_id)
    if state.report is None:
        raise HTTPException(status_code=404, detail="Report not available")
    return state.report.model_dump(mode="json")


@router.get("/{scan_id}/report/export")
def export_report(scan_id: str, format: str = "markdown") -> Response:
    state = _get_state(scan_id)
    if state.report is None:
        raise HTTPException(status_code=404, detail="Report not available")
    if format == "json":
        return Response(
            content=state.report.model_dump_json(),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{scan_id}-report.json"'},
        )
    if format != "markdown":
        raise HTTPException(status_code=400, detail="format must be markdown or json")
    return PlainTextResponse(
        content=state.report.markdown,
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="{scan_id}-report.md"'},
    )


@router.get("/{scan_id}/masking-plan")
def get_masking_plan(scan_id: str) -> dict:
    state = _get_state(scan_id)
    return {
        "masking_plan": [item.model_dump(mode="json") for item in state.masking_plan],
        "masking_preview": [item.model_dump(mode="json") for item in state.masking_preview],
    }


@router.get("/{scan_id}/masking-plan/export")
def export_masking_plan(scan_id: str, format: str = "json") -> Response:
    state = _get_state(scan_id)
    rows = [item.model_dump(mode="json") for item in state.masking_plan]
    if format == "json":
        return Response(
            content=json.dumps({"masking_plan": rows}),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{scan_id}-masking-plan.json"'},
        )
    if format != "csv":
        raise HTTPException(status_code=400, detail="format must be json or csv")
    output = io.StringIO()
    fieldnames = [
        "table",
        "column",
        "action",
        "method",
        "reason",
        "example_before",
        "example_after",
        "modifies_original_database",
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    return PlainTextResponse(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{scan_id}-masking-plan.csv"'},
    )


@router.get("/{scan_id}/debug")
def get_debug(scan_id: str) -> dict:
    state = _get_state(scan_id)
    return {"debug_records": [_debug_record(record) for record in state.debug_records]}


@router.get("/{scan_id}/branch-decisions")
def get_branch_decisions(scan_id: str) -> dict:
    state = _get_state(scan_id)
    return {"branch_decisions": [item.model_dump(mode="json") for item in state.branch_decisions]}


@router.get("/{scan_id}/tool-calls")
def get_tool_calls(scan_id: str) -> dict:
    state = _get_state(scan_id)
    return {"tool_calls": [item.model_dump(mode="json") for item in state.tool_call_records]}


@router.get("/{scan_id}/review-items")
def get_review_items(scan_id: str) -> dict:
    state = _get_state(scan_id)
    return {"review_items": [item.model_dump(mode="json") for item in state.pending_review_items]}


@router.post("/{scan_id}/review-items/{review_id}")
def resolve_review_item(scan_id: str, review_id: str, request: ReviewResolutionRequest) -> dict:
    state = _get_state(scan_id)
    item = next((candidate for candidate in state.pending_review_items if candidate.review_id == review_id), None)
    if item is None:
        raise HTTPException(status_code=404, detail=f"Review item not found: {review_id}")
    try:
        item.status = ReviewStatus(request.status)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid review status: {request.status}") from exc
    item.correction = request.correction
    item.reviewer = request.reviewer
    item.resolved_at = datetime.now(timezone.utc)
    _apply_review_resolution_to_classification(state, item)
    scan_store.save(state)
    return {"saved": True, "review_item": item.model_dump(mode="json")}


@router.post("/{scan_id}/resume")
def resume_scan(scan_id: str, background_tasks: BackgroundTasks) -> dict:
    state = _get_state(scan_id)
    unresolved = [item for item in state.pending_review_items if item.status == ReviewStatus.PENDING]
    if unresolved:
        raise HTTPException(status_code=400, detail=f"{len(unresolved)} review items are still pending")
    state.status = "running"
    scan_store.save(state)
    background_tasks.add_task(_run_scan_background, state.scan_id)
    return {"scan_id": state.scan_id, "status": "running", "current_step": _current_step(state)}


@router.get("/{scan_id}/corrections")
def get_corrections(scan_id: str) -> dict:
    state = _get_state(scan_id)
    return {"human_corrections": state.human_corrections}


@router.post("/{scan_id}/corrections")
def add_correction(scan_id: str, request: HumanCorrectionRequest) -> dict:
    state = _get_state(scan_id)
    known = {result.identifier for result in state.classification_results}
    identifier = f"{request.table}.{request.column}"
    if identifier not in known:
        raise HTTPException(status_code=400, detail=f"Unknown classified column: {identifier}")
    correction = {
        "table": request.table,
        "column": request.column,
        "corrected_category": request.corrected_category,
        "corrected_personal_data": request.corrected_personal_data,
        "note": request.note,
        "reviewer": request.reviewer,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    state.human_corrections.append(correction)
    state.debug_records.append(
        DebugRecord(
            scan_id=state.scan_id,
            agent_name="Human Correction",
            prompt_version="human_correction_v1.0",
            model="human",
            input_summary={"identifier": identifier},
            output=correction,
            validation_status="passed",
        )
    )
    scan_store.save(state)
    return {"saved": True, "correction": correction}


@router.post("/{scan_id}/replay")
def replay_scan(scan_id: str, request: ReplayRequest) -> dict:
    state = _get_state(scan_id)
    before = _comparison_snapshot(state)
    replay_runner = ReplayService(_workflow_for_state(state))
    try:
        replayed = replay_runner.replay(state, request)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    comparison = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "from_step": request.from_step,
        "prompt_version": request.prompt_version,
        "before": before,
        "after": _comparison_snapshot(replayed),
    }
    replayed.replay_comparisons.append(comparison)
    scan_store.save(replayed)
    return {
        "scan_id": replayed.scan_id,
        "status": _scan_status(replayed),
        "current_step": _current_step(replayed),
        "comparison": comparison,
    }


@router.get("/{scan_id}/comparisons")
def get_comparisons(scan_id: str) -> dict:
    state = _get_state(scan_id)
    return {"replay_comparisons": state.replay_comparisons}


def _run_scan_background(scan_id: str) -> None:
    state = scan_store.get(scan_id)
    final_state = _workflow_for_state(state).run(state, on_update=scan_store.save)
    scan_store.save(final_state)


def _workflow_for_state(state) -> ComplianceWorkflow:
    config = LLMConfig.from_env()
    llm_model = state.scan_config.get("llm_model")
    if state.privacy_mode.value == "local_only" or llm_model in {None, ""}:
        config = replace(config, enabled=False)
    elif llm_model:
        config = replace(config, model=str(llm_model))
    return ComplianceWorkflow(llm_client=LLMClient(config))


def _validate_required_ai_agents(request: ScanRequest) -> None:
    if not request.require_ai_agents:
        return
    if request.privacy_mode == PrivacyMode.LOCAL_ONLY:
        raise ValueError(
            "Required AI-agent mode cannot run with privacy_mode=local_only. "
            "Choose External LLM Limited or External LLM Redacted, or disable require_ai_agents for internal tests."
        )
    if request.llm_model in {None, ""}:
        raise ValueError("Required AI-agent mode needs an LLM model selection.")
    config = LLMConfig.from_env()
    if request.llm_model:
        config = replace(config, model=request.llm_model)
    client = LLMClient(config)
    if not client.available:
        raise ValueError(
            "Required AI-agent mode is unavailable because the LLM provider is not configured. "
            "Set PDDB_LLM_ENABLED=true and a valid API key, then retry the scan."
        )


def _apply_review_resolution_to_classification(state, item) -> None:
    if not item.table or not item.column:
        return
    result = next(
        (
            candidate
            for candidate in state.classification_results
            if candidate.table == item.table and candidate.column == item.column
        ),
        None,
    )
    if result is None:
        return
    update = {"requires_human_review": False}
    if item.status == ReviewStatus.CORRECTED and item.correction:
        if item.correction.get("category"):
            update["category"] = ClassificationCategory(item.correction["category"])
        if item.correction.get("personal_data") is not None:
            update["personal_data"] = bool(item.correction["personal_data"])
        if item.correction.get("sensitivity"):
            update["sensitivity"] = Sensitivity(item.correction["sensitivity"])
        update["confidence"] = float(item.correction.get("confidence", 0.99))
        note = item.correction.get("note") or "Classification corrected during human review."
        update["reason"] = f"{result.reason} Human review: {note}"
    for index, candidate in enumerate(state.classification_results):
        if candidate.identifier == result.identifier:
            state.classification_results[index] = candidate.model_copy(update=update)
            break


def _get_state(scan_id: str):
    try:
        return scan_store.get(scan_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _progress(state) -> float:
    if not state.agent_timeline:
        return 0.0
    completed = sum(1 for event in state.agent_timeline if event.status in {"completed", "skipped"})
    return completed / len(state.agent_timeline)


def _scan_status(state) -> str:
    if getattr(state, "status", None) in {"completed", "failed", "waiting_review"}:
        return state.status
    if state.errors:
        return "failed"
    if _progress(state) >= 1:
        return "completed"
    return "running"


def _current_step(state) -> str:
    for event in state.agent_timeline:
        if event.status == "running":
            return event.name
    failed = next((event.name for event in state.agent_timeline if event.status == "failed"), None)
    if failed:
        return failed
    pending = next((event.name for event in state.agent_timeline if event.status == "pending"), None)
    return pending or "complete"


def _started_at(state) -> str | None:
    starts = [event.start_time for event in state.agent_timeline if event.start_time]
    return min(starts).isoformat() if starts else None


def _ended_at(state) -> str | None:
    ends = [event.end_time for event in state.agent_timeline if event.end_time]
    return max(ends).isoformat() if ends else None


def _comparison_snapshot(state) -> dict:
    classifications = {
        result.identifier: {
            "category": result.category.value,
            "confidence": result.confidence,
            "requires_human_review": result.requires_human_review,
        }
        for result in state.classification_results
    }
    return {
        "classification_counts": dict(
            Counter(result.category.value for result in state.classification_results)
        ),
        "classifications": classifications,
        "findings": len(state.compliance_results),
        "overall_score": state.risk_scores.overall_score if state.risk_scores else None,
        "masking_actions": {
            f"{item.table}.{item.column}": item.action.value for item in state.masking_plan
        },
        "report_summary": state.report.executive_summary if state.report else None,
    }


def _warnings(state) -> list[str]:
    return [
        _display_warning(warning, event.validation_result)
        for event in state.agent_timeline
        for warning in event.warnings
    ]


def _timeline_events(state) -> list[dict]:
    events = []
    for event in state.agent_timeline:
        payload = event.model_dump(mode="json")
        payload["warnings"] = [
            _display_warning(warning, event.validation_result)
            for warning in event.warnings
        ]
        events.append(payload)
    return events


def _debug_record(record: DebugRecord) -> dict:
    payload = record.model_dump(mode="json")
    metrics = payload.get("metrics") or {}
    if payload.get("agent_name") == "Policy Rule Engineering Agent":
        deadline = _deadline_from_error(payload.get("error") or metrics.get("error"))
        if deadline is not None:
            metrics["llm_deadline_seconds"] = deadline
            payload["metrics"] = metrics
    return payload


def _deadline_from_error(error: str | None) -> int | None:
    if not error:
        return None
    marker = "LLM request exceeded "
    text = str(error)
    if marker not in text or "s hard deadline" not in text:
        return None
    after = text.split(marker, 1)[1].split("s hard deadline", 1)[0]
    try:
        return int(after)
    except ValueError:
        return None


def _display_warning(warning: str, validation_result: str, limit: int = 220) -> str:
    compact = " ".join(str(warning).split())
    lower = compact.lower()
    if validation_result == "passed" and "validation errors for policyrulepack" in lower:
        return "LLM output was rejected; validated fallback output was used."
    if validation_result == "passed" and "validation error for policyrulepack" in lower:
        return "LLM output was rejected; validated fallback output was used."
    if len(compact) <= limit:
        return compact
    return f"{compact[: limit - 1].rstrip()}..."


def _short_scan_id(scan_id: str) -> str:
    return scan_id[:8]
