# Software Requirements Specification

## Real Multi-AI Agent Policy-Aligned Compliance & Masking System

Version: 1.0  
Date: 2026-05-02  
Status: Proposed replacement SRS for the multi-agent implementation phase

## 1. Purpose

This SRS defines the next version of the PDDB Compliance MVP as a real multi-AI-agent system. The system shall use LangGraph as the control plane for specialized AI agents that reason over bounded database evidence, call safe deterministic tools, validate and critique each other, retry failed outputs, escalate uncertain results to human review, and generate policy-aligned compliance, risk, remediation, masking, and reporting outputs.

The system is still a compliance and privacy engineering tool, so deterministic services shall remain responsible for unsafe, repeatable, or auditable operations. The difference from the earlier MVP is that these services shall be exposed as tools that agents call inside the LangGraph workflow rather than hidden behind a purely linear Python pipeline.

## 1.1 Challenge Alignment

This system is being built for the "Agentic PDPL Compliance Checker (Northwind Database)" challenge.

The system shall therefore clearly demonstrate:

- An agentic AI system that connects to the Northwind database.
- Saudi PDPL compliance assessment over database tables and columns.
- Detection and classification of personal and sensitive data such as names, emails, phone numbers, addresses, free text, dates, and images.
- Evaluation against PDPL-aligned principles, including at minimum data minimization, purpose limitation, and proper storage.
- A multi-agent LangGraph workflow with agents responsible for:
  - data discovery
  - classification
  - compliance validation
  - scoring
  - remediation and reporting
- A concise report summarizing compliance status, key risks, and remediation actions.
- A FastAPI backend designed in a modular way so future policy packs, databases, agents, prompts, and reports can be added.

The system shall remain framed as a multi-AI-agent application. Deterministic code may still provide safe tools and validation, but the workflow shall make agent roles, agent decisions, tool calls, validation branches, retries, and human-review handoffs visible.

## 2. Product Goal

The system shall demonstrate a credible multi-AI-agent workflow for database privacy and government-policy understanding.

It shall prove:

- Multi-agent orchestration with LangGraph.
- Specialized AI agents with distinct roles, prompts, tools, memory/state access, and outputs.
- Conditional branching, validation gates, retry/repair loops, and human-review handoffs.
- Database understanding through safe schema/sample profiling tools.
- Policy understanding through a Saudi PDPL-aligned default policy and future policy-source extensibility.
- Data privacy controls around limited sampling, sample persistence, external LLM calls, masking preview, and original database safety.
- Continuous prompt and agent improvement through saved per-run debugging artifacts, evaluation files, and replay comparisons.

## 3. Scope

### 3.1 In Scope

- FastAPI backend.
- LangGraph StateGraph workflow.
- LangChain/LangGraph-compatible AI agent nodes.
- PostgreSQL Northwind profiling.
- Demo Northwind profile mode.
- Default Saudi PDPL-aligned policy pack.
- Policy-source-to-rule-pack agent.
- Database discovery agent using safe tools.
- Classification agent, critic agent, and repair agent.
- Compliance scoring agent, critic/validator, and repair path.
- Remediation/masking/reporting agent.
- Human-review gates for generated policy rules and low-confidence classifications.
- Replay mode with prompt-version comparison.
- Debug trace with prompts, model calls, tool calls, validation errors, retry counts, and branch decisions.
- Privacy mode warnings and controls for persisted samples and external LLM use.
- Failure-mode and regression tests.

### 3.2 Out of Scope For This Version

- Direct modification of the original database.
- Autonomous arbitrary SQL generation/execution by agents.
- Production authentication and enterprise multi-tenant security.
- Full legal compliance certification.
- Full Saudi PDPL legal workflow coverage such as data subject request handling, breach notification, cross-border transfer approval, DPO workflows, consent registry, or DPIA automation.
- Masked database clone generation.

## 4. Core Architecture Principle

The system shall follow this principle:

> AI agents control interpretation, decisions, critique, repair, and handoffs. Deterministic tools execute database access, validation, scoring formulas, masking transforms, persistence, and exports.

This means:

- Agents may request schema evidence through tools.
- Agents may request limited sample evidence through tools.
- Agents may propose classifications, policy rules, findings, and remediation.
- Agents may not directly mutate the original database.
- Agents may not execute arbitrary SQL.
- Agents may not bypass validation gates.
- Deterministic validation has final authority over accepted structured outputs.

