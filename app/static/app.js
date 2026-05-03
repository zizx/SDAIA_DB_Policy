const state = {
  scanId: null,
  scanLabel: null,
  status: null,
  findings: [],
  complianceFindings: [],
  report: null,
  masking: [],
  debug: [],
  branchDecisions: [],
  toolCalls: [],
  reviewItems: [],
  selectedAgentName: null,
  detailScrollPositions: {},
  findingsMode: "all",
  promptCache: {},
};

const els = {
  apiDot: document.querySelector("#apiDot"),
  apiStatus: document.querySelector("#apiStatus"),
  startScanButton: document.querySelector("#startScanButton"),
  scanForm: document.querySelector("#scanForm"),
  policySelect: document.querySelector("#policySelect"),
  databaseSelect: document.querySelector("#databaseSelect"),
  purposeSelect: document.querySelector("#purposeSelect"),
  sampleSizeInput: document.querySelector("#sampleSizeInput"),
  privacyModeSelect: document.querySelector("#privacyModeSelect"),
  llmModelSelect: document.querySelector("#llmModelSelect"),
  maskingPreviewInput: document.querySelector("#maskingPreviewInput"),
  loadDemoButton: document.querySelector("#loadDemoButton"),
  loadLatestScanButton: document.querySelector("#loadLatestScanButton"),
  resetPolicyCacheButton: document.querySelector("#resetPolicyCacheButton"),
  refreshRunButton: document.querySelector("#refreshRunButton"),
  replayButton: document.querySelector("#replayButton"),
  exportReportMdButton: document.querySelector("#exportReportMdButton"),
  exportReportJsonButton: document.querySelector("#exportReportJsonButton"),
  exportMaskingJsonButton: document.querySelector("#exportMaskingJsonButton"),
  exportMaskingCsvButton: document.querySelector("#exportMaskingCsvButton"),
  correctionForm: document.querySelector("#correctionForm"),
  correctionTable: document.querySelector("#correctionTable"),
  correctionColumn: document.querySelector("#correctionColumn"),
  correctionCategory: document.querySelector("#correctionCategory"),
  correctionNote: document.querySelector("#correctionNote"),
  correctionPersonalData: document.querySelector("#correctionPersonalData"),
  comparisonPanel: document.querySelector("#comparisonPanel"),
  reviewQueue: document.querySelector("#reviewQueue"),
  findingsFilter: document.querySelector("#findingsFilter"),
  summaryScan: document.querySelector("#summaryScan"),
  summaryProgress: document.querySelector("#summaryProgress"),
  summaryScore: document.querySelector("#summaryScore"),
  summaryFindings: document.querySelector("#summaryFindings"),
  runStatusBadge: document.querySelector("#runStatusBadge"),
  scanIdValue: document.querySelector("#scanIdValue"),
  currentStepValue: document.querySelector("#currentStepValue"),
  validationValue: document.querySelector("#validationValue"),
  warningValue: document.querySelector("#warningValue"),
  errorValue: document.querySelector("#errorValue"),
  workflowGrid: document.querySelector("#workflowGrid"),
  workflowCount: document.querySelector("#workflowCount"),
  agentDetailPanel: document.querySelector("#agentDetailPanel"),
  findingsBody: document.querySelector("#findingsBody"),
  reportScore: document.querySelector("#reportScore"),
  scoreMeaning: document.querySelector("#scoreMeaning"),
  scoreHelpButton: document.querySelector("#scoreHelpButton"),
  scoreExplainer: document.querySelector("#scoreExplainer"),
  scoreBar: document.querySelector("#scoreBar"),
  scoreDetail: document.querySelector("#scoreDetail"),
  reportContent: document.querySelector("#reportContent"),
  maskingBody: document.querySelector("#maskingBody"),
  maskingCount: document.querySelector("#maskingCount"),
  debugList: document.querySelector("#debugList"),
  traceSummary: document.querySelector("#traceSummary"),
  toast: document.querySelector("#toast"),
  helpPopover: document.querySelector("#helpPopover"),
};

document.querySelectorAll(".nav-item").forEach((button) => {
  button.addEventListener("click", () => activateTab(button.dataset.tab));
});

els.scanForm.addEventListener("submit", (event) => {
  event.preventDefault();
  startScan();
});

els.startScanButton.addEventListener("click", () => startScan());
if (els.loadDemoButton) {
  els.loadDemoButton.addEventListener("click", () => {
    els.databaseSelect.value = "demo_northwind";
    checkDatabaseSelection();
    startScan();
  });
}
els.loadLatestScanButton.addEventListener("click", () => loadLatestScan({ notify: true }));
els.resetPolicyCacheButton.addEventListener("click", () => resetPolicyCache());
els.refreshRunButton.addEventListener("click", () => refreshCurrentRun());
if (els.replayButton) {
  els.replayButton.addEventListener("click", () => replayClassification());
}
els.exportReportMdButton.addEventListener("click", () => exportArtifact("report", "markdown"));
els.exportReportJsonButton.addEventListener("click", () => exportArtifact("report", "json"));
els.exportMaskingJsonButton.addEventListener("click", () => exportArtifact("masking-plan", "json"));
els.exportMaskingCsvButton.addEventListener("click", () => exportArtifact("masking-plan", "csv"));
els.correctionForm.addEventListener("submit", (event) => {
  event.preventDefault();
  saveCorrection();
});
els.findingsFilter.addEventListener("input", () => renderFindings());
els.databaseSelect.addEventListener("change", () => checkDatabaseSelection());
if (els.llmModelSelect) {
  els.llmModelSelect.addEventListener("change", () => checkAiStatus());
}
if (els.privacyModeSelect) {
  els.privacyModeSelect.addEventListener("change", () => checkAiStatus());
}
els.scoreHelpButton.addEventListener("click", () => {
  els.scoreExplainer.classList.toggle("show");
});
initHelpPopovers();

init();

function initHelpPopovers() {
  document.querySelectorAll(".help-tip").forEach((button) => {
    button.setAttribute("aria-expanded", "false");
    button.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      const alreadyOpen = button.getAttribute("aria-expanded") === "true";
      if (alreadyOpen && els.helpPopover?.classList.contains("show")) {
        closeHelpPopover();
        return;
      }
      showHelpPopover(button);
    });
  });

  document.addEventListener("click", (event) => {
    if (!els.helpPopover?.classList.contains("show")) {
      return;
    }
    if (els.helpPopover.contains(event.target) || event.target.closest(".help-tip")) {
      return;
    }
    closeHelpPopover();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      closeHelpPopover();
    }
  });
  window.addEventListener("resize", () => closeHelpPopover());
  window.addEventListener("scroll", () => closeHelpPopover(), true);
}

function showHelpPopover(button) {
  if (!els.helpPopover) {
    return;
  }
  const text = button.dataset.help || button.getAttribute("title") || button.getAttribute("aria-label") || "";
  if (!text) {
    return;
  }
  closeHelpPopover();
  els.helpPopover.textContent = text;
  els.helpPopover.classList.add("show");
  els.helpPopover.setAttribute("aria-hidden", "false");
  button.setAttribute("aria-expanded", "true");
  positionHelpPopover(button);
}

function positionHelpPopover(button) {
  if (!els.helpPopover) {
    return;
  }
  const rect = button.getBoundingClientRect();
  const popoverRect = els.helpPopover.getBoundingClientRect();
  const margin = 12;
  const width = popoverRect.width || 300;
  const height = popoverRect.height || 80;
  let left = rect.left + rect.width / 2 - width / 2;
  left = Math.max(margin, Math.min(left, window.innerWidth - width - margin));
  let top = rect.bottom + 8;
  if (top + height + margin > window.innerHeight) {
    top = Math.max(margin, rect.top - height - 8);
  }
  els.helpPopover.style.left = `${left}px`;
  els.helpPopover.style.top = `${top}px`;
}

function closeHelpPopover() {
  document.querySelectorAll(".help-tip[aria-expanded='true']").forEach((button) => {
    button.setAttribute("aria-expanded", "false");
  });
  if (!els.helpPopover) {
    return;
  }
  els.helpPopover.classList.remove("show");
  els.helpPopover.setAttribute("aria-hidden", "true");
}

async function init() {
  renderEmpty();
  await checkApi();
  await loadPolicies();
  await checkDatabaseSelection();
  await checkAiStatus();
}

async function checkApi() {
  try {
    const health = await getJson("/health");
    els.apiDot.className = "status-dot ok";
    els.apiStatus.textContent = health.status === "ok" ? "API online" : "API available";
  } catch (error) {
    els.apiDot.className = "status-dot bad";
    els.apiStatus.textContent = "API offline";
  }
}

async function loadPolicies() {
  try {
    const data = await getJson("/policies");
    els.policySelect.replaceChildren(
      ...data.policies.map((policy) => new Option(formatToken(policy), policy))
    );
  } catch (error) {
    showToast("Could not load policy packs.");
  }
}

async function loadLatestScan({ notify = false } = {}) {
  try {
    const data = await getJson("/scans");
    if (!data.latest_scan_id) {
      if (notify) {
        showToast("No previous scans found.");
      }
      return;
    }
    state.scanId = data.latest_scan_id;
    state.scanLabel = data.scans?.find((scan) => scan.scan_id === data.latest_scan_id)?.scan_label || null;
    state.selectedAgentName = null;
    await refreshScan();
    if (notify) {
      showToast("Latest run loaded.");
    }
  } catch (error) {
    if (notify) {
      showToast("Could not load the latest run.");
    }
  }
}

async function checkDatabaseSelection() {
  const notice = document.querySelector("#dbNotice");
  if (els.databaseSelect.value === "demo_northwind") {
    notice.className = "db-notice show ok";
    notice.textContent = "Demo mode uses bundled Northwind-like profiles. It does not connect to or modify a real database.";
    return;
  }
  notice.className = "db-notice show warn";
  notice.textContent = "Checking PostgreSQL connection...";
  try {
    const database = els.databaseSelect.value || "northwind";
    const status = await getJson(`/database/postgres/status?database=${encodeURIComponent(database)}`);
    if (status.connection_ok) {
      notice.className = "db-notice show ok";
      notice.textContent = `PostgreSQL is reachable for ${status.database_adapter}: ${status.configured.database} on ${status.configured.host}:${status.configured.port}.`;
      return;
    }
    notice.className = "db-notice show warn";
    notice.textContent = `${status.error || "PostgreSQL is not ready."} ${status.next_steps?.[0] || ""}`;
  } catch (error) {
    notice.className = "db-notice show warn";
    notice.textContent = "Could not check PostgreSQL readiness.";
  }
}

