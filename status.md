# PDDB Compliance MVP Status

Updated: 2026-05-01

## Current Position

The project is now in an MVP hardening phase. The backend, real PostgreSQL Northwind import, deterministic profiling/signals, LangGraph workflow, dashboard, debug records, masking preview, report generation, persistent scan storage, background scan execution, export controls, human correction capture, replay comparison, and OpenRouter configuration are implemented.

## Environment

- App: FastAPI served at `http://127.0.0.1:8000/`
- Workflow: LangGraph when installed, direct fallback otherwise
- Database: local Homebrew PostgreSQL 15
- Imported DB: `northwind`
- DB user: local role `aziza.`
- OpenRouter config: `.env` contains `API_KEY` and `MODEL=deepseek/deepseek-v4-pro`
- Persistent scan store: `.data/scans.db`
- API key value is intentionally not recorded in this file

## Verified State

- PostgreSQL service is running.
- Northwind database is imported.
- Real PostgreSQL scan completes successfully.
- Latest verified real scan:
  - 92 columns profiled
  - 140 compliance findings
  - Overall score: 88/100
  - 5/5 workflow steps completed
- Test suite: `20 passed`

## SRS Coverage

| Area | Status | Notes |
| --- | --- | --- |
| SRS-ARCH-001 FastAPI | Complete | `app/main.py` and route modules implemented |
| SRS-ARCH-002 LangGraph | Complete for MVP | Workflow uses LangGraph when installed |
| SRS-ARCH-003 PostgreSQL Northwind | Complete | Local Postgres 15 running; Northwind imported |
| SRS-ARCH-004 Default PDPL pack | Complete | `saudi_pdpl_default.yaml` implemented |
| SRS-ARCH-005 Policy extensibility | Partial | Schemas and validation exist; upload/URL/manual activation not built |
| SRS-ARCH-006 Deterministic services | Mostly complete | Profiling, signals, masking, report rendering implemented |
| SRS-ARCH-007 AI boundary | In progress | OpenRouter hooks added; deterministic fallback remains |
| Shared state | Complete for MVP | `ScanState` contains required fields plus human corrections and replay comparisons |
| Policy Rule Agent | In progress | Reads default Saudi PDPL source brief, requests LLM detector extraction, validates generated/source-derived rule packs, and falls back safely |
| DB Profiling Service | Complete for MVP | Schema, keys, row counts, samples, deterministic signals |
| Classification Agent | In progress | Deterministic classifier plus OpenRouter review path for ambiguous columns |
| Compliance & Risk Agent | In progress | Deterministic scoring plus optional LLM explanation enhancement |
| Remediation/Masking/Reporting Agent | In progress | Deterministic masking/reporting plus optional LLM wording enhancement |
| Validation gates | Partial | Core schema/table/score/masking validation implemented; retry behavior still basic |
| Debug records | Partial | Records exist for all steps; human correction and replay comparison now captured; prompt diff UI still basic |
| API endpoints | Mostly complete | Core SRS endpoints implemented; policy upload/from-url pending |
| Frontend dashboard | Mostly complete | Setup, workflow, findings, report, masking, debug, export, correction, and replay comparison views implemented |
| Tests | Partial | Unit, contract, integration, and regression fixture tests exist; failure-mode tests need expansion |

## Agile Iteration Status

### Iteration 1: Policy Pack + Database Profiling

Status: Complete for MVP.

- Default PDPL-aligned rule pack exists.
- PostgreSQL connector works.
- Northwind is imported and profiled.
- Original database is read-only during scans.

### Iteration 2: Deterministic Signals

Status: Complete for MVP, needs tuning.

- Regex, keyword, data type, table context, and relationship signals are implemented.
- False-positive fixes started for business object names and numeric measures.
- More regression cases should be added as findings are reviewed.

### Iteration 3: Classification Agent

Status: In progress.

- LangGraph node exists.
- Structured output schema exists.
- Validation rejects invented table/column names.
- OpenRouter path exists for ambiguous/low-confidence profiles.
- Still needed: richer prompt versions, better batching telemetry, real LLM eval cases.

### Iteration 4: Compliance & Risk Scoring Agent

Status: Mostly complete for MVP.

- Purpose selection exists.
- Risk scoring and principle scores exist.
- Limitations are reported.
- Still needed: stronger policy-driven scoring rules, LLM-assisted reasoning evals, better purpose-specific necessity logic.

### Iteration 5: Remediation, Masking & Reporting

Status: Partial.

- Masking plan, masking preview, and report exist.
- Original DB is not modified.
- Export buttons for report Markdown/JSON and masking JSON/CSV are implemented.
- Still needed: optional SQL script generation.