## 5. System Architecture

### 5.1 Backend

The system shall use FastAPI.

### 5.2 Workflow Engine

The system shall use LangGraph StateGraph for workflow orchestration.

LangGraph shall be responsible for:

- Shared workflow state.
- Agent node execution.
- Deterministic tool node execution.
- Conditional routing.
- Retry and repair loops.
- Human-review pause and resume.
- Replay execution.
- Debug and trace events.

### 5.3 AI Agent Runtime

The system should use LangChain/LangGraph-compatible agent objects for agent nodes where practical.

Each AI agent shall have:

- Agent name.
- Role-specific system prompt.
- Prompt version.
- Model configuration.
- Allowed tools.
- Structured input contract.
- Structured output contract.
- Debug trace.
- Tool-call trace.
- Validation result.
- Retry count.
- Fallback or human-review decision.

### 5.4 Deterministic Tool Layer

Existing deterministic services shall be exposed as safe tools.

Required tools:

- `load_policy_source_tool`
- `load_default_policy_pack_tool`
- `validate_policy_pack_tool`
- `list_database_tables_tool`
- `profile_database_schema_tool`
- `extract_limited_samples_tool`
- `run_regex_signals_tool`
- `run_keyword_signals_tool`
- `build_column_profiles_tool`
- `validate_classifications_tool`
- `validate_compliance_findings_tool`
- `calculate_score_tool`
- `validate_masking_plan_tool`
- `generate_masking_preview_tool`
- `render_report_tool`
- `request_human_review_tool`
- `persist_scan_state_tool`

Tools shall be narrow, typed, and safe by default.

## 6. Multi-Agent Workflow

The system shall implement the following agent workflow.

### 6.1 Policy Rule Engineering Agent

Purpose:

Generate or validate a technical policy rule pack from the active policy source.

Inputs:

- Policy source.
- Default Saudi PDPL policy pack.
- Allowed rule schema.
- Existing approved detector categories.

Tools:

- `load_policy_source_tool`
- `load_default_policy_pack_tool`
- `validate_policy_pack_tool`
- `request_human_review_tool`

Outputs:

- Candidate `PolicyRulePack`.
- Policy interpretation summary.
- Rule-generation rationale.
- Validation result.
- Approval requirement.

Requirements:

- The agent shall produce structured output only.
- The generated rule pack shall not become active until deterministic validation passes.
- Generated rule packs from uploaded, URL, or raw text policies shall require human/admin approval before activation.
- If validation fails, the workflow shall route to the Policy Repair Agent.
- If repair fails, the workflow shall use the approved default policy pack and record fallback.

### 6.2 Policy Critic / Repair Agent

Purpose:

Repair invalid policy-rule output using validator errors.

Inputs:

- Candidate policy pack.
- Validation errors.
- Original policy source.
- Allowed schema and enums.

Outputs:

- Repaired candidate policy pack.
- Repair explanation.

Requirements:

- The repair agent shall only repair invalid fields.
- It shall not invent new policy categories outside the allowed schema unless the policy-generation flow explicitly allows a new category and sends it to human approval.
- The workflow shall allow one automatic repair attempt by default.

### 6.3 Database Discovery Agent

Purpose:

Coordinate safe database discovery through deterministic tools.

Inputs:

- Active policy rule pack.
- Scan config.
- Privacy mode.
- Sample size.

Tools:

- `list_database_tables_tool`
- `profile_database_schema_tool`
- `extract_limited_samples_tool`
- `run_regex_signals_tool`
- `run_keyword_signals_tool`
- `build_column_profiles_tool`

Outputs:

- `ColumnProfile[]`.
- Database overview.
- Sampling summary.
- Deterministic signal summary.

Requirements:

- The agent shall not access the database except through approved tools.
- The agent shall not execute arbitrary SQL.
- The agent shall not modify database data.
- Sample extraction shall obey configured sample limits.
- The agent shall record what evidence was collected and why.

### 6.4 Personal Data Classification Agent

Purpose:

Classify column profiles using policy rules, deterministic evidence, metadata, samples, relationships, and contextual reasoning.