async function checkAiStatus() {
  const notice = document.querySelector("#aiNotice");
  try {
    const status = await getJson("/ai/status");
    const selectedModel = els.llmModelSelect?.value || status.model;
    if (els.privacyModeSelect?.value === "local_only") {
      notice.className = "db-notice show warn";
      notice.textContent = "Local Only disables external LLM calls, so required AI-agent demo scans will be rejected. Choose External LLM Limited or External LLM Redacted to run the multi-agent workflow.";
      return;
    }
    if (status.available) {
      notice.className = "db-notice show ok";
      notice.textContent = `AI agent mode is enabled with ${status.provider}. Next scan model: ${selectedModel}. Default .env model: ${status.model}. Deadline: ${status.timeout_seconds}s per LLM call; policy extraction can use ${status.policy_timeout_seconds || status.timeout_seconds}s. Policy cache entries: ${status.policy_cache_entries || 0}. Limited profile evidence may be sent to the provider.`;
      return;
    }
    notice.className = "db-notice show warn";
    notice.textContent = status.enabled
      ? "AI agent mode is enabled, but the API key is missing. Required AI-agent scans will fail until the provider is configured."
      : "AI agent mode is off. Required AI-agent scans will fail; set PDDB_LLM_ENABLED=true and a valid API key to run live LLM agents.";
  } catch (error) {
    notice.className = "db-notice show warn";
    notice.textContent = "Could not check AI agent status.";
  }
}

async function resetPolicyCache() {
  const confirmed = window.confirm(
    "Reset cached AI-generated policy rules? The next scan will call the policy LLM again for the same policy source."
  );
  if (!confirmed) {
    return;
  }
  setBusy(true);
  try {
    const result = await deleteJson("/ai/policy-cache");
    await checkAiStatus();
    showToast(`Policy cache reset. Removed ${result.entries_removed || 0} entries.`);
  } catch (error) {
    showToast(error.message || "Could not reset policy cache.");
  } finally {
    setBusy(false);
  }
}

async function refreshCurrentRun() {
  if (!state.scanId) {
    showToast("No run is loaded. Use Load Latest Run or start a scan.");
    return;
  }
  try {
    await refreshScan();
    showToast("Current run refreshed.");
  } catch (error) {
    showToast(error.message || "Could not refresh current run.");
  }
}

async function startScan() {
  setBusy(true);
  resetRunState();
  renderAll();
  const database = els.databaseSelect.value;
  const payload = {
    database,
    policy: els.policySelect.value || "saudi_pdpl_default",
    purpose: els.purposeSelect.value,
    sample_size: Number(els.sampleSizeInput.value || 5),
    enable_masking_preview: els.maskingPreviewInput.checked,
    privacy_mode: els.privacyModeSelect?.value || "external_llm_limited",
    llm_model: els.llmModelSelect?.value || "inclusionai/ling-2.6-1t:free",
    require_ai_agents: true,
    demo_mode: database === "demo_northwind",
  };

  try {
    const result = await postJson("/scans", payload);
    state.scanId = result.scan_id;
    state.scanLabel = result.scan_label || null;
    state.summary = result;
    state.status = {
      status: "running",
      progress: 0,
      current_step: "starting",
      validation_status: "not_run",
      warnings: [],
      errors: [],
      agent_service_statuses: defaultWorkflow(),
    };
    activateTab("workflow");
    renderAll();
    await pollScanUntilFinished();
  } catch (error) {
    showToast(error.message || "Scan failed.");
  } finally {
    setBusy(false);
  }
}

async function pollScanUntilFinished() {
  let refreshFailures = 0;
  for (let attempt = 0; attempt < 900; attempt += 1) {
    try {
      await refreshScan();
      refreshFailures = 0;
    } catch (error) {
      refreshFailures += 1;
      if (refreshFailures >= 5) {
        throw error;
      }
      if (refreshFailures === 1) {
        showToast("Scan is still running; retrying status refresh.");
      }
      await sleep(1000);
      continue;
    }
    const done = state.status?.status === "completed" || state.status?.status === "failed";
    if (done) {
      activateTab(state.status.status === "failed" ? "workflow" : "report");
      showToast(state.status.status === "failed" ? "Scan stopped safely." : "Scan completed.");
      return;
    }
    await sleep(1000);
  }
  showToast("Scan is still running.");
}

async function refreshScan() {
  if (!state.scanId) {
    return;
  }
  state.status = await getJson(`/scans/${state.scanId}/status`);
  state.scanLabel = state.status.scan_label || state.scanLabel;
  const findings = await optionalJson(`/scans/${state.scanId}/findings`, {
    findings: state.findings,
    compliance_findings: state.complianceFindings,
  });
  state.findings = findings.findings || [];
  state.complianceFindings = findings.compliance_findings || [];
  const masking = await optionalJson(`/scans/${state.scanId}/masking-plan`, {
    masking_preview: state.masking,
    masking_plan: state.masking,
  });
  state.masking = masking.masking_preview?.length ? masking.masking_preview : masking.masking_plan || [];
  const debug = await optionalJson(`/scans/${state.scanId}/debug`, { debug_records: state.debug });
  state.debug = debug.debug_records || [];
  state.branchDecisions = (await optionalJson(`/scans/${state.scanId}/branch-decisions`, { branch_decisions: state.branchDecisions })).branch_decisions || [];
  state.toolCalls = (await optionalJson(`/scans/${state.scanId}/tool-calls`, { tool_calls: state.toolCalls })).tool_calls || [];
  state.reviewItems = (await optionalJson(`/scans/${state.scanId}/review-items`, { review_items: state.reviewItems })).review_items || [];
  try {
    state.report = await getJson(`/scans/${state.scanId}/report`);
  } catch (error) {
    if (state.status.status !== "completed") {
      state.report = null;
    }
  }
  renderAll();
}

async function replayClassification() {
  if (!state.scanId) {
    showToast("Run a scan first.");
    return;
  }
  setBusy(true);
  try {
    const replay = await postJson(`/scans/${state.scanId}/replay`, {
      from_step: "classification",
      prompt_version: "classification_agent_v2.0",
    });
    await refreshScan();
    renderComparison(replay.comparison);
    showToast("Replay completed.");
  } catch (error) {
    showToast(error.message || "Replay failed.");
  } finally {
    setBusy(false);
  }
}

async function saveCorrection() {
  if (!state.scanId) {
    showToast("Run a scan first.");
    return;
  }
  const payload = {
    table: els.correctionTable.value.trim(),
    column: els.correctionColumn.value.trim(),
    corrected_category: els.correctionCategory.value,
    corrected_personal_data: els.correctionPersonalData.checked,
    note: els.correctionNote.value.trim(),
    reviewer: "dashboard",
  };
  if (!payload.table || !payload.column) {
    showToast("Table and column are required.");
    return;
  }
  try {
    await postJson(`/scans/${state.scanId}/corrections`, payload);
    await refreshScan();
    showToast("Correction saved.");
  } catch (error) {
    showToast(error.message || "Could not save correction.");
  }
}

async function exportArtifact(kind, format) {
  if (!state.scanId) {
    showToast("Run a scan first.");
    return;
  }
  const path = kind === "report"
    ? `/scans/${state.scanId}/report/export?format=${format}`
    : `/scans/${state.scanId}/masking-plan/export?format=${format}`;
  try {
    const response = await fetch(path);
    if (!response.ok) {
      throw new Error(`Export failed with ${response.status}`);
    }
    const blob = await response.blob();
    const extension = format === "markdown" ? "md" : format;
    const filename = `${state.scanLabel || state.scanId}-${kind}.${extension}`;
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
    showToast(`Downloaded ${filename} through the browser.`);
  } catch (error) {
    showToast(error.message || "Export failed.");
  }
}

function renderAll() {
  renderSummary();
  renderWorkflow();
  renderFindings();
  renderReport();
  renderMasking();
  renderDebug();
}

function renderComparison(comparison) {
  if (!comparison) {
    els.comparisonPanel.className = "comparison-panel";
    els.comparisonPanel.innerHTML = "";
    return;
  }
  els.comparisonPanel.className = "comparison-panel show";
  els.comparisonPanel.innerHTML = `
    <h3>Replay Comparison</h3>
    <pre>${escapeHtml(JSON.stringify(comparison, null, 2))}</pre>
  `;
}

function renderEmpty() {
  renderSummary();
  renderWorkflow();
  setEmptyRow(els.findingsBody, 8, "Run a scan to populate findings.");
  setEmptyRow(els.maskingBody, 6, "Run a scan to generate masking preview.");
  els.reportContent.innerHTML = `<p class="muted-text">Run a scan to generate the report.</p>`;
  els.traceSummary.innerHTML = "";
  if (els.reviewQueue) {
    els.reviewQueue.innerHTML = `<p class="muted-text">No human review items yet.</p>`;
  }
  els.debugList.innerHTML = `<div class="debug-record">No debug records yet.</div>`;
  renderComparison(null);
}

function renderSummary() {
  const status = state.status;
  const progress = Math.round((status?.progress || 0) * 100);
  const score = state.report?.risk_scores?.overall_score;
  els.summaryScan.textContent = state.scanLabel || (state.scanId ? shortId(state.scanId) : "Not started");
  els.summaryProgress.textContent = `${progress}%`;
  els.summaryScore.textContent = score === undefined ? "--" : `${score}/100 ${scoreBand(score).label}`;
  els.summaryFindings.textContent = String(state.complianceFindings.length);
  els.scanIdValue.textContent = state.scanLabel || state.scanId || "--";
  els.currentStepValue.textContent = status?.current_step || "--";
  els.validationValue.textContent = status?.validation_status || "--";
  els.warningValue.textContent = status?.warnings?.length ? status.warnings[0] : "None";
  els.errorValue.textContent = status?.errors?.length ? status.errors[0] : "None";
  const runStatus = status?.status || (state.scanId ? "running" : "idle");
  const hasWarnings = Boolean(status?.warnings?.length);
  els.runStatusBadge.textContent = runStatus === "completed" && hasWarnings ? "Completed With Warnings" : formatToken(runStatus);
  els.runStatusBadge.className = `badge ${runStatus === "failed" ? "fail" : runStatus === "running" || hasWarnings ? "warn" : runStatus === "idle" ? "muted" : ""}`;
}