### Iteration 6: Debugging and Tests

Status: Partial but improved.

- Debug records exist.
- Replay endpoint exists.
- Persistent scan/debug storage exists.
- Background scan execution exists.
- Human correction capture exists.
- Replay comparison exists.
- Prompt regression fixture exists.
- Still needed: richer prompt-version diff UI and more failure-mode tests.

## OpenRouter Integration Status

Implemented:

- `.env` loading.
- `API_KEY` and `MODEL` support.
- Provider defaults to `openrouter` when generic `API_KEY` is present.
- OpenRouter chat completions JSON request path.
- `/ai/status` endpoint.
- Classification, scoring, and reporting agents can use the LLM when available.
- Prompt files are loaded into LLM system instructions and debug metadata.
- Deterministic fallback remains available.
- LLM calls now have a hard 120-second deadline, so a slow/unresponsive provider records fallback telemetry instead of leaving the scan running indefinitely.
- Workflow state is persisted when each LangGraph node starts, so the UI shows the active agent during long-running work.
- Agent Trace dashboard view now shows prompt excerpts, evidence packages, LLM timing/deadline metrics, fallback reasons, and product-facing efficiency/feasibility/quality notes.
- Scan labels now use `SCAN-YYMMDD-###` and legacy scans are backfilled on startup.
- Score interpretation now explains what the numeric score means in product language.
- Policy Rule Engineering now reads the default Saudi PDPL source brief and asks the LLM to extract candidate detection/category rules. The app assembles and validates the resulting PolicyRulePack before downstream use.
- If the policy LLM call times out or returns invalid rules, the policy step now uses a validated source-derived fallback pack instead of silently using only the pre-authored default pack.
- Policy LLM latency was debugged. The timeout was caused by an over-broad extraction prompt/output contract plus model reasoning overhead. The policy prompt now asks the agent to infer detector rules from source policy without passing preselected detector names, uses a 180s policy-specific deadline, caps output tokens, disables OpenRouter reasoning for JSON calls by default, and routes OpenRouter providers by throughput.
- Replay Classification was removed from the default Agent Trace UI because it is only meaningful after a prompt, policy, or human-review change.
- Workflow now starts in a clean new-run state instead of auto-loading the latest scan. Prior results are available through the explicit Load Latest Run action.
- Workflow now renders one card per agent/service. Clicking a card expands the detail panel with the LLM prompt/payload/outcome and the data passed to the next step.
- Agent detail views now explain whether each step could be deterministic, what agentic value it adds, and what product value it creates.
- Report score counters now act as navigation controls for classified columns, remediation findings, and masking actions.
- Report view now lists highlighted remediation columns as clickable chips.
- Report score now has an explanation control showing how the 0-100 score is calculated from column and principle scores, plus the largest remediation drivers.
- Dashboard exports now fetch artifacts and trigger downloads directly instead of relying on pop-up/new-tab behavior.
- The old "Can this run without agents?" dashboard question panel was removed from the default UI.
- Agent Trace raw JSON input/output is now collapsed behind a "Raw technical payload" disclosure so product users see prompts, outcomes, timing, and assessment first.
- Static asset URLs now include a version query so the in-app browser loads the current JS/CSS after UI changes.
- Passed agent steps that used validated fallback output now show concise product-readable notices instead of raw Pydantic/provider validation exceptions on workflow cards.
- Agent detail panels now distinguish deterministic services from AI agents. A running/pending agent without a completed trace no longer says "This step is a deterministic service"; it says the LLM call is in progress or the agent has not started.
- Policy-agent debug metrics now record the policy-specific 180s deadline instead of the default 120s deadline.
- `/ai/status` now reports both the default LLM deadline and the policy extraction deadline.
- Policy Rule Engineering now caches validated AI-generated policy packs by policy source, prompt version, prompt text, and model. Repeated scans of the same default Saudi PDPL source reuse the validated AI output instead of calling OpenRouter every time.
- Policy cache can now be inspected and reset through `/ai/policy-cache`, and the dashboard has a Reset Policy Cache button with a browser confirmation. Resetting the cache forces the next scan to exercise the policy LLM again.
- The setup panel now shows the current policy cache entry count in the AI status notice.
- Current Run now has a Refresh button so stale loaded scan state can be refreshed without starting another scan.

Latest verification:

- PostgreSQL Northwind scan completed on `2026-05-01`.
- Latest completed scan: `SCAN-260501-003` (`b3f72985-8fab-4fed-a57b-114400150181`).
- Result: 92 profiled columns, 140 compliance findings, 92 masking actions, overall score 88/100.
- With the 120-second LLM deadline, OpenRouter completed every AI agent call: policy interpretation ~23s, classification ~81s, scoring ~35s, reporting ~47s. No fallback was used.
- Demo verification scan completed on `2026-05-01`: `SCAN-260501-006` (`f789337a-be78-4608-b13d-3a2f25ddbd7d`), score 86/100, 16 classified columns, 28 findings, 16 masking actions. LLM calls completed with no fallback: policy ~27s, classification ~20s, scoring ~26s, reporting ~103s.
- Export Markdown/JSON buttons were verified in the browser and show successful export toasts.
- Latest browser verification on `2026-05-01` confirmed the score explanation, workflow agent/service boundary explanation, data handoff panel, prompt section, and zero browser console errors.
- Latest live demo verification on `2026-05-01` completed scan `SCAN-260501-012` (`29d60deb-69e6-45ef-a87e-4c51204913f4`). OpenRouter exceeded the 120s policy-agent deadline, the workflow recorded the warning, and the scan continued with validated policy version `source-derived-mvp-1.0`: 16 profiled columns, 28 findings, 16 masking actions, score 86/100.
- Latest optimized live demo verification on `2026-05-01` completed scan `SCAN-260501-015` (`4009a403-c5fa-483d-b364-9f65718d0aef`). Policy Rule Engineering completed in ~13s with `generation_mode=llm_generated_validated`, policy version `agent-generated-mvp-1.0`, no policy fallback, 16 profiled columns, 28 findings, 16 masking actions, score 86/100.
- Follow-up latency diagnostic after removing preselected detector names completed the agentic policy extraction request in ~25s with the configured OpenRouter model.
- Latest UI verification on `2026-05-01` confirmed startup no longer restores `SCAN-260501-015`; the header shows `Not started`, progress `0%`, findings `0`, and the latest run is behind the explicit Load Latest Run button.
- Workflow browser verification confirmed the duplicate upper agent flow is gone, the old "Can this run without agents?" panel is gone, and the workflow tab shows a single clickable card set plus a detail panel prompt.
- Last-run debug review for `SCAN-260501-015` found no policy-agent runtime failure: `fallback_used=false`, `validation_status=passed`, and LLM elapsed time was ~13s. The visible first-agent notes were normalization notes from generated output shape, not scan-blocking errors.
- Verification for `SCAN-260501-017` confirmed the first policy card API payload now reports `validation_result=passed` with the notice `LLM output was rejected; validated fallback output was used.` instead of the raw `48 validation errors for PolicyRulePack...` text.
- Verification for `SCAN-260501-018` confirmed the policy step hit the configured 180s hard deadline, used validated fallback output, and now reports `llm_deadline_seconds=180` in debug metrics.
- Verification for `SCAN-260501-019` confirmed the policy cache path: Policy Rule Engineering completed in ~1ms with `generation_mode=llm_generated_cached`, `cache_hit=true`, no policy fallback, and no new policy-provider call. The full demo scan completed successfully.
- Backend verification on `2026-05-02` confirmed `SCAN-260501-018` is completed with progress `1.0`; any UI showing it stuck is stale browser state and should update via the new Refresh button or page reload.
- Cache API verification on `2026-05-02` confirmed `/ai/status` reports `policy_cache_entries=1` and `/ai/policy-cache` reports `{"entries": 1}` without clearing the cache.

Important privacy note:

When OpenRouter mode is used in a scan, selected schema metadata, deterministic signals, and limited sample values can be sent to OpenRouter. Keep the key disabled or remove it for fully local scans.

## Known Gaps

- AI agent execution is not streamed token-by-token yet.
- Policy upload, URL ingestion, generated rule approval, and human review workflows are not implemented.
- OpenRouter can still return upstream rate-limit errors from individual providers; the client now requests throughput-based provider routing and retries 429 responses briefly.
- The current UI polls workflow state during background scans; deeper streaming telemetry is not implemented.
- OpenRouter output needs more contract tests with captured fixtures.
- No authentication or multi-user isolation.

## Recommended Next Development Steps

1. Add durable schema migrations for `.data/scans.db`.
2. Expand failure-mode tests: invalid LLM JSON, OpenRouter unavailable, DB unavailable, validation retry/fallback.
3. Improve prompt comparison UI so users can compare replay output side by side.
4. Add policy upload/from-URL/admin approval workflow.
5. Add optional SQL masking script generation.
6. Add authentication or local access controls before using non-demo data in a shared environment.