Inputs:

- `ColumnProfile[]`.
- Active `PolicyRulePack`.
- Processing purpose.
- Deterministic pre-classification evidence.

Tools:

- `get_column_evidence_tool`
- `validate_classifications_tool`
- `request_human_review_tool`

Outputs:

- `ClassificationResult[]`.
- Evidence used per classification.
- Confidence per classification.
- Human-review flags.

Requirements:

- The agent shall process profiles in batches.
- Recommended batch size: 10 to 20 profiles.
- The agent shall classify every profile as accepted, unknown, skipped, or human-review required.
- The agent shall not invent table names or column names.
- The agent shall explain each classification.
- The agent shall mark low-confidence classifications for review.
- Confidence rules:
  - `>= 0.90`: accepted if validation passes.
  - `0.60-0.89`: accepted with review flag unless critic requires repair.
  - `< 0.60`: unknown or human review.

### 6.5 Classification Critic Agent

Purpose:

Review classification outputs for weak reasoning, invented columns, unsupported confidence, missed obvious personal data, and false positives.

Inputs:

- Classification output.
- Column profiles.
- Policy rules.
- Known Northwind expected classifications.
- Validator output.

Outputs:

- Critic decision: `pass`, `repair_required`, `human_review_required`, or `fail`.
- Critic notes.
- Specific rows needing repair.

Requirements:

- The critic shall not replace deterministic validation.
- The critic shall focus on reasoning quality and obvious semantic mistakes.
- The critic shall flag known false positives, including business IDs misclassified as direct personal data.
- The critic shall flag known expected classifications when missed.

### 6.6 Classification Repair Agent

Purpose:

Repair invalid or critic-flagged classification rows.

Inputs:

- Invalid classification rows.
- Validator errors.
- Critic notes.
- Original column evidence.

Outputs:

- Repaired rows only.

Requirements:

- The repair agent shall not rewrite valid rows.
- It shall not invent columns.
- It shall preserve table/column identifiers exactly.
- It shall route unresolved rows to human review.

### 6.7 Human Classification Review Gate

Purpose:

Pause the workflow for human review when outputs are low confidence, unresolved, or policy-sensitive.

Inputs:

- Pending review items.
- Proposed classification.
- Evidence.
- Reason for review.

Outputs:

- Approved, corrected, or rejected review items.

Requirements:

- The workflow shall persist state and enter `waiting_review` status.
- The UI shall display review items.
- The API shall support submitting corrections.
- The workflow shall resume from the correct downstream step after review.

### 6.8 Compliance & Risk Scoring Agent

Purpose:

Evaluate accepted classification results against the active policy rule pack and selected processing purpose.

Inputs:

- Accepted classifications.
- Policy rules.
- Purpose.
- Human corrections.
- Limitations.

Tools:

- `calculate_score_tool`
- `validate_compliance_findings_tool`
- `request_human_review_tool`

Outputs:

- Compliance findings.
- Column-level scores.
- Principle-level scores.
- Overall score.
- Score explanations.
- Limitations.

Requirements:

- The agent shall evaluate at minimum:
  - `data_minimization`
  - `purpose_limitation`
  - `proper_storage`
  - `storage_limitation`
  - `accountability`
- The agent shall explicitly state when a principle is not assessable from schema and samples.
- Numeric score calculation shall be deterministic and reproducible.
- The agent may explain scores, but shall not silently alter deterministic score outputs.

### 6.9 Scoring Critic / Repair Agent

Purpose:

Review scoring output for missing principles, invalid statuses, invalid score ranges, weak limitations, and inconsistent recommendations.

Requirements:

- Missing required principles shall route to repair.
- Invalid score ranges shall route to repair.
- Contradictions shall route to repair or human review.
- The workflow shall allow one automatic repair attempt by default.

### 6.10 Remediation & Masking Agent

Purpose:

Generate remediation actions, masking plan, and masking preview requests.

Inputs:

- Findings.
- Classifications.
- Policy masking recommendations.
- Purpose.
- Sample examples.

Tools:

- `validate_masking_plan_tool`
- `generate_masking_preview_tool`

Outputs:

- Remediation actions.
- Masking plan.
- Masking preview.
- Limitations.

Requirements:

- Original database shall not be modified.
- Valid masking actions:
  - `preserve`
  - `mask`
  - `synthetic_replace`
  - `generalize`
  - `redact`
  - `remove`
  - `date_shift`
  - `age_band`
  - `human_review`
- `non_personal` classifications shall default to `preserve`.
- `business_identifier` classifications shall default to `preserve` unless human review or policy rules override.
- `unknown` classifications shall default to `human_review`.
- Masking preview shall be illustrative and shall not be represented as a database mutation.

### 6.11 Report Agent

Purpose:

Generate final report narrative from validated structured outputs.

Inputs:

- Policy pack.
- Purpose.
- Timeline.
- Classifications.
- Findings.
- Scores.
- Masking plan.
- Human-review decisions.
- Limitations.

Tools:

- `render_report_tool`

Outputs:

- Executive summary.
- Database overview.
- Classification summary.
- Compliance findings.
- Risk scores.
- Key risks.
- Remediation actions.
- Masking plan summary.
- Agent timeline.
- Human-review summary.
- Limitations.
- Markdown/JSON export.

Requirements:

- The agent may improve wording but shall not change validated scores or validated findings.
- The report shall clearly state that the output is an engineering readiness assessment, not legal certification.
- The report shall state privacy mode and external LLM use status.

## 7. LangGraph Branching Requirements

The workflow shall include conditional routing.

Required routes:

- `policy_valid -> database_discovery_agent`
- `policy_invalid_retry_available -> policy_repair_agent`
- `policy_generated_requires_approval -> human_policy_review_gate`
- `policy_failed -> approved_default_policy_fallback`
- `classification_valid -> scoring_agent`
- `classification_invalid_retry_available -> classification_repair_agent`
- `classification_low_confidence -> human_classification_review_gate`
- `classification_failed -> safe_stop`
- `scoring_valid -> remediation_masking_agent`
- `scoring_invalid_retry_available -> scoring_repair_agent`
- `scoring_failed -> safe_stop`
- `masking_valid -> report_agent`
- `masking_invalid_retry_available -> masking_repair_agent`
- `report_valid -> completed`
- `human_review_waiting -> persist_and_pause`
- `human_review_resolved -> resume_from_downstream_step`

The UI shall show which branch was taken for each decision.

## 8. Shared State Requirements

The LangGraph state shall include:

```json
{
  "scan_id": "string",
  "scan_label": "string|null",
  "status": "initialized|running|waiting_review|completed|failed",
  "policy_source": {},
  "policy_rule_pack": {},
  "purpose": "string",
  "privacy_mode": "local_only|external_llm_limited|external_llm_redacted",
  "scan_config": {},
  "column_profiles": [],
  "classification_results": [],
  "classification_critic_notes": [],
  "compliance_results": [],
  "risk_scores": {},
  "masking_plan": [],
  "masking_preview": [],
  "report": {},
  "agent_timeline": [],
  "debug_records": [],
  "tool_call_records": [],
  "branch_decisions": [],
  "validation_attempts": {},
  "pending_review_items": [],
  "human_corrections": [],
  "replay_comparisons": [],
  "errors": []
}
```

Agents shall communicate through shared state and structured tool results only.

Free-form agent-to-agent conversation shall not be used as the source of truth.

## 9. Validation, Retry, Repair, And Safe Stop

### 9.1 Validation Gates

The system shall validate output after each agent.

Validation shall check:

- Required fields.
- Valid enums.
- Confidence range.
- Score range.
- Known table/column names.
- No invented columns.
- Valid masking actions.
- No original database mutation.
- No malformed JSON.
- No missing required principles.
- No contradictions between classification, personal-data flag, and masking action.

### 9.2 Retry Rules

Each agent output shall receive:

- One automatic repair attempt by default.
- Configurable retry limit.
- Debug record for each attempt.
- Route decision after each validation result.

### 9.3 Repair Rules

Repair agents shall receive:

- Original input.
- Invalid output.
- Validation errors.
- Critic notes.
- Required schema.

Repair agents shall only return corrected structured output for invalid or flagged items.

### 9.4 Safe Stop

The workflow shall stop safely when:

- Critical validation fails after retry.
- Database profiling fails.
- Required policy cannot be loaded.
- Required state is missing.
- Human review is required but cannot be created.