function renderWorkflow() {
  const events = state.status?.agent_service_statuses || defaultWorkflow();
  const visibleEvents = visibleWorkflowEvents(events);
  const debugByName = new Map(state.debug.map((record) => [record.agent_name, record]));
  const skipped = visibleEvents.filter((event) => isSkippedEvent(event)).length;
  const completed = visibleEvents.filter((event) => event.status === "completed" && !isSkippedEvent(event)).length;
  const running = visibleEvents.filter((event) => event.status === "running").length;
  const warned = visibleEvents.filter((event) => event.status === "completed" && event.warnings?.length).length;
  els.workflowCount.textContent = `${completed}/${visibleEvents.length} AI agents complete${warned ? ` / ${warned} warning` : ""}${skipped ? ` / ${skipped} branch skipped` : ""}${running ? ` / ${running} running` : ""}`;
  els.workflowGrid.replaceChildren(
    ...visibleEvents.map((event, index) => {
      const debug = debugByName.get(event.name);
      const node = document.createElement("button");
      node.type = "button";
      const displayStatus = workflowDisplayStatus(event);
      const badgeClass = workflowBadgeClass(displayStatus);
      node.className = `workflow-card ${state.selectedAgentName === event.name ? "selected" : ""} status-${displayStatus}`;
      const handoff = workflowHandoffSummary(event.name);
      const timerLabel = durationLabel(event);
      const timerClass = `agent-card-timer ${displayStatus === "running" ? "is-running" : ""}`;
      node.innerHTML = `
        <header>
          <div>
            <span class="node-type">${escapeHtml(workflowKindLabel(event))}</span>
            <h3>${index + 1}. ${escapeHtml(displayAgentName(event.name))}</h3>
          </div>
          <div class="card-status-stack">
            <span class="badge ${badgeClass}">${escapeHtml(workflowStatusLabel(displayStatus))}</span>
            <span class="${timerClass}">${escapeHtml(timerLabel)}</span>
          </div>
        </header>
        <p>${escapeHtml(event.current_task || "Waiting")}</p>
        <div class="workflow-handoff">
          <span><b>Receives</b>${escapeHtml(handoff.input)}</span>
          <span><b>Sends</b>${escapeHtml(handoff.output)}</span>
        </div>
        <div class="workflow-meta">
          <span>Guardrail: ${escapeHtml(event.validation_result || "not_run")}</span>
          <span>Retries: ${event.retry_count || 0}</span>
          ${event.branch_decision ? `<span>Branch: ${escapeHtml(event.branch_decision)}</span>` : ""}
          ${event.tools_used?.length ? `<span>Safe tools: ${escapeHtml(event.tools_used.slice(0, 3).join(", "))}</span>` : ""}
          ${event.critic_result ? `<span>Critic: ${escapeHtml(event.critic_result)}</span>` : ""}
          <span>${escapeHtml(compactAgentSummary(event, debug, index))}</span>
          ${event.name === "Classification Critic Agent" && state.reviewItems.length ? `<span>Review queue: ${state.reviewItems.length} items</span>` : ""}
          ${event.warnings?.length ? `<span>Warning: ${escapeHtml(event.warnings[0])}</span>` : ""}
          ${debug?.metrics?.llm_attempted ? `<span>LLM time: ${escapeHtml(formatMs(debug.metrics.llm_elapsed_ms))}</span>` : ""}
        </div>
        <span class="card-link">${state.selectedAgentName === event.name ? "Hide details" : "View details"}</span>
      `;
      node.addEventListener("click", () => {
        state.selectedAgentName = state.selectedAgentName === event.name ? null : event.name;
        if (state.selectedAgentName) {
          ensurePromptLoaded(event.name, debug);
        }
        renderWorkflow();
      });
      return node;
    })
  );
  renderSelectedAgentDetail(visibleEvents, debugByName);
}

function compactAgentSummary(event, debug, index = 0) {
  if (isSkippedEvent(event)) {
    return "Branch not taken in this run.";
  }
  if (event.error) {
    return event.error;
  }
  if (event.warnings?.length) {
    return event.warnings[0];
  }
  if (event.name === "Classification Critic Agent" && event.branch_decision === "human_review") {
    return `Routed ${state.reviewItems.length || "low-confidence"} classifications into review evidence before scoring.`;
  }
  if (event.output_summary) {
    if (debug?.output?.llm_normalization_notes?.length) {
      return `LLM output normalized: ${debug.output.llm_normalization_notes[0]}`;
    }
    return event.output_summary;
  }
  if (debug?.metrics?.llm_attempted) {
    return debug.fallback_used ? "LLM attempted; fallback result used." : "LLM call completed.";
  }
  if (event.status === "pending") {
    return index === 0 ? "Ready when the scan starts." : "Waiting for the previous step.";
  }
  return "No output yet.";
}

function visibleWorkflowEvents(events) {
  const visibleNames = new Set([
    "Policy Rule Engineering Agent",
    "Database Discovery Agent",
    "Personal Data Classification Agent",
    "Classification Critic Agent",
    "Classification Repair Agent",
    "Compliance & Risk Scoring Agent",
    "Remediation & Masking Agent",
  ]);
  return events.filter((event) => visibleNames.has(event.name));
}

function displayAgentName(name) {
  const names = {
    "Policy Rule Engineering Agent": "Policy Agent",
    "Database Discovery Agent": "Schema Discovery Agent",
    "Personal Data Classification Agent": "Classification Agent",
    "Classification Critic Agent": "Classification Critic Agent",
    "Classification Repair Agent": "Classification Repair Agent",
    "Compliance & Risk Scoring Agent": "Compliance Scoring Agent",
    "Remediation & Masking Agent": "Remediation Agent",
  };
  return names[name] || name;
}

function isSkippedEvent(event) {
  return event?.status === "skipped" || /skipped/i.test(event?.current_task || "");
}

function workflowDisplayStatus(event) {
  if (isSkippedEvent(event)) {
    return "skipped";
  }
  if (event?.status === "completed" && event?.warnings?.length) {
    return "warning";
  }
  return event?.status || "pending";
}

function workflowBadgeClass(status) {
  if (status === "failed") {
    return "fail";
  }
  if (status === "running") {
    return "warn";
  }
  if (status === "warning") {
    return "warn";
  }
  if (status === "completed") {
    return "";
  }
  return "muted";
}

function workflowStatusLabel(status) {
  if (status === "warning") {
    return "warning";
  }
  return status;
}

function workflowKindLabel(event) {
  if (event?.kind === "critic") {
    return "AI critic agent";
  }
  if (event?.kind === "repair") {
    return "AI repair agent";
  }
  return "AI agent";
}

function workflowHandoffSummary(name) {
  const handoffs = {
    "Policy Rule Engineering Agent": {
      input: "Saudi PDPL policy pack and active scan purpose.",
      output: "Normalized policy rules and data-category guidance for schema discovery.",
    },
    "Database Discovery Agent": {
      input: "Policy rules plus the selected Northwind database adapter.",
      output: "Schema profiles, sample evidence, and policy signals for classification.",
    },
    "Personal Data Classification Agent": {
      input: "Column profiles, sample evidence, and PDPL category guidance.",
      output: "Personal-data classification decisions with confidence and evidence.",
    },
    "Classification Critic Agent": {
      input: "Classification decisions, confidence, and evidence.",
      output: "Branch decision: continue, repair, or flag uncertain columns for review.",
    },
    "Classification Repair Agent": {
      input: "Rejected or incomplete classification decisions, when the branch is taken.",
      output: "Repaired classification set or a review-required fallback.",
    },
    "Compliance & Risk Scoring Agent": {
      input: "Validated classifications plus review flags and policy rules.",
      output: "PDPL compliance findings, risk levels, and overall score.",
    },
    "Remediation & Masking Agent": {
      input: "Findings, risk score, classifications, and sample-safe examples.",
      output: "Masking decisions, remediation recommendations, and report-ready summary.",
    },
  };
  return handoffs[name] || {
    input: "Previous AI agent output.",
    output: "Next AI agent input.",
  };
}

function renderSelectedAgentDetail(events, debugByName) {
  rememberDetailScrollPositions();
  const event = events.find((item) => item.name === state.selectedAgentName);
  if (!event) {
    els.agentDetailPanel.innerHTML = `
      <div class="empty-detail">
        <b>Select an agent card</b>
        <p>Open one card to inspect the prompt, data handoff, timing, fallback status, and validation details for that step.</p>
      </div>
    `;
    return;
  }
  const debug = debugByName.get(event.name);
  const payload = agentPayloadSummary(event.name, debug);
  const value = agentValueSummary(event.name);
  const conversation = debug?.conversation || [];
  const displayStatus = workflowDisplayStatus(event);
  els.agentDetailPanel.innerHTML = `
    <div class="panel-heading">
      <div>
        <h3>${escapeHtml(displayAgentName(event.name))}</h3>
        <span class="muted-text">${escapeHtml(event.current_task || "Waiting")}</span>
      </div>
      <span class="badge ${workflowBadgeClass(displayStatus)}">${escapeHtml(displayStatus === "warning" ? "completed with warning" : displayStatus)}</span>
    </div>
    ${renderAgentWarnings(event)}
    <h4>Data Handoff</h4>
    <div class="handoff-grid">
      <div>
        <b>Input from previous step</b>
        <p>${escapeHtml(payload.input)}</p>
      </div>
      <div>
        <b>Output to next step</b>
        <p>${escapeHtml(payload.output)}</p>
      </div>
      <div>
        <b>Timing</b>
        <p>${escapeHtml(agentTimingText(event, debug))}</p>
      </div>
    </div>
    ${renderPolicyRulesPreview(event, debug)}
    ${renderSignalApplicationPreview(event, debug)}
    ${renderLlmNormalizationPreview(event, debug)}
    ${renderPromptPreview(event, debug)}
    ${renderLlmPayloadPreview(event, debug)}
    ${renderLlmResponsePreview(event, debug)}
    <h4>Agent Role</h4>
    <div class="agent-value-grid">
      <div>
        <b>Guardrails and tools</b>
        <p>${escapeHtml(value.deterministic)}</p>
      </div>
      <div>
        <b>AI work</b>
        <p>${escapeHtml(value.agentic)}</p>
      </div>
      <div>
        <b>Data product</b>
        <p>${escapeHtml(value.product)}</p>
      </div>
    </div>
    ${conversation.length ? `
      <h4>Prompt And LLM Call</h4>
      <div class="conversation-list compact">
        ${conversation.map((turn) => `
          <section class="conversation-turn">
            <span>${escapeHtml(turn.role || "trace")}</span>
            <h4>${escapeHtml(turn.title || "Trace")}</h4>
            ${renderTurnContent(turn.content)}
          </section>
        `).join("")}
      </div>
    ` : renderNoConversationMessage(event)}
  `;
  restoreDetailScrollPositions();
  bindDetailScrollBoxes();
}

