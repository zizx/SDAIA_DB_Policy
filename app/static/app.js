const state = {
  scanId: null,
  scanLabel: null,
  status: null,
  findings: [],
  complianceFindings: [],
  report: null,
  masking: [],
  debug: [],
  selectedAgentName: null,
  findingsMode: "all",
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
};

document.querySelectorAll(".nav-item").forEach((button) => {
  button.addEventListener("click", () => activateTab(button.dataset.tab));
});

els.scanForm.addEventListener("submit", (event) => {
  event.preventDefault();
  startScan();
});

els.startScanButton.addEventListener("click", () => startScan());
els.loadDemoButton.addEventListener("click", () => {
  els.databaseSelect.value = "demo_northwind";
  checkDatabaseSelection();
  startScan();
});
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
els.scoreHelpButton.addEventListener("click", () => {
  els.scoreExplainer.classList.toggle("show");
});

init();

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
    const status = await getJson("/database/postgres/status");
    if (status.connection_ok) {
      notice.className = "db-notice show ok";
      notice.textContent = `PostgreSQL is reachable: ${status.configured.database} on ${status.configured.host}:${status.configured.port}.`;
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
    if (status.available) {
      notice.className = "db-notice show ok";
      notice.textContent = `AI agent mode is enabled with ${status.provider} / ${status.model}. Deadline: ${status.timeout_seconds}s per LLM call; policy extraction can use ${status.policy_timeout_seconds || status.timeout_seconds}s. Policy cache entries: ${status.policy_cache_entries || 0}. Limited profile evidence may be sent to the provider.`;
      return;
    }
    notice.className = "db-notice show warn";
    notice.textContent = status.enabled
      ? "AI agent mode is enabled, but OPENAI_API_KEY is missing. Deterministic fallback will be used."
      : "AI agent mode is off. Deterministic agents will run; set PDDB_LLM_ENABLED=true and OPENAI_API_KEY to enable LLM reasoning.";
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
  for (let attempt = 0; attempt < 240; attempt += 1) {
    await refreshScan();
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
  const findings = await getJson(`/scans/${state.scanId}/findings`);
  state.findings = findings.findings || [];
  state.complianceFindings = findings.compliance_findings || [];
  const masking = await getJson(`/scans/${state.scanId}/masking-plan`);
  state.masking = masking.masking_preview?.length ? masking.masking_preview : masking.masking_plan || [];
  const debug = await getJson(`/scans/${state.scanId}/debug`);
  state.debug = debug.debug_records || [];
  try {
    state.report = await getJson(`/scans/${state.scanId}/report`);
  } catch (error) {
    state.report = null;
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
      prompt_version: "classification_agent_v1.0",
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
    showToast(`Exported ${filename}.`);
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
  els.runStatusBadge.textContent = formatToken(runStatus);
  els.runStatusBadge.className = `badge ${runStatus === "failed" ? "fail" : runStatus === "running" ? "warn" : runStatus === "idle" ? "muted" : ""}`;
}

function renderWorkflow() {
  const events = state.status?.agent_service_statuses || defaultWorkflow();
  const debugByName = new Map(state.debug.map((record) => [record.agent_name, record]));
  const completed = events.filter((event) => event.status === "completed").length;
  els.workflowCount.textContent = `${completed}/${events.length} complete`;
  els.workflowGrid.replaceChildren(
    ...events.map((event, index) => {
      const debug = debugByName.get(event.name);
      const card = document.createElement("button");
      card.type = "button";
      card.className = `workflow-card ${state.selectedAgentName === event.name ? "selected" : ""}`;
      const badgeClass = event.status === "failed" ? "fail" : event.status === "running" ? "warn" : event.status === "completed" ? "" : "muted";
      card.innerHTML = `
        <header>
          <h3>${index + 1}. ${escapeHtml(event.name)}</h3>
          <span class="badge ${badgeClass}">${escapeHtml(event.status)}</span>
        </header>
        <p>${escapeHtml(event.current_task || "Waiting")}</p>
        <div class="workflow-meta">
          <span>Validation: ${escapeHtml(event.validation_result || "not_run")}</span>
          <span>Retries: ${event.retry_count || 0}</span>
          <span>${escapeHtml(compactAgentSummary(event, debug, index))}</span>
          ${event.warnings?.length ? `<span>${escapeHtml(event.validation_result === "passed" ? "Notice" : "Warning")}: ${escapeHtml(event.warnings[0])}</span>` : ""}
          ${debug?.metrics?.llm_attempted ? `<span>LLM time: ${escapeHtml(formatMs(debug.metrics.llm_elapsed_ms))}</span>` : ""}
        </div>
        <span class="card-link">${state.selectedAgentName === event.name ? "Hide details" : "View details"}</span>
      `;
      card.addEventListener("click", () => {
        state.selectedAgentName = state.selectedAgentName === event.name ? null : event.name;
        renderWorkflow();
      });
      return card;
    })
  );
  renderSelectedAgentDetail(events, debugByName);
}

function compactAgentSummary(event, debug, index = 0) {
  if (event.error) {
    return event.error;
  }
  if (event.output_summary) {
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

function renderSelectedAgentDetail(events, debugByName) {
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
  els.agentDetailPanel.innerHTML = `
    <div class="panel-heading">
      <div>
        <h3>${escapeHtml(event.name)}</h3>
        <span class="muted-text">${escapeHtml(event.current_task || "Waiting")}</span>
      </div>
      <span class="badge ${event.status === "failed" ? "fail" : event.status === "running" ? "warn" : event.status === "completed" ? "" : "muted"}">${escapeHtml(event.status)}</span>
    </div>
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
        <p>${escapeHtml(durationLabel(event))}${debug?.metrics?.llm_attempted ? ` · LLM ${formatMs(debug.metrics.llm_elapsed_ms)} / ${debug.metrics.llm_deadline_seconds}s deadline` : ""}</p>
      </div>
    </div>
    <h4>Why This Step Exists</h4>
    <div class="agent-value-grid">
      <div>
        <b>Could this be deterministic?</b>
        <p>${escapeHtml(value.deterministic)}</p>
      </div>
      <div>
        <b>Agent value</b>
        <p>${escapeHtml(value.agentic)}</p>
      </div>
      <div>
        <b>Product value</b>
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
}

function renderNoConversationMessage(event) {
  if (event.kind === "service") {
    return `<p class="muted-text">This deterministic service gathers repeatable evidence for the agents. No LLM call is expected for this step.</p>`;
  }
  if (event.status === "running") {
    return `<p class="muted-text">The LLM call is in progress. Prompt, payload, timing, and outcome will appear here when the agent returns a trace.</p>`;
  }
  if (event.status === "pending") {
    return `<p class="muted-text">This agent has not started yet. Prompt and payload details will appear when the workflow reaches this step.</p>`;
  }
  return `<p class="muted-text">No LLM conversation trace was recorded for this agent.</p>`;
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
        <td>${escapeHtml((finding.evidence?.deterministic_signals || []).join(", ") || "metadata")}</td>
        <td>${escapeHtml(compliance?.recommendation || finding.reason)}</td>
      `;
      return tr;
    })
  );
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
    <button class="score-action" data-report-action="classified"><span>Classified columns</span><b>${state.findings.length || "--"}</b></button>
    <button class="score-action" data-report-action="findings"><span>Needs remediation</span><b>${remediationColumns.length || "--"}</b></button>
    <button class="score-action" data-report-action="masking"><span>Masking actions</span><b>${state.masking.length || "--"}</b></button>
  `;
  els.scoreDetail.querySelectorAll("[data-report-action]").forEach((button) => {
    button.addEventListener("click", () => handleReportAction(button.dataset.reportAction));
  });
  if (!state.report) {
    els.reportContent.innerHTML = `<p>Run a completed scan to generate the report.</p>`;
    return;
  }
  const principleScores = state.report.risk_scores?.principle_scores || {};
  els.reportContent.innerHTML = `
    <h2>${escapeHtml(state.report.active_policy_pack)}</h2>
    <p>${escapeHtml(state.report.executive_summary)}</p>
    <h3>Principle Scores</h3>
    <ul>${Object.entries(principleScores).map(([key, value]) => `<li>${formatToken(key)}: ${value}/100</li>`).join("")}</ul>
    <h3>Key Risks</h3>
    <ul>${(state.report.key_risks || []).map((item) => `<li>${escapeHtml(item)}</li>`).join("") || "<li>No key risks identified.</li>"}</ul>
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
    <ul>${(state.report.remediation_actions || []).map((item) => `<li>${escapeHtml(item)}</li>`).join("") || "<li>No action required.</li>"}</ul>
    <h3>Limitations</h3>
    <ul>${(state.report.limitations || []).map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>
  `;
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
  els.maskingCount.textContent = `${state.masking.length} actions`;
  if (!state.masking.length) {
    setEmptyRow(els.maskingBody, 6, "No masking actions available.");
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
  if (!state.debug.length) {
    els.traceSummary.innerHTML = "";
    els.debugList.innerHTML = `<div class="debug-record">No debug records yet.</div>`;
    return;
  }
  renderTraceSummary();
  els.debugList.replaceChildren(
    ...state.debug.map((record) => {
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

function renderTraceSummary() {
  const metrics = state.debug.map((record) => record.metrics || {});
  const attempted = metrics.filter((item) => item.llm_attempted).length;
  const fallbacks = state.debug.filter((record) => record.fallback_used).length;
  const elapsedValues = metrics
    .map((item) => item.llm_elapsed_ms)
    .filter((value) => Number.isFinite(value));
  const maxElapsed = elapsedValues.length ? Math.max(...elapsedValues) : null;
  const promptVersions = new Set(state.debug.map((record) => record.prompt_version).filter(Boolean));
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

function handleReportAction(action) {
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
  if (agentName.includes("Policy")) {
    const rules = output.rule_inventory || {};
    return {
      input: "Default Saudi PDPL policy source brief plus the approved default pack used as schema/reference fallback.",
      output: `${output.generation_mode || "policy_pack"}: ${rules.total_detection_rules || 0} detection rules prepared, including ${rules.regex_rules || 0} regex rules, ${rules.keyword_rules || 0} keyword rules, and ${rules.data_type_rules || 0} data-type rules.`,
    };
  }
  if (agentName.includes("Profiling")) {
    return {
      input: "Policy detection rules plus selected database connection and sample-size settings.",
      output: `${output.column_profiles || 0} column profiles with ${output.deterministic_signals || 0} deterministic signals passed to classification.`,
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
      output: `${output.masking_plan_items || 0} masking actions plus final report narrative.`,
    };
  }
  return { input: "Waiting for input.", output: "No output yet." };
}

function agentValueSummary(agentName) {
  if (agentName.includes("Policy")) {
    return {
      deterministic: "Validation is deterministic: schema checks, category references, and regex compilation decide whether generated rules can be used.",
      agentic: "AI reads the policy source and proposes the technical categories, keyword rules, regex rules, risk rules, and masking guidance.",
      product: "This turns a default PDPL source into an explainable technical rule pack instead of treating compliance as a fixed checklist.",
    };
  }
  if (agentName.includes("Profiling")) {
    return {
      deterministic: "Yes. DB connection, schema reads, samples, regex, keywords, and data-type signals should stay deterministic.",
      agentic: "None needed here; this service gathers evidence for later agents.",
      product: "The scan is repeatable, explainable, and does not modify the database.",
    };
  }
  if (agentName.includes("Classification")) {
    return {
      deterministic: "Obvious columns can be handled with metadata and policy signals.",
      agentic: "AI adds value for ambiguous cases where column name, samples, purpose, and relationships need contextual judgment.",
      product: "This is where the app can reduce false positives and identify human-review cases.",
    };
  }
  if (agentName.includes("Scoring")) {
    return {
      deterministic: "The numeric formula should remain deterministic once classifications and policy rules are known.",
      agentic: "AI adds value by explaining why the score matters and which policy risks dominate.",
      product: "Stakeholders get a reasoned compliance story rather than a raw score.",
    };
  }
  if (agentName.includes("Remediation")) {
    return {
      deterministic: "Masking transformations and previews should remain deterministic and safe.",
      agentic: "AI adds value by turning findings into prioritized remediation guidance and report language.",
      product: "The output becomes an action plan, not just a diagnostic table.",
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

function shortAgentName(name) {
  return String(name || "")
    .replace("Policy Rule Engineering Agent", "Policy")
    .replace("Database Profiling Service", "Profiling")
    .replace("Personal Data Classification Agent", "Classification")
    .replace("Compliance & Risk Scoring Agent", "Scoring")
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
    "Policy Rule Engineering Agent",
    "Database Profiling Service",
    "Personal Data Classification Agent",
    "Compliance & Risk Scoring Agent",
    "Remediation, Masking & Reporting Agent",
  ].map((name) => ({
    name,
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