Safe stop shall persist state and expose errors through API and UI.

## 10. Human Review Requirements

The system shall support human review for:

- Generated policy rule approval.
- Low-confidence classifications.
- Unknown classifications.
- Critic-disputed classifications.
- Scoring contradictions.
- Masking actions that require manual decision.

Review items shall include:

```json
{
  "review_id": "string",
  "scan_id": "string",
  "review_type": "policy|classification|scoring|masking",
  "table": "string|null",
  "column": "string|null",
  "reason": "string",
  "evidence": {},
  "proposed_output": {},
  "status": "pending|approved|corrected|rejected",
  "correction": {},
  "reviewer": "string|null",
  "created_at": "string",
  "resolved_at": "string|null"
}
```

The workflow shall support pause and resume.

## 11. Replay And Prompt Comparison Requirements

Replay mode shall allow rerunning one or more agent stages using saved state without reconnecting to the database.

Replay shall support:

- Selecting `from_step`.
- Selecting prompt version.
- Selecting model.
- Rerunning classification, scoring, remediation, or reporting.
- Comparing before and after outputs.

Prompt comparison shall show:

- Changed classifications.
- Changed confidence values.
- Changed review flags.
- Changed compliance findings.
- Changed score values.
- Changed masking actions.
- Changed report summary.
- Validation differences.
- Agent/critic notes.

The `prompt_version` field in replay requests shall actually determine which prompt file or prompt registry entry is used.

## 11.1 Prompt And Agent Iteration Artifact Mechanism

The system shall create structured debugging and improvement artifacts every time a workflow run executes.

The purpose of these artifacts is to help developers improve prompts, agent roles, routing logic, validation rules, and tool boundaries without losing focus on the main task: an agentic Saudi PDPL compliance checker for the Northwind database.

### 11.1.1 Artifact Directory Structure

For each scan, the system shall create an artifact directory:

```text
.data/runs/{scan_id}/
  run_manifest.json
  workflow_state_snapshot.json
  agent_traces/
    01_policy_rule_engineering_agent.json
    02_database_discovery_agent.json
    03_classification_agent.json
    04_classification_critic_agent.json
    05_classification_repair_agent.json
    06_compliance_scoring_agent.json
    07_scoring_critic_agent.json
    08_remediation_masking_agent.json
    09_report_agent.json
  tool_calls.jsonl
  validation_events.jsonl
  branch_decisions.jsonl
  human_review_items.json
  replay_comparisons.json
  prompt_eval_summary.json
  improvement_recommendations.json
```

The implementation may store equivalent data in SQLite as the primary store, but it shall support exporting these JSON/JSONL artifacts for inspection and iteration.

### 11.1.2 Run Manifest

Each run shall write a `run_manifest.json` file with:

```json
{
  "scan_id": "string",
  "scan_label": "string",
  "created_at": "string",
  "completed_at": "string|null",
  "database": "northwind|demo_northwind",
  "policy": "saudi_pdpl_default",
  "purpose": "development_testing",
  "privacy_mode": "local_only|external_llm_limited|external_llm_redacted",
  "models": {},
  "prompt_versions": {},
  "agents_enabled": [],
  "tools_enabled": [],
  "status": "completed|failed|waiting_review",
  "overall_score": 0,
  "artifact_version": "string"
}
```

### 11.1.3 Agent Trace Files

Each agent trace file shall contain:

```json
{
  "scan_id": "string",
  "agent_name": "string",
  "agent_role": "string",
  "prompt_version": "string",
  "model": "string",
  "input_summary": {},
  "full_input_ref": "string|null",
  "tools_available": [],
  "tool_calls": [],
  "raw_model_output": {},
  "structured_output": {},
  "critic_feedback": [],
  "validation_events": [],
  "branch_decision": {},
  "retry_count": 0,
  "fallback_used": false,
  "human_review_created": false,
  "privacy_notes": [],
  "latency_ms": 0,
  "token_usage": {},
  "error": "string|null"
}
```

The agent trace shall show enough detail to answer:

- What was the agent asked to do?
- What evidence did it receive?
- Which tools did it call?
- What did it produce?
- Did validation pass?
- Did a critic challenge it?
- Did LangGraph route to repair, fallback, human review, or the next agent?
- What should be improved next?