function renderLlmNormalizationPreview(event, debug) {
  const notes = debug?.output?.llm_normalization_notes || [];
  if (!notes.length) {
    return "";
  }
  return `
    <h4>LLM Output Normalization</h4>
    <section class="prompt-preview">
      <div class="prompt-preview-heading">
        <span>${escapeHtml(`${notes.length} repair note${notes.length === 1 ? "" : "s"}`)}</span>
        <small>Recoverable model-output issues fixed before validation</small>
      </div>
      <ul class="compact-warning-list">
        ${notes.slice(0, 8).map((note) => `<li class="warning-item">${escapeHtml(note)}</li>`).join("")}
      </ul>
    </section>
  `;
}

function renderPolicyRulesPreview(event, debug) {
  const inventory = debug?.output?.rule_inventory;
  if (!event.name.includes("Policy") || !inventory) {
    return "";
  }
  const payload = {
    regex_rules: inventory.regex_rule_details || inventory.examples?.filter((rule) => rule.type === "regex") || [],
    keyword_rules: inventory.keyword_rule_details || inventory.examples?.filter((rule) => rule.type === "keyword") || [],
    category_regex_mappings: inventory.category_regex_mappings || [],
  };
  return `
    <h4>Generated Detection Rules</h4>
    <section class="prompt-preview">
      <div class="prompt-preview-heading">
        <span>${escapeHtml(`${inventory.total_detection_rules || 0} detection rules`)}</span>
        <small>${escapeHtml(`${(payload.regex_rules || []).length} regex / ${(payload.keyword_rules || []).length} keyword rules shown`)}</small>
      </div>
      <pre class="prompt-block scrollbox" data-scroll-key="${escapeHtml(`${event.name}:policy-rules`)}" tabindex="0">${escapeHtml(JSON.stringify(payload, null, 2))}</pre>
    </section>
  `;
}

function renderSignalApplicationPreview(event, debug) {
  const summary = debug?.output?.deterministic_signal_summary;
  if (!event.name.includes("Discovery") || !summary) {
    return "";
  }
  const payload = {
    regex_rules_available: summary.regex_rules_available || [],
    regex_matches: summary.regex_matches || {},
    keyword_matches: summary.keyword_matches || {},
    columns_with_signals: summary.columns_with_signals || 0,
    column_signal_examples: summary.column_signal_examples || [],
  };
  return `
    <h4>Rule Application Summary</h4>
    <section class="prompt-preview">
      <div class="prompt-preview-heading">
        <span>Deterministic signal tool output</span>
        <small>${escapeHtml(`${payload.columns_with_signals} columns received policy/schema signals`)}</small>
      </div>
      <pre class="prompt-block scrollbox" data-scroll-key="${escapeHtml(`${event.name}:signal-summary`)}" tabindex="0">${escapeHtml(JSON.stringify(payload, null, 2))}</pre>
    </section>
  `;
}

function renderLlmResponsePreview(event, debug) {
  const response = extractLlmResponse(debug);
  const metrics = debug?.metrics || {};
  const attempted = Boolean(metrics.llm_attempted);
  let status = "No LLM response captured for this run yet.";
  if (response.available) {
    status = response.label;
  } else if (event.status === "running" && attempted) {
    status = "Waiting for provider response...";
  } else if (debug?.fallback_used || debug?.error || debug?.output?.llm_error) {
    status = "No schema-valid LLM response was available; see warning/error below.";
  } else if (!attempted) {
    status = llmNoCallStatus(event, debug);
  }
  return `
    <h4>LLM Response</h4>
    <section class="prompt-preview">
      <div class="prompt-preview-heading">
        <span>${escapeHtml(response.available ? "Parsed JSON response" : "Response status")}</span>
        <small>${escapeHtml(status)}</small>
      </div>
      ${response.available ? `<pre class="prompt-block scrollbox" data-scroll-key="${escapeHtml(`${event.name}:response`)}" tabindex="0">${escapeHtml(JSON.stringify(response.value, null, 2))}</pre>` : `<p class="muted-text">${escapeHtml(status)}</p>`}
    </section>
  `;
}

function renderLlmPayloadPreview(event, debug) {
  const output = debug?.output || {};
  const payload = output.llm_payload_preview || output.llm_payload_previews;
  if (!payload) {
    return "";
  }
  return `
    <h4>LLM Context Sent</h4>
    <section class="prompt-preview">
      <div class="prompt-preview-heading">
        <span>Prompt user payload preview</span>
        <small>Policy handoff, prior agent output, profiles, findings, or report context sent with the system prompt</small>
      </div>
      <pre class="prompt-block scrollbox" data-scroll-key="${escapeHtml(`${event.name}:payload`)}" tabindex="0">${escapeHtml(JSON.stringify(payload, null, 2))}</pre>
    </section>
  `;
}

function extractLlmResponse(debug) {
  const output = debug?.output || {};
  if (output.llm_response !== undefined && output.llm_response !== null) {
    return { available: true, label: "Response returned by the selected LLM and parsed as JSON.", value: output.llm_response };
  }
  if (Array.isArray(output.llm_responses) && output.llm_responses.length) {
    return { available: true, label: `${output.llm_responses.length} batch response(s) returned by the selected LLM.`, value: output.llm_responses };
  }
  if (output.llm_output && Object.keys(output.llm_output).length) {
    const rejected = debug?.fallback_used || debug?.error || output.llm_error;
    return {
      available: true,
      label: rejected
        ? "Raw LLM response was captured but rejected by guardrail validation."
        : "Response returned by the selected LLM and accepted by the critic.",
      value: output.llm_output,
    };
  }
  if (output.discovery_interpretation && debug?.metrics?.llm_attempted && !debug?.fallback_used) {
    return { available: true, label: "Discovery interpretation returned by the selected LLM.", value: output.discovery_interpretation };
  }
  return { available: false, label: "", value: null };
}

function llmNoCallStatus(event, debug) {
  if (!debug) {
    if (event?.status === "pending") {
      return "This agent has not run yet.";
    }
    return "No agent debug record has been written for this step.";
  }
  if (isSkippedEvent(event)) {
    return "This branch was not taken, so no LLM call was made.";
  }
  if (debug?.metrics?.cache_hit) {
    return "No new provider call was needed because cached validated AI output was reused.";
  }
  if ((debug?.metrics?.llm_eligible_items || 0) === 0) {
    return "No LLM call was needed because this agent had no eligible review items.";
  }
  return "LLM call is missing from this agent trace; treat this as a workflow issue in required AI-agent mode.";
}

function renderPromptPreview(event, debug) {
  const promptVersion = promptVersionForAgent(event.name, debug);
  if (!promptVersion) {
    return "";
  }
  const fromTrace = (debug?.conversation || []).find((turn) => turn.role === "system" && /prompt/i.test(turn.title || ""));
  const cached = state.promptCache[promptVersion];
  const content = fromTrace?.content || cached?.content || "";
  const status = fromTrace
    ? "Captured from this run trace."
    : cached?.status === "loading"
      ? "Loading prompt from registry..."
      : cached?.status === "failed"
        ? cached.error || "Could not load prompt from registry."
        : "Loaded from active prompt registry.";
  return `
    <h4>Prompt Sent To LLM</h4>
    <section class="prompt-preview">
      <div class="prompt-preview-heading">
        <span>${escapeHtml(promptVersion)}</span>
        <small>${escapeHtml(status)}</small>
      </div>
      ${content ? `<pre class="prompt-block scrollbox" data-scroll-key="${escapeHtml(`${event.name}:prompt:${promptVersion}`)}" tabindex="0">${escapeHtml(content)}</pre>` : `<p class="muted-text">Prompt text is being loaded. Keep this card open while the agent runs.</p>`}
      <p class="muted-text">The request also appends JSON-only/schema instructions and sends the agent payload shown in the handoff/debug trace.</p>
    </section>
  `;
}

function rememberDetailScrollPositions() {
  if (!els.agentDetailPanel) {
    return;
  }
  els.agentDetailPanel.querySelectorAll(".scrollbox[data-scroll-key]").forEach((node) => {
    state.detailScrollPositions[node.dataset.scrollKey] = node.scrollTop;
  });
}

function restoreDetailScrollPositions() {
  requestAnimationFrame(() => {
    els.agentDetailPanel?.querySelectorAll(".scrollbox[data-scroll-key]").forEach((node) => {
      const saved = state.detailScrollPositions[node.dataset.scrollKey];
      if (Number.isFinite(saved)) {
        node.scrollTop = saved;
      }
    });
  });
}

function bindDetailScrollBoxes() {
  els.agentDetailPanel?.querySelectorAll(".scrollbox[data-scroll-key]").forEach((node) => {
    node.addEventListener("scroll", () => {
      state.detailScrollPositions[node.dataset.scrollKey] = node.scrollTop;
    });
    node.addEventListener("wheel", (event) => event.stopPropagation(), { passive: true });
    node.addEventListener("touchmove", (event) => event.stopPropagation(), { passive: true });
  });
}

async function ensurePromptLoaded(agentName, debug) {
  const promptVersion = promptVersionForAgent(agentName, debug);
  if (!promptVersion || state.promptCache[promptVersion]) {
    return;
  }
  state.promptCache[promptVersion] = { status: "loading", content: "" };
  try {
    const data = await getJson(`/prompts/${encodeURIComponent(promptVersion)}`);
    state.promptCache[promptVersion] = {
      status: "loaded",
      content: data.content || "",
    };
  } catch (error) {
    state.promptCache[promptVersion] = {
      status: "failed",
      content: "",
      error: error.message || "Prompt load failed.",
    };
  }
  if (state.selectedAgentName === agentName) {
    renderWorkflow();
  }
}

function promptVersionForAgent(agentName, debug) {
  if (debug?.prompt_version) {
    return debug.prompt_version;
  }
  const versions = {
    "Policy Rule Engineering Agent": "policy_rule_agent_v2.0",
    "Database Discovery Agent": "database_discovery_agent_v2.0",
    "Personal Data Classification Agent": "classification_agent_v2.0",
    "Classification Critic Agent": "classification_critic_agent_v2.0",
    "Classification Repair Agent": "classification_repair_agent_v2.0",
    "Compliance & Risk Scoring Agent": "compliance_scoring_agent_v2.0",
    "Remediation & Masking Agent": "remediation_reporting_agent_v2.0",
  };
  return versions[agentName] || "";
}