### 11.1.4 Validation Event Files

The system shall write validation events as JSONL.

Each validation event shall include:

```json
{
  "timestamp": "string",
  "scan_id": "string",
  "agent_name": "string",
  "validator_name": "string",
  "status": "passed|failed",
  "errors": [],
  "warnings": [],
  "retry_available": true,
  "next_route": "string"
}
```

### 11.1.5 Branch Decision Files

The system shall write branch decisions as JSONL.

Each branch decision shall include:

```json
{
  "timestamp": "string",
  "scan_id": "string",
  "from_node": "string",
  "decision": "valid|retry|repair|human_review|fallback|safe_stop|complete",
  "to_node": "string",
  "reason": "string",
  "state_summary": {}
}
```

### 11.1.6 Prompt Evaluation Summary

Each run shall generate a `prompt_eval_summary.json` file.

The summary shall evaluate prompt and agent performance against the main task.

Required fields:

```json
{
  "scan_id": "string",
  "main_task_alignment": {
    "northwind_connected": true,
    "pdpl_policy_used": true,
    "tables_and_columns_scanned": true,
    "personal_data_classified": true,
    "compliance_principles_evaluated": true,
    "report_generated": true,
    "multi_agent_branches_visible": true
  },
  "agent_quality": {
    "policy_agent": {},
    "database_discovery_agent": {},
    "classification_agent": {},
    "classification_critic_agent": {},
    "scoring_agent": {},
    "remediation_agent": {},
    "report_agent": {}
  },
  "known_issues": [],
  "false_positive_risks": [],
  "false_negative_risks": [],
  "prompt_improvement_candidates": [],
  "agent_design_improvement_candidates": [],
  "validation_rule_improvement_candidates": [],
  "privacy_risks_observed": [],
  "recommended_next_experiments": []
}
```

### 11.1.7 Improvement Recommendations

Each run shall generate `improvement_recommendations.json`.

Recommendations shall be concrete and tied to evidence from the run.

Required fields:

```json
{
  "scan_id": "string",
  "priority_ordered_recommendations": [
    {
      "priority": "high|medium|low",
      "area": "prompt|agent|tool|validator|routing|privacy|ui|test",
      "problem": "string",
      "evidence": {},
      "recommended_change": "string",
      "expected_effect": "string",
      "main_task_alignment_risk": "string"
    }
  ],
  "do_not_change": [
    "Requirements or behavior that should remain stable to preserve the main task and multi-agent frame."
  ]
}
```

### 11.1.8 Iteration Rules

The iteration mechanism shall follow these rules:

- It shall never recommend changes that remove the main task: Northwind Saudi PDPL compliance assessment.
- It shall never recommend removing the multi-agent LangGraph frame.
- It shall separate prompt issues from code/tool/validator issues.
- It shall identify whether a problem came from the model, prompt, tool evidence, validation schema, graph routing, or missing policy rule.
- It shall preserve known expected classifications and false-positive tests.
- It shall identify privacy risks when raw samples are sent externally or persisted.
- It shall feed replay and prompt comparison workflows.

### 11.1.9 Prompt Registry

The system shall maintain a prompt registry:

```text
app/prompts/registry.json
app/prompts/policy_rule_agent_v1.0.md
app/prompts/policy_rule_agent_v1.1.md
app/prompts/classification_agent_v1.0.md
app/prompts/classification_agent_v1.1.md
app/prompts/classification_critic_agent_v1.0.md
app/prompts/classification_repair_agent_v1.0.md
app/prompts/compliance_scoring_agent_v1.0.md
app/prompts/scoring_critic_agent_v1.0.md
app/prompts/remediation_masking_agent_v1.0.md
app/prompts/report_agent_v1.0.md
```

The registry shall record:

- Agent name.
- Prompt version.
- File path.
- Status: `active`, `candidate`, `deprecated`.
- Created date.
- Change summary.
- Evaluation notes.

Replay shall use this registry to run an agent with a selected prompt version.

## 12. Privacy And Data Protection Requirements

### 12.1 Privacy Modes

The system shall support privacy modes:

- `local_only`: no external LLM calls; deterministic outputs or local model only.
- `external_llm_limited`: limited schema metadata, deterministic signals, and limited sample values may be sent to the configured provider.
- `external_llm_redacted`: sample values are masked/redacted before external LLM calls.

### 12.2 Privacy Warnings

The UI shall clearly show:

- Whether external LLM mode is enabled.
- Which provider/model is configured.
- Whether sample values may be sent externally.
- Whether samples are persisted in `.data/scans.db`.
- How to run in local-only mode.

### 12.3 Sample Persistence

The system shall make sample persistence explicit.

Requirements:

- Persisted scan records shall indicate whether sample values are stored.
- A configuration option shall allow disabling sample persistence or storing redacted samples only.
- Debug records shall avoid storing unnecessary raw samples.
- Exported reports shall avoid exposing raw samples unless explicitly requested.

### 12.4 Database Safety

The system shall never modify the original database during scans.

Agents shall not receive tools that can write to the original database.

## 13. API Requirements

### 13.1 Existing Core APIs

The system shall support:

- `GET /health`
- `POST /scans`
- `GET /scans`
- `GET /scans/{scan_id}/status`
- `GET /scans/{scan_id}/findings`
- `GET /scans/{scan_id}/report`
- `GET /scans/{scan_id}/masking-plan`
- `GET /scans/{scan_id}/debug`
- `POST /scans/{scan_id}/replay`
- `GET /policies`
- `GET /policies/{policy_id}`
- `POST /policies/validate`

### 13.2 New Multi-Agent APIs

The system shall add:

- `GET /scans/{scan_id}/branch-decisions`
- `GET /scans/{scan_id}/tool-calls`
- `GET /scans/{scan_id}/review-items`
- `POST /scans/{scan_id}/review-items/{review_id}`
- `POST /scans/{scan_id}/resume`
- `GET /prompts`
- `GET /prompts/{agent_name}`
- `POST /prompts/compare`
- `POST /policies/upload`
- `POST /policies/from-url`

Policy upload and URL ingestion may remain behind an approval-required state for this version.

## 14. Frontend Requirements

The dashboard shall show:

- Scan setup.
- Privacy mode selection.
- External LLM warning.
- Live multi-agent workflow graph.
- Branch decisions.
- Tool calls per agent.
- Validation failures and repair retries.
- Human review queue.
- Findings table.
- Classification critic notes.
- Report view.
- Masking preview.
- Replay comparison.
- Debug trace.

Workflow cards shall show:

- Agent/service name.
- Agent role.
- Status.
- Current task.
- Tools used.
- Validation result.
- Branch taken.
- Retry count.
- Critic result.
- Human-review status.
- Error/warning, if any.

The dashboard shall distinguish:

- AI agent node.
- Critic agent node.
- Repair agent node.
- Deterministic tool node.
- Human review gate.

## 15. Testing Requirements

### 15.1 Unit Tests

Required unit tests:

- Policy loader.
- Policy validation.
- Regex detection.
- Keyword detection.
- Column profile creation.
- Deterministic signal generation.
- Tool wrappers.
- Score calculation.
- Masking transformation.
- `non_personal -> preserve` masking behavior.
- Privacy mode redaction.

### 15.2 Agent Contract Tests

Each agent shall have contract tests for:

- Input schema.
- Output schema.
- Required fields.
- Valid enums.
- Confidence range.
- Score range.
- Known table/column names only.
- Valid JSON.
- Tool-call permissions.

### 15.3 LangGraph Routing Tests

Required tests:

- Valid policy routes to database discovery.
- Invalid policy routes to repair.
- Policy repair failure routes to approved fallback.
- Classification validation failure routes to repair.
- Low-confidence classification routes to human review.
- Human review resolution resumes workflow.
- Scoring validation failure routes to repair.
- Critical failure stops safely.

### 15.4 Failure-Mode Tests

Required tests:

- LLM unavailable.
- LLM timeout.
- Invalid LLM JSON.
- LLM invented table/column.
- Database unavailable.
- Empty table.
- Unsupported data type.
- Validation failure.
- Retry behavior.
- Fallback behavior.
- Human-review pause.
- Human-review resume.
- External LLM disabled.
- Sample persistence disabled.

### 15.5 Regression Tests

Required false-positive and expected-classification tests:

- `Orders.OrderID -> business_identifier`
- `Products.ProductID -> business_identifier`
- `Categories.CategoryID -> business_identifier`
- `Employees.FirstName -> direct_identifier`
- `Employees.LastName -> direct_identifier`
- `Employees.HomePhone -> contact_data`
- `Employees.BirthDate -> date_related_personal_data`
- `Employees.Address -> address_location_data`
- `Employees.Photo -> image_or_photo_data`
- `Employees.Notes -> free_text_risk`
- `Customers.ContactName -> direct_identifier`
- `Customers.Phone -> contact_data`
- `Orders.ShipAddress -> address_location_data`
- `Products.ProductName -> non_personal`
- `Categories.CategoryName -> non_personal`
- `non_personal columns -> preserve masking action`

### 15.6 Replay Tests

Required tests:

- Replay uses selected prompt version.
- Replay does not reconnect to database.
- Replay stores before/after comparison.
- Replay comparison detects changed classification.
- Replay comparison detects changed score.
- Replay comparison detects changed masking action.

## 16. Non-Functional Requirements

### 16.1 Safety

The original database shall not be modified.

### 16.2 Explainability

Every classification, finding, score, masking action, branch decision, retry, repair, and human-review item shall have evidence and reason.

### 16.3 Reliability

The system shall prefer structured outputs, deterministic validation, and safe fallback over free-form agent behavior.

### 16.4 Demonstrability

The UI shall make the multi-agent behavior visible enough for demo evaluation.

The system shall be able to show:

- Which agent acted.
- Which tools it used.
- What it produced.
- Who/what validated it.
- Whether a critic challenged it.
- Whether repair happened.
- Whether human review was required.
- Which branch LangGraph took.

### 16.5 Performance

For demo Northwind, local deterministic or cached scans should complete in under 30 seconds.

For real PostgreSQL Northwind with external LLM calls, scans should usually complete in 20 to 180 seconds depending on model latency and retry paths.

The system shall enforce hard timeouts for external LLM calls.

### 16.6 Maintainability

The implementation shall use:

- Clear modules.
- Typed schemas.
- Pydantic validation.
- Versioned prompts.
- LangGraph routing functions.
- Tool wrappers.
- Tests.
- README documentation.

## 17. Acceptance Criteria

The system is ready for the multi-agent demo when:

- A scan executes through a LangGraph graph with visible agent, critic, repair, tool, and human-review node types.
- At least one validation failure scenario routes to a repair agent in tests.
- At least one low-confidence classification scenario routes to human review in tests.
- Replay uses selected prompt versions and produces before/after comparison.
- `non_personal` classifications default to `preserve` in masking.
- Privacy mode is visible in the UI and persisted in report/debug output.
- External LLM use warning is visible before starting a scan.
- Sample persistence behavior is explicit and configurable.
- Failure-mode tests cover LLM unavailable, invalid JSON, database unavailable, validation retry, fallback, and human-review pause/resume.
- The original database remains unchanged.

## 18. Recommended Implementation Phases

### Phase 1: Graph Control Plane

- Refactor workflow graph into explicit agent, validator, repair, and human-review nodes.
- Add branch decision records.
- Add retry counters in state.

### Phase 2: Classification Multi-Agent Loop

- Add Classification Agent, Classification Critic Agent, Classification Repair Agent, and Human Review Gate.
- Add tests for invalid output, repair, low confidence, and resume.

### Phase 3: Policy Agent Approval Loop

- Add Policy Critic/Repair Agent.
- Add generated-policy approval gate.
- Add policy upload/from-url as approval-required flows.

### Phase 4: Scoring And Masking Hardening

- Add scoring critic/repair.
- Add required-principle validation.
- Add `non_personal -> preserve`.
- Add privacy-mode reporting.

### Phase 5: Replay And Prompt Versions

- Add prompt registry.
- Make replay use selected prompt version.
- Add side-by-side replay comparison.

### Phase 6: UI Demo Readiness

- Show agent graph, branches, tool calls, repair attempts, human review, and replay comparison.
- Add privacy warning and sample persistence controls.

## 19. Final Build Principle

The next version shall follow this rule:

> Agents reason and decide. Tools execute safely. LangGraph routes and remembers. Validators enforce contracts. Critics challenge weak output. Humans approve risky decisions. Tests prove the branches.