function renderAgentWarnings(event) {
  const warnings = event?.warnings || [];
  if (!warnings.length) {
    return "";
  }
  return `
    <h4>Warnings</h4>
    <ul class="warning-list compact-warning-list">
      ${warnings.map((item) => renderWarningItem(item)).join("")}
    </ul>
  `;
}

function renderNoConversationMessage(event) {
  if (isSkippedEvent(event)) {
    return `<p class="muted-text">This AI agent branch was not taken for this run.</p>`;
  }
  if (event.status === "running") {
    return `<p class="muted-text">The LLM call is in progress. Prompt, payload, timing, and outcome will appear here when the agent returns a trace.</p>`;
  }
  if (event.status === "pending") {
    return `<p class="muted-text">This agent has not started yet. Prompt and payload details will appear when the workflow reaches this step.</p>`;
  }
  return `<p class="muted-text">This agent used safe tool calls for this run. Tool records and branch decisions are available in Review & Trace.</p>`;
}

function renderFindings() {
  const filter = els.findingsFilter.value.trim().toLowerCase();
  const complianceByColumn = new Map();
  state.complianceFindings.forEach((finding) => {
    const key = `${finding.table}.${finding.column}`;
    if (!complianceByColumn.has(key) || finding.status === "needs_remediation") {
      complianceByColumn.set(key, finding);
    }
  });
  const rows = state.findings
    .map((finding) => ({ finding, compliance: complianceByColumn.get(`${finding.table}.${finding.column}`) }))
    .filter(({ finding, compliance }) => {
      if (state.findingsMode === "remediation" && compliance?.status !== "needs_remediation") {
        return false;
      }
      if (state.findingsMode === "personal" && !finding.personal_data) {
        return false;
      }
      const text = `${finding.table} ${finding.column} ${finding.category} ${compliance?.risk_level || ""} ${compliance?.status || ""}`.toLowerCase();
      return !filter || text.includes(filter);
    });

  if (!rows.length) {
    setEmptyRow(els.findingsBody, 8, "No findings match the current filter.");
    return;
  }
  els.findingsBody.replaceChildren(
    ...rows.map(({ finding, compliance }) => {
      const tr = document.createElement("tr");
      tr.className = compliance?.status === "needs_remediation" ? "highlight-row" : "";
      tr.innerHTML = `
        <td>${escapeHtml(finding.table)}</td>
        <td>${escapeHtml(finding.column)}</td>
        <td>${formatToken(finding.category)}</td>
        <td>${finding.personal_data ? "Yes" : "No"}</td>
        <td class="risk-${escapeHtml(compliance?.risk_level || "low")}">${escapeHtml(compliance?.risk_level || "low")}</td>
        <td>${Math.round((finding.confidence || 0) * 100)}%</td>
        <td>${renderFindingEvidence(finding)}</td>
        <td>${escapeHtml(compliance?.recommendation || finding.reason)}</td>
      `;
      return tr;
    })
  );
}

function renderFindingEvidence(finding) {
  const evidence = finding.evidence || {};
  const signals = evidence.deterministic_signals || [];
  const samples = evidence.sample_values || evidence.sampleValues || [];
  const sampleSummary = evidence.sample_summary || evidence.sampleSummary;
  const policySignals = evidence.policy_signals || evidence.policySignals || [];
  const details = [];
  if (evidence.data_type) {
    details.push(`Type: ${evidence.data_type}`);
  }
  if (Array.isArray(signals) && signals.length) {
    details.push(`Signals: ${signals.slice(0, 5).join(", ")}`);
  }
  if (Array.isArray(policySignals) && policySignals.length) {
    details.push(`Policy: ${policySignals.slice(0, 4).join(", ")}`);
  }
  if (Array.isArray(samples) && samples.length) {
    details.push(`Examples: ${samples.slice(0, 5).map(displayValue).join(" | ")}`);
  } else if (sampleSummary) {
    details.push(`Example summary: ${sampleSummary}`);
  }
  if (!details.length) {
    details.push("Metadata only");
  }
  return `<span class="evidence-cell">${escapeHtml(details.join(" · "))}</span>`;
}

function renderReport() {
  const score = state.report?.risk_scores?.overall_score;
  els.reportScore.textContent = score === undefined ? "--" : `${score}`;
  const band = scoreBand(score);
  els.scoreMeaning.textContent = score === undefined ? "Run a scan to interpret readiness." : `${band.label}: ${band.description}`;
  renderScoreExplainer(score);
  els.scoreBar.style.width = `${score || 0}%`;
  const remediationColumns = remediationRows();
  els.scoreDetail.innerHTML = `
    <button class="score-action" data-report-action="classified"><span>Classified columns</span><b>${state.findings.length || "--"}${state.report?.database_overview?.profiled_columns ? ` / ${state.report.database_overview.profiled_columns}` : ""}</b></button>
    <button class="score-action" data-report-action="findings"><span>Needs remediation</span><b>${remediationColumns.length || "--"}</b></button>
    <button class="score-action" data-report-action="masking"><span>Masking decisions</span><b>${state.masking.length || "--"}</b></button>
  `;
  els.scoreDetail.querySelectorAll("[data-report-action]").forEach((button) => {
    button.addEventListener("click", () => handleReportAction(button.dataset.reportAction));
  });
  if (!state.report) {
    els.reportContent.innerHTML = `<p>Run a completed scan to generate the report.</p>`;
    return;
  }
  const principleScores = state.report.risk_scores?.principle_scores || {};
  const fallbackScoreExplanations = scoreExplanationFallback(state.report.risk_scores || {});
  const scoreExplanations = {
    ...fallbackScoreExplanations,
    ...(state.report.risk_scores?.explanations || {}),
    ...(state.report.score_explanation || {}),
  };
  if (
    !scoreExplanations.overall
    || scoreExplanations.overall === "Score combines column-level personal-data risk with principle-level findings."
  ) {
    scoreExplanations.overall = fallbackScoreExplanations.overall;
  }
  const reviewSummary = state.report.human_review_summary || {};
  const reviewItems = state.reviewItems || [];
  const livePendingReviewCount = reviewItems.filter((item) => item.status === "pending").length;
  const pendingReviewCount = reviewItems.length ? livePendingReviewCount : Number(reviewSummary.pending_count ?? 0);
  const executiveSummary = normalizeHumanReviewSummary(state.report.executive_summary, pendingReviewCount);
  const reviewExamples = Array.isArray(reviewSummary.examples) && reviewSummary.examples.length
    ? reviewSummary.examples
    : reviewItems.slice(0, 8).map((item) => ({
      table: item.table,
      column: item.column,
      category: item.proposed_output?.category,
      confidence: item.proposed_output?.confidence,
    }));
  const reportWarnings = state.report.llm_warnings || [];
  const statusWarnings = state.status?.warnings || [];
  const llmWarnings = [...new Set((reportWarnings.length ? reportWarnings : statusWarnings).filter(Boolean))];
  els.reportContent.innerHTML = `
    <section class="report-hero">
      <div>
        <span>Active Policy</span>
        <h2>${escapeHtml(state.report.active_policy_pack)}</h2>
        <p>${highlightReportNumbers(executiveSummary)}</p>
      </div>
      <div class="report-metrics">
        <span><b>${escapeHtml(displayValue(score))}</b>Overall score</span>
        <button type="button" class="report-metric-action" data-report-action="review"><b>${pendingReviewCount}</b>Human review</button>
        <span><b>${state.complianceFindings.length}</b>Findings</span>
        <span><b>${state.masking.length}</b>Masking decisions</span>
      </div>
    </section>
    <h3>Human Review</h3>
    ${pendingReviewCount ? `
      <p><b>${pendingReviewCount}</b> classification decisions require human review before the score should be treated as final.</p>
      <button type="button" class="ghost-button inline-report-action" data-report-action="review">Open Review & Trace</button>
      <ul>${reviewExamples.slice(0, 6).map((item) => `<li><strong>${escapeHtml(item.table || "--")}.${escapeHtml(item.column || "--")}</strong>: ${escapeHtml(formatToken(item.category || "--"))} at confidence <strong>${escapeHtml(displayValue(item.confidence))}</strong></li>`).join("")}</ul>
    ` : "<p>No pending human-review classification items.</p>"}
    ${llmWarnings.length ? `
      <h3>LLM Warnings</h3>
      <ul class="warning-list">${llmWarnings.map((item) => renderWarningItem(item)).join("")}</ul>
    ` : ""}
    <h3>Score Calculation</h3>
    <ul>
      ${["overall", "column_score_method", "principle_score_method"].map((key) => (
        scoreExplanations[key] ? `<li>${formatReportListItem(scoreExplanations[key])}</li>` : ""
      )).join("")}
    </ul>
    <h3>Principle Scores</h3>
    <ul>${Object.entries(principleScores).map(([key, value]) => `<li><strong>${formatToken(key)}:</strong> <strong class="report-number">${value}/100</strong>${scoreExplanations[key] ? ` - ${formatReportListItem(scoreExplanations[key])}` : ""}</li>`).join("")}</ul>
    <h3>Key Risks</h3>
    <ul>${(state.report.key_risks || []).map((item) => `<li>${formatReportListItem(item)}</li>`).join("") || "<li>No key risks identified.</li>"}</ul>
    <h3>Highlighted Columns</h3>
    <div class="column-chip-list">
      ${remediationColumns.slice(0, 12).map((item) => `
        <button type="button" class="column-chip" data-table="${escapeHtml(item.table)}" data-column="${escapeHtml(item.column)}">
          ${escapeHtml(item.table)}.${escapeHtml(item.column)}
          <span>${escapeHtml(item.risk_level)}</span>
        </button>
      `).join("") || "<p class=\"muted-text\">No remediation columns for this run.</p>"}
    </div>
    <h3>Recommendations</h3>
    <ul>${(state.report.remediation_actions || []).map((item) => `<li>${formatReportListItem(item)}</li>`).join("") || "<li>No action required.</li>"}</ul>
    <h3>Limitations</h3>
    <ul>${(state.report.limitations || []).map((item) => `<li>${formatReportListItem(item)}</li>`).join("")}</ul>
  `;
  els.reportContent.querySelectorAll("[data-report-action]").forEach((button) => {
    button.addEventListener("click", () => handleReportAction(button.dataset.reportAction));
  });
  els.reportContent.querySelectorAll(".column-chip").forEach((button) => {
    button.addEventListener("click", () => {
      state.findingsMode = "all";
      els.findingsFilter.value = `${button.dataset.table} ${button.dataset.column}`;
      renderFindings();
      activateTab("findings");
    });
  });
}

function renderMasking() {
  els.maskingCount.textContent = `${state.masking.length} decisions`;
  if (!state.masking.length) {
    setEmptyRow(els.maskingBody, 6, "No masking decisions available.");
    return;
  }
  els.maskingBody.replaceChildren(
    ...state.masking.map((item) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${escapeHtml(item.table)}</td>
        <td>${escapeHtml(item.column)}</td>
        <td>${escapeHtml(displayValue(item.example_before))}</td>
        <td>${escapeHtml(displayValue(item.example_after))}</td>
        <td>${formatToken(item.action)}<br><span class="muted-text">${escapeHtml(item.method)}</span></td>
        <td>${escapeHtml(item.reason)}</td>
      `;
      return tr;
    })
  );
}

function renderDebug() {
  renderReviewQueue();
  const aiDebugRecords = state.debug.filter(isAiDebugRecord);
  if (!aiDebugRecords.length) {
    els.traceSummary.innerHTML = "";
    els.debugList.innerHTML = `<div class="debug-record">No AI agent trace records yet.</div>`;
    return;
  }
  renderTraceSummary(aiDebugRecords);
  els.debugList.replaceChildren(
    ...aiDebugRecords.map((record) => {
      const div = document.createElement("article");
      div.className = "debug-record";
      const metrics = record.metrics || {};
      const assessment = record.product_assessment || {};
      const conversation = record.conversation || [];
      div.innerHTML = `
        <div class="panel-heading">
          <div>
            <h3>${escapeHtml(record.agent_name)}</h3>
            <span class="muted-text">${escapeHtml(record.prompt_version)} · ${escapeHtml(record.model)}</span>
          </div>
          <span class="badge ${record.validation_status === "failed" ? "fail" : ""}">${escapeHtml(record.validation_status)}</span>
        </div>
        ${Object.keys(metrics).length ? `
          <div class="metric-row">
            <span><b>LLM</b>${metrics.llm_attempted ? "Attempted" : metrics.llm_available ? "Available" : "Not used"}</span>
            <span><b>Deadline</b>${displayValue(metrics.llm_deadline_seconds)}s</span>
            <span><b>Elapsed</b>${formatMs(metrics.llm_elapsed_ms)}</span>
            <span><b>Fallback</b>${record.fallback_used ? "Yes" : "No"}</span>
          </div>
        ` : ""}
        ${Object.keys(assessment).length ? `
          <div class="assessment-grid">
            ${["efficiency", "feasibility", "quality"].map((key) => `
              <div>
                <b>${formatToken(key)}</b>
                <p>${escapeHtml(assessment[key] || "--")}</p>
              </div>
            `).join("")}
          </div>
        ` : ""}
        ${conversation.length ? `
          <div class="conversation-list">
            ${conversation.map((turn) => `
              <section class="conversation-turn">
                <span>${escapeHtml(turn.role || "trace")}</span>
                <h4>${escapeHtml(turn.title || "Trace")}</h4>
                ${renderTurnContent(turn.content)}
              </section>
            `).join("")}
          </div>
        ` : ""}
        <details class="raw-debug">
          <summary>Raw technical payload</summary>
          <div class="debug-grid">
            <div>
              <b>Input Summary</b>
              <pre>${escapeHtml(JSON.stringify(record.input_summary, null, 2))}</pre>
            </div>
            <div>
              <b>Output</b>
              <pre>${escapeHtml(JSON.stringify(record.output, null, 2))}</pre>
            </div>
          </div>
        </details>
        <div class="debug-meta">
          <span>Retries: ${record.retry_count || 0}</span>
          <span>Fallback: ${record.fallback_used ? "used" : "not used"}</span>
          <span>${escapeHtml(record.error || "No error")}</span>
        </div>
      `;
      return div;
    })
  );
}

function isAiDebugRecord(record) {
  if (!record) {
    return false;
  }
  const hiddenNames = new Set(["Human Review Gate", "Report Agent", "Human Correction"]);
  const hiddenModels = new Set(["human-review-router", "report-finalizer", "human"]);
  return !hiddenNames.has(record.agent_name) && !hiddenModels.has(record.model);
}

function renderReviewQueue() {
  if (!els.reviewQueue) {
    return;
  }
  const pending = state.reviewItems.filter((item) => item.status === "pending");
  const visibleItems = pending.length ? pending.slice(0, 20) : state.reviewItems.slice(0, 20);
  els.reviewQueue.innerHTML = `
    <div class="panel-heading">
      <div>
        <h3>Human Review Queue</h3>
        <span class="muted-text">${pending.length} pending / ${state.reviewItems.length} total review items. Resolve these before treating the score as final.</span>
      </div>
      <div class="heading-actions">
        ${state.reviewItems.length ? `<button class="mini-button" type="button" data-review-replay="scoring" ${pending.length ? "disabled" : ""}>Replay scoring</button>` : ""}
        ${pending.length ? `<button class="mini-button" type="button" data-review-bulk="approve-visible">Approve visible</button>` : ""}
        <span class="badge ${pending.length ? "warn" : "muted"}">${pending.length ? "Review" : "Clear"}</span>
      </div>
    </div>
    ${state.reviewItems.length ? `
      <p class="muted-text">Use <b>Approve</b> when the proposed classification is right. Use <b>Mark Non-Personal</b> for obvious Northwind false positives such as product names, prices, quantities, and business-only region labels, then replay scoring when the queue is resolved.</p>
      <div class="review-list">
        ${visibleItems.map((item) => `
          <article class="review-item ${escapeHtml(item.status)}">
            <div class="review-item-main">
              <b>${escapeHtml(item.table || "--")}.${escapeHtml(item.column || "--")}</b>
              <span>${escapeHtml(formatToken(item.proposed_output?.category || "unknown"))} · confidence ${escapeHtml(displayValue(item.proposed_output?.confidence))} · ${escapeHtml(item.status)}</span>
              <p>${escapeHtml(item.reason || "No reason provided.")}</p>
              ${renderReviewEvidence(item)}
            </div>
            <div class="review-actions">
              ${item.status === "pending" ? `
                <button class="mini-button" type="button" data-review-action="approve" data-review-id="${escapeHtml(item.review_id)}">Approve</button>
                <button class="mini-button" type="button" data-review-action="non_personal" data-review-id="${escapeHtml(item.review_id)}">Mark Non-Personal</button>
              ` : ""}
              <button class="mini-button" type="button" data-review-action="open" data-table="${escapeHtml(item.table || "")}" data-column="${escapeHtml(item.column || "")}">Open Finding</button>
            </div>
          </article>
        `).join("")}
      </div>
      ${state.reviewItems.length > visibleItems.length ? `<p class="muted-text">Showing ${visibleItems.length} items. Resolve or filter findings to continue through the rest of the queue.</p>` : ""}
    ` : "<p class=\"muted-text\">No human review items for this run.</p>"}
  `;
  els.reviewQueue.querySelectorAll("[data-review-action]").forEach((button) => {
    button.addEventListener("click", () => handleReviewAction(button));
  });
  els.reviewQueue.querySelectorAll("[data-review-bulk]").forEach((button) => {
    button.addEventListener("click", () => approveVisibleReviewItems(visibleItems));
  });
  els.reviewQueue.querySelectorAll("[data-review-replay]").forEach((button) => {
    button.addEventListener("click", () => replayScoring());
  });
}

function renderReviewEvidence(item) {
  const evidence = item.evidence || {};
  const sampleValues = evidence.sample_values || evidence.sampleValues;
  const sampleSummary = evidence.sample_summary || evidence.sampleSummary;
  const signals = evidence.deterministic_signals || [];
  const policySignals = evidence.policy_signals || evidence.policySignals || [];
  const details = [];
  if (evidence.data_type) {
    details.push(`Type: ${evidence.data_type}`);
  }
  if (Array.isArray(signals) && signals.length) {
    details.push(`Signals: ${signals.slice(0, 5).join(", ")}`);
  }
  if (Array.isArray(policySignals) && policySignals.length) {
    details.push(`Policy: ${policySignals.slice(0, 4).join(", ")}`);
  }
  if (Array.isArray(sampleValues) && sampleValues.length) {
    details.push(`Examples: ${sampleValues.slice(0, 5).map(displayValue).join(" | ")}`);
  } else if (sampleSummary) {
    details.push(`Example summary: ${sampleSummary}`);
  }
  if (!details.length) {
    return "";
  }
  return `<small class="review-evidence">${escapeHtml(details.join(" · "))}</small>`;
}

async function handleReviewAction(button) {
  const action = button.dataset.reviewAction;
  if (action === "open") {
    state.findingsMode = "all";
    els.findingsFilter.value = `${button.dataset.table || ""} ${button.dataset.column || ""}`.trim();
    renderFindings();
    activateTab("findings");
    return;
  }
  const reviewId = button.dataset.reviewId;
  const item = state.reviewItems.find((candidate) => candidate.review_id === reviewId);
  if (!item) {
    showToast("Review item not found.");
    return;
  }
  const correction = action === "non_personal"
    ? {
        category: "non_personal",
        personal_data: false,
        sensitivity: "low",
        note: "Reviewer marked this as a non-personal/business-only column.",
      }
    : {};
  const status = action === "non_personal" ? "corrected" : "approved";
  await resolveReviewItem(reviewId, status, correction);
}

async function approveVisibleReviewItems(items) {
  const pending = items.filter((item) => item.status === "pending");
  if (!pending.length) {
    showToast("No visible pending review items.");
    return;
  }
  const confirmed = window.confirm(`Approve ${pending.length} visible review items as currently classified?`);
  if (!confirmed) {
    return;
  }
  setBusy(true);
  try {
    for (const item of pending) {
      await postJson(`/scans/${state.scanId}/review-items/${encodeURIComponent(item.review_id)}`, {
        status: "approved",
        correction: {},
        reviewer: "dashboard",
      });
    }
    await refreshScan();
    showToast(`Approved ${pending.length} review items.`);
  } catch (error) {
    showToast(error.message || "Could not approve review items.");
  } finally {
    setBusy(false);
  }
}

async function resolveReviewItem(reviewId, status, correction = {}) {
  if (!state.scanId) {
    showToast("Load a scan before resolving review items.");
    return;
  }
  setBusy(true);
  try {
    await postJson(`/scans/${state.scanId}/review-items/${encodeURIComponent(reviewId)}`, {
      status,
      correction,
      reviewer: "dashboard",
    });
    await refreshScan();
    showToast(status === "corrected" ? "Review item corrected." : "Review item approved.");
  } catch (error) {
    showToast(error.message || "Could not save review decision.");
  } finally {
    setBusy(false);
  }
}

async function replayScoring() {
  if (!state.scanId) {
    showToast("Load a scan before replaying scoring.");
    return;
  }
  const pending = state.reviewItems.filter((item) => item.status === "pending").length;
  if (pending) {
    showToast(`${pending} review items are still pending.`);
    return;
  }
  setBusy(true);
  try {
    const replay = await postJson(`/scans/${state.scanId}/replay`, {
      from_step: "compliance",
      prompt_version: "compliance_scoring_agent_v2.0",
    });
    await refreshScan();
    renderComparison(replay.comparison);
    showToast("Scoring and report replayed after review.");
  } catch (error) {
    showToast(error.message || "Replay scoring failed.");
  } finally {
    setBusy(false);
  }
}

function renderTraceSummary(records = state.debug.filter(isAiDebugRecord)) {
  const metrics = records.map((record) => record.metrics || {});
  const attempted = metrics.filter((item) => item.llm_attempted).length;
  const fallbacks = records.filter((record) => record.fallback_used).length;
  const elapsedValues = metrics
    .map((item) => item.llm_elapsed_ms)
    .filter((value) => Number.isFinite(value));
  const maxElapsed = elapsedValues.length ? Math.max(...elapsedValues) : null;
  const promptVersions = new Set(records.map((record) => record.prompt_version).filter(Boolean));
  els.traceSummary.innerHTML = `
    <div>
      <span>LLM Attempts</span>
      <strong>${attempted}</strong>
    </div>
    <div>
      <span>Fallbacks</span>
      <strong>${fallbacks}</strong>
    </div>
    <div>
      <span>Slowest Agent</span>
      <strong>${formatMs(maxElapsed)}</strong>
    </div>
    <div>
      <span>Prompt Versions</span>
      <strong>${promptVersions.size}</strong>
    </div>
    <div>
      <span>Branch Decisions</span>
      <strong>${state.branchDecisions.length}</strong>
    </div>
    <div>
      <span>Tool Calls</span>
      <strong>${state.toolCalls.length}</strong>
    </div>
  `;
}

function renderScoreExplainer(score) {
  if (score === undefined || !state.report?.risk_scores) {
    els.scoreExplainer.innerHTML = "";
    return;
  }
  const scores = state.report.risk_scores;
  const columnValues = Object.values(scores.column_scores || {}).map(Number);
  const principleValues = Object.values(scores.principle_scores || {}).map(Number);
  const columnAverage = average(columnValues);
  const principleAverage = average(principleValues);
  const formula = principleValues.length
    ? `round((${Math.round(columnAverage)} column average + ${Math.round(principleAverage)} principle average) / 2)`
    : `round(${Math.round(columnAverage)} column average)`;
  const impacts = remediationRows().slice(0, 5);
  els.scoreExplainer.innerHTML = `
    <b>How ${score}/100 was calculated</b>
    <p>This is a readiness/risk score for the selected processing purpose, not a legal certification.</p>
    <ul>
      <li>Column scores start at 100, then policy impact is subtracted for risky personal-data columns.</li>
      <li>Principle scores group finding impacts under policy principles such as data minimization and proper storage.</li>
      <li>Overall formula: ${escapeHtml(formula)} = ${score}/100.</li>
    </ul>
    <p>Biggest drivers: ${escapeHtml(impacts.map((item) => `${item.table}.${item.column} (${item.risk_level})`).join(", ") || "none")}.</p>
  `;
}

function scoreExplanationFallback(scores) {
  const columnValues = Object.values(scores.column_scores || {}).map(Number);
  const principleValues = Object.values(scores.principle_scores || {}).map(Number);
  const columnAverage = average(columnValues);
  const principleAverage = average(principleValues);
  const overall = scores.overall_score;
  const explanations = {
    overall: principleValues.length
      ? `Overall = round((${columnAverage.toFixed(1)} column average + ${principleAverage.toFixed(1)} principle average) / 2) = ${overall}/100.`
      : `Overall = round(${columnAverage.toFixed(1)} column average) = ${overall}/100.`,
    column_score_method: "Column scores start at 100, then policy impact is subtracted for personal-data risk; non-personal columns are scored conservatively rather than treated as legal clearance.",
    principle_score_method: "Principle scores are calculated from the average score impact of findings mapped to each PDPL principle.",
  };
  Object.entries(scores.principle_scores || {}).forEach(([key, value]) => {
    explanations[key] = `${formatToken(key)} contributes ${value}/100 to the principle average.`;
  });
  return explanations;
}

function renderWarningItem(item) {
  const text = String(item || "");
  const match = text.match(/^(LLM call failed:|LLM call was slow:|OpenRouter request failed:|OpenAI request failed:|LLM output was rejected:)/i);
  if (!match) {
    return `<li class="warning-item">${escapeHtml(text)}</li>`;
  }
  const prefix = match[1];
  const rest = text.slice(prefix.length);
  return `<li class="warning-item"><strong>${escapeHtml(prefix)}</strong>${escapeHtml(rest)}</li>`;
}

function highlightReportNumbers(text) {
  return escapeHtml(text).replace(/\b(\d+(?:\.\d+)?(?:\/100|%)?)\b/g, '<strong class="report-number">$1</strong>');
}

function formatReportListItem(item) {
  const text = String(item || "");
  const colon = text.indexOf(":");
  if (colon > 0 && colon < 80) {
    const head = text.slice(0, colon);
    const rest = text.slice(colon + 1).trim();
    return `<strong>${escapeHtml(formatToken(head))}:</strong> ${highlightReportNumbers(rest)}`;
  }
  return highlightReportNumbers(text);
}

function normalizeHumanReviewSummary(summary, pendingReviewCount) {
  const text = String(summary || "");
  if (!pendingReviewCount) {
    return text;
  }
  const decisionPhrase = pendingReviewCount === 1 ? "classification decision is" : "classification decisions are";
  const replacement = `${pendingReviewCount} ${decisionPhrase} pending human review.`;
  if (/\d+\s+classification decisions? (?:is|are|remain) pending human review\.?/i.test(text)) {
    return text.replace(/\d+\s+classification decisions? (?:is|are|remain) pending human review\.?/i, replacement);
  }
  if (!/human review/i.test(text)) {
    return `${text} ${replacement}`.trim();
  }
  return text;
}

function handleReportAction(action) {
  if (action === "review") {
    activateTab("debug");
    els.reviewQueue?.scrollIntoView({ behavior: "smooth", block: "start" });
    return;
  }
  if (action === "masking") {
    activateTab("masking");
    return;
  }
  state.findingsMode = action === "findings" ? "remediation" : "all";
  els.findingsFilter.value = "";
  renderFindings();
  activateTab("findings");
}

function remediationRows() {
  const byColumn = new Map();
  state.complianceFindings.forEach((finding) => {
    const key = `${finding.table}.${finding.column}`;
    if (!byColumn.has(key) || finding.status === "needs_remediation") {
      byColumn.set(key, finding);
    }
  });
  return Array.from(byColumn.values())
    .filter((finding) => finding.status === "needs_remediation")
    .sort((a, b) => riskRank(b.risk_level) - riskRank(a.risk_level));
}

function riskRank(risk) {
  return { critical: 4, high: 3, medium: 2, low: 1 }[risk] || 0;
}

function agentPayloadSummary(agentName, debug) {
  const output = debug?.output || {};
  if (agentName.includes("Validation Gate")) {
    return {
      input: "Structured output from the previous agent.",
      output: "Validation result and routing decision for the next LangGraph node.",
    };
  }
  if (agentName.includes("Policy")) {
    const rules = output.rule_inventory || {};
    return {
      input: "Default Saudi PDPL policy source brief plus the approved default pack used as schema/reference fallback.",
      output: `${output.generation_mode || "policy_pack"}: ${rules.total_detection_rules || 0} detection rules prepared, including ${rules.regex_rules || 0} regex rules, ${rules.keyword_rules || 0} keyword rules, and ${rules.data_type_rules || 0} data-type rules.`,
    };
  }
  if (agentName.includes("Profiling") || agentName.includes("Discovery")) {
    return {
      input: "Policy detection rules plus selected database connection and sample-size settings.",
      output: `${output.column_profiles || 0} column profiles with ${output.deterministic_signals || 0} policy/schema signals passed to classification.`,
    };
  }
  if (agentName.includes("Critic")) {
    return {
      input: "Validated classifications with confidence, evidence, and review flags.",
      output: "Critic decision: continue, route to repair, or create human-review items.",
    };
  }
  if (agentName.includes("Repair")) {
    return {
      input: "Invalid or low-quality classification rows rejected by validation.",
      output: "Repaired classifications or a safe human-review fallback.",
    };
  }
  if (agentName.includes("Human Review")) {
    return {
      input: "Low-confidence or unknown classifications selected by the critic.",
      output: "Review queue items that can be resolved and resumed later.",
    };
  }
  if (agentName.includes("Classification")) {
    const counts = output.category_counts || {};
    return {
      input: "Column profiles, sample evidence, keys, data types, table context, and policy categories.",
      output: `${Object.values(counts).reduce((sum, value) => sum + Number(value || 0), 0)} classifications grouped into ${Object.keys(counts).length} categories.`,
    };
  }
  if (agentName.includes("Scoring")) {
    return {
      input: "Classified columns, active policy rules, and selected processing purpose.",
      output: `${output.findings || 0} compliance findings and overall score ${output.overall_score ?? "--"}/100.`,
    };
  }
  if (agentName.includes("Remediation")) {
    return {
      input: "Findings, risk scores, classifications, policy masking recommendations, and sample values.",
      output: `${output.masking_plan_items || 0} masking decisions and preview-safe remediation recommendations.`,
    };
  }
  if (agentName.includes("Report")) {
    return {
      input: "Policy, discovery, classification, scoring, masking, branch, tool, and review artifacts.",
      output: "Concise compliance report and per-run debug artifacts.",
    };
  }
  return { input: "Waiting for input.", output: "No output yet." };
}

function agentValueSummary(agentName) {
  if (agentName.includes("Validation Gate")) {
    return {
      deterministic: "Schema checks, enum checks, confidence ranges, and invented-column rejection guard the agent handoff.",
      agentic: "The gate controls whether an agent output can move forward, retry, or stop safely.",
      product: "It makes the multi-agent workflow credible because agents cannot pass malformed or invented outputs downstream.",
    };
  }
  if (agentName.includes("Policy")) {
    return {
      deterministic: "The agent can use the policy provider, category schema, and regex compiler as bounded tools.",
      agentic: "AI reads the policy source and proposes the technical categories, keyword rules, regex rules, risk rules, and masking guidance.",
      product: "This turns a default PDPL source into an explainable technical rule pack instead of treating compliance as a fixed checklist.",
    };
  }
  if (agentName.includes("Profiling") || agentName.includes("Discovery")) {
    return {
      deterministic: "The agent is limited to approved read-only discovery tools and cannot run arbitrary SQL or modify the database.",
      agentic: "AI frames what evidence matters for PDPL classification while safe tools collect schema, samples, keys, and policy signals.",
      product: "The scan is repeatable, explainable, and does not modify the database.",
    };
  }
  if (agentName.includes("Critic")) {
    return {
      deterministic: "Confidence thresholds, known-column checks, and review routing guard the critic decision.",
      agentic: "AI-agent value is in challenging ambiguous classifications and deciding whether confidence is good enough.",
      product: "It proves this is not a blind pipeline: weak outputs can branch to repair or review.",
    };
  }
  if (agentName.includes("Repair")) {
    return {
      deterministic: "Schema and column guardrails reject malformed repairs before they can continue.",
      agentic: "AI can propose a corrected classification when the original output failed validation.",
      product: "The workflow can recover from bad model output without silently accepting it.",
    };
  }
  if (agentName.includes("Human Review")) {
    return {
      deterministic: "Review records preserve the evidence, proposed output, and resolution status.",
      agentic: "This is the human checkpoint around agent uncertainty.",
      product: "Privacy and compliance workflows need accountable review for uncertain personal-data decisions.",
    };
  }
  if (agentName.includes("Classification")) {
    return {
      deterministic: "The agent receives schema, samples, policy signals, and allowed category enums.",
      agentic: "AI adds value for ambiguous cases where column name, samples, purpose, and relationships need contextual judgment.",
      product: "This is where the app can reduce false positives and identify human-review cases.",
    };
  }
  if (agentName.includes("Scoring")) {
    return {
      deterministic: "The agent uses bounded scoring tools and validated classification inputs.",
      agentic: "AI adds value by explaining why the score matters and which policy risks dominate.",
      product: "Stakeholders get a reasoned compliance story rather than a raw score.",
    };
  }
  if (agentName.includes("Remediation")) {
    return {
      deterministic: "The agent can only produce preview-safe masking decisions; it cannot write to the source database.",
      agentic: "AI adds value by turning findings into prioritized remediation guidance and report language.",
      product: "The output becomes an action plan, not just a diagnostic table.",
    };
  }
  if (agentName.includes("Report")) {
    return {
      deterministic: "Report assembly uses completed run state and trace artifacts.",
      agentic: "AI is useful for concise language, risk framing, and remediation prioritization.",
      product: "The final output is a stakeholder-readable artifact, not just raw trace data.",
    };
  }
  return {
    deterministic: "This depends on the step.",
    agentic: "AI should only be used for interpretation or reasoning.",
    product: "The dashboard should make the step's value explicit.",
  };
}

function renderTurnContent(content) {
  if (typeof content === "string") {
    return `<pre class="prompt-block">${escapeHtml(content)}</pre>`;
  }
  if (!content || typeof content !== "object") {
    return `<p>${escapeHtml(displayValue(content))}</p>`;
  }
  return `
    <div class="payload-summary">
      ${Object.entries(content).map(([key, value]) => `
        <div>
          <b>${formatToken(key)}</b>
          <span>${escapeHtml(summarizePayloadValue(value))}</span>
        </div>
      `).join("")}
    </div>
  `;
}

function summarizePayloadValue(value) {
  if (Array.isArray(value)) {
    return `${value.length} items${value.length && typeof value[0] !== "object" ? `: ${value.slice(0, 4).join(", ")}` : ""}`;
  }
  if (value && typeof value === "object") {
    return Object.entries(value)
      .slice(0, 5)
      .map(([key, item]) => `${formatToken(key)}=${Array.isArray(item) ? item.length : item}`)
      .join(", ");
  }
  return displayValue(value);
}

function average(values) {
  if (!values.length) {
    return 0;
  }
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

function durationLabel(event) {
  if (!event?.start_time) {
    return "Not started";
  }
  const start = new Date(event.start_time).getTime();
  const end = event.end_time ? new Date(event.end_time).getTime() : Date.now();
  return formatMs(Math.max(0, end - start));
}

function agentTimingText(event, debug) {
  const base = durationLabel(event);
  const metrics = debug?.metrics || {};
  if (!metrics.llm_attempted) {
    if (!debug || event?.status === "pending") {
      return `${base} · not run yet`;
    }
    if (isSkippedEvent(event)) {
      return `${base} · branch not taken`;
    }
    if (metrics.cache_hit) {
      return `${base} · cached validated AI output reused`;
    }
    if ((metrics.llm_eligible_items || 0) === 0) {
      return `${base} · no LLM-eligible items`;
    }
    return `${base} · LLM call missing from trace`;
  }
  const elapsed = formatMs(metrics.llm_elapsed_ms);
  const deadline = metrics.llm_deadline_seconds ? `${metrics.llm_deadline_seconds}s per-call deadline` : "deadline not recorded";
  const callCount = Number(metrics.llm_call_count || debug?.output?.llm_batches || 1);
  const average = Number(metrics.llm_average_call_ms);
  if (callCount > 1) {
    const avgText = Number.isFinite(average) ? ` · avg ${formatMs(average)}` : "";
    return `${base} · LLM ${elapsed} total across ${callCount} calls${avgText} · ${deadline}`;
  }
  return `${base} · LLM ${elapsed} · ${deadline}`;
}

function shortAgentName(name) {
  return String(name || "")
    .replace("Policy Rule Engineering Agent", "Policy")
    .replace("Policy Validation Gate", "Policy Check")
    .replace("Database Profiling Service", "Profiling")
    .replace("Database Discovery Agent", "Discovery")
    .replace("Personal Data Classification Agent", "Classification")
    .replace("Classification Validation Gate", "Class Check")
    .replace("Classification Critic Agent", "Critic")
    .replace("Classification Repair Agent", "Repair")
    .replace("Human Review Gate", "Human Review")
    .replace("Compliance & Risk Scoring Agent", "Scoring")
    .replace("Scoring Validation Gate", "Score Check")
    .replace("Remediation & Masking Agent", "Masking")
    .replace("Masking Validation Gate", "Mask Check")
    .replace("Report Agent", "Report")
    .replace("Remediation, Masking & Reporting Agent", "Reporting");
}

function activateTab(tab) {
  document.querySelectorAll(".nav-item").forEach((button) => {
    button.classList.toggle("is-active", button.dataset.tab === tab);
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("is-active", panel.id === `tab-${tab}`);
  });
}

function defaultWorkflow() {
  return [
    ["Policy Rule Engineering Agent", "agent"],
    ["Database Discovery Agent", "agent"],
    ["Personal Data Classification Agent", "agent"],
    ["Classification Critic Agent", "critic"],
    ["Classification Repair Agent", "repair"],
    ["Compliance & Risk Scoring Agent", "agent"],
    ["Remediation & Masking Agent", "agent"],
  ].map(([name, kind]) => ({
    name,
    kind,
    status: "pending",
    current_task: "Waiting",
    validation_result: "not_run",
    retry_count: 0,
    output_summary: "",
  }));
}

async function getJson(url) {
  const response = await fetch(url);
  return parseJsonResponse(response);
}

async function optionalJson(url, fallback) {
  try {
    return await getJson(url);
  } catch (error) {
    console.warn(`Optional request failed: ${url}`, error);
    return fallback;
  }
}

async function postJson(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return parseJsonResponse(response);
}

async function deleteJson(url) {
  const response = await fetch(url, { method: "DELETE" });
  return parseJsonResponse(response);
}

async function parseJsonResponse(response) {
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || `Request failed with ${response.status}`);
  }
  return data;
}

function setBusy(isBusy) {
  els.startScanButton.disabled = isBusy;
  els.loadLatestScanButton.disabled = isBusy;
  els.resetPolicyCacheButton.disabled = isBusy;
  els.refreshRunButton.disabled = isBusy;
  els.scanForm.querySelectorAll("button").forEach((button) => {
    button.disabled = isBusy;
  });
}

function resetRunState() {
  state.scanId = null;
  state.scanLabel = null;
  state.status = null;
  state.summary = null;
  state.findings = [];
  state.complianceFindings = [];
  state.report = null;
  state.masking = [];
  state.debug = [];
  state.branchDecisions = [];
  state.toolCalls = [];
  state.reviewItems = [];
  state.selectedAgentName = null;
  state.findingsMode = "all";
  if (els.findingsFilter) {
    els.findingsFilter.value = "";
  }
}

function setEmptyRow(tbody, columns, message) {
  const tr = document.createElement("tr");
  tr.innerHTML = `<td class="empty-cell" colspan="${columns}">${escapeHtml(message)}</td>`;
  tbody.replaceChildren(tr);
}

function showToast(message) {
  els.toast.textContent = message;
  els.toast.classList.add("show");
  window.clearTimeout(showToast.timeout);
  showToast.timeout = window.setTimeout(() => els.toast.classList.remove("show"), 3200);
}

function sleep(ms) {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

function formatToken(value) {
  return String(value || "")
    .replaceAll("_", " ")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

function displayValue(value) {
  return value === null || value === undefined || value === "" ? "--" : String(value);
}

function formatMs(value) {
  if (!Number.isFinite(value)) {
    return "--";
  }
  if (value >= 1000) {
    return `${(value / 1000).toFixed(1)}s`;
  }
  return `${value}ms`;
}

function summarizeObject(value) {
  if (!value || typeof value !== "object") {
    return "--";
  }
  return Object.entries(value)
    .slice(0, 3)
    .map(([key, item]) => `${formatToken(key)}=${Array.isArray(item) ? item.length : item}`)
    .join(", ");
}

function shortId(value) {
  return `${value.slice(0, 8)}...`;
}

function scoreBand(score) {
  if (!Number.isFinite(score)) {
    return { label: "", description: "" };
  }
  if (score >= 90) {
    return {
      label: "Excellent",
      description: "low apparent policy risk for the selected purpose; keep evidence and monitoring in place.",
    };
  }
  if (score >= 75) {
    return {
      label: "Strong",
      description: "generally viable, but remediation and human review are still needed for highlighted columns.",
    };
  }
  if (score >= 50) {
    return {
      label: "Needs work",
      description: "material privacy risk exists; address high-impact findings before using this data.",
    };
  }
  return {
    label: "High risk",
    description: "not ready for the selected purpose without significant remediation.",
  };
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}
