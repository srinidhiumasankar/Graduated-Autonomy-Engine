/**
 * GAE Decision Dashboard — workflow.js
 *
 * Responsibilities (Phase 9.3 — Decision Dashboard):
 *   1. Read the Action UUID from search parameter `action_id`.
 *   2. Load action details from `/actions/{action_id}`.
 *   3. Retrieve execution workflow status from `/execution/actions/{action_id}/status`.
 *   4. Trigger execution flow via `/execution/actions/{action_id}/execute` if not yet active.
 *   5. Visualize the policy engine risk assessment, score, recommendations, and execution decisions.
 */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", initWorkflow);

  async function initWorkflow() {
    const urlParams = new URLSearchParams(window.location.search);
    const actionId = urlParams.get("action_id")?.trim();

    // Set up search form in empty state
    const searchForm = document.getElementById("actionSearchForm");
    if (searchForm) {
      searchForm.addEventListener("submit", (e) => {
        e.preventDefault();
        const searchId = document.getElementById("searchActionId")?.value?.trim();
        if (searchId) {
          window.location.href = `/workflow?action_id=${searchId}`;
        }
      });
    }

    // Set up retry button
    const retryBtn = document.getElementById("retryBtn");
    if (retryBtn) {
      retryBtn.addEventListener("click", () => {
        if (actionId) loadWorkflowData(actionId);
      });
    }

    if (!actionId) {
      showEmptyState();
      return;
    }

    await loadWorkflowData(actionId);
  }

  /**
   * Fetches and renders all dashboard assessment data.
   */
  async function loadWorkflowData(actionId) {
    showLoadingState();

    try {
      // 1. Fetch the general action details from the main database
      const actionRes = await fetch(`/actions/${actionId}`);
      if (!actionRes.ok) {
        throw new Error(
          actionRes.status === 404
            ? "Action record not found in system."
            : `Failed to fetch action metadata (${actionRes.status})`
        );
      }
      const actionData = await actionRes.json();

      // 2. Fetch the current workflow execution status
      let workflowData = null;
      try {
        const statusRes = await fetch(`/execution/actions/${actionId}/status`);
        if (statusRes.ok) {
          const statusJson = await statusRes.json();
          // If status is NOT_FOUND, it hasn't been submitted to graduating engine yet
          if (statusJson.workflow_status === "NOT_FOUND") {
            workflowData = await triggerWorkflowExecution(actionId);
          } else {
            workflowData = statusJson;
          }
        } else if (statusRes.status === 404) {
          workflowData = await triggerWorkflowExecution(actionId);
        } else {
          throw new Error(`Execution service status error (${statusRes.status})`);
        }
      } catch (err) {
        console.warn("Could not retrieve status, attempting to trigger execute:", err);
        workflowData = await triggerWorkflowExecution(actionId);
      }

      // 3. Render unified state
      renderDashboard(actionData, workflowData);
    } catch (err) {
      console.error("Workflow initialization error:", err);
      showErrorState(err.message || "Failed to load decision data.");
    }
  }

  /**
   * Submits the action to trigger execution workflow.
   */
  async function triggerWorkflowExecution(actionId) {
    const executeRes = await fetch(`/execution/actions/${actionId}/execute`, {
      method: "POST",
      headers: { "Content-Type": "application/json" }
    });

    if (!executeRes.ok) {
      const errorJson = await executeRes.json().catch(() => ({}));
      throw new Error(
        errorJson.detail || `Policy execution trigger failed (${executeRes.status})`
      );
    }

    return await executeRes.json();
  }

  /**
   * Main render function that visualizes both model structures.
   */
  function renderDashboard(action, workflow) {
    // A. Fill Action Details Card
    document.getElementById("viewActionId").textContent = action.id ?? "n/a";
    document.getElementById("viewAgentName").textContent = action.agent_name ?? "n/a";
    document.getElementById("viewActionType").textContent = action.action_type ?? "n/a";
    document.getElementById("viewDomain").textContent = action.domain ?? "n/a";
    document.getElementById("viewRecordsAffected").textContent = action.records_affected ?? "0";
    document.getElementById("viewConfidence").textContent = action.confidence
      ? `${Math.round(action.confidence * 100)}%`
      : "n/a";
    document.getElementById("viewSubmittedBy").textContent = action.submitted_by ?? "n/a";
    document.getElementById("viewDescription").textContent = action.description ?? "No description provided.";
    
    if (action.created_at) {
      const date = new Date(action.created_at);
      document.getElementById("viewCreatedAt").textContent = date.toLocaleString();
    } else {
      document.getElementById("viewCreatedAt").textContent = "n/a";
    }

    // B. Extract and render Decision and Risk Assessments
    // Handle status formats gracefully, extract fields whether nested inside result properties or top-level.
    const resultObj = workflow.execution_result || workflow.confirmation || workflow.review || workflow;

    const riskScore = resultObj.risk_score ?? resultObj.overall_risk_score ?? action.overall_risk_score ?? 0;
    const riskLevel = resultObj.risk_level ?? action.risk_level ?? "UNKNOWN";
    const decision = resultObj.decision ?? action.decision ?? "UNKNOWN";
    const recommendation = resultObj.recommendation ?? action.recommendation ?? "No recommendation available.";
    const policyName = resultObj.policy_used ?? action.policy_used ?? "default_policy.yaml";
    const factors = resultObj.factor_breakdown ?? action.factor_breakdown ?? null;

    // Render Risk Score Circle
    const scoreValEl = document.getElementById("viewRiskScore");
    scoreValEl.textContent = riskScore;
    
    const gaugeEl = document.getElementById("scoreGauge");
    let gaugeColor = "var(--gae-brand-primary)";
    let badgeClass = "gae-badge--muted";
    
    if (riskLevel === "LOW") {
      gaugeColor = "var(--gae-success)";
      badgeClass = "gae-badge--success";
    } else if (riskLevel === "MEDIUM") {
      gaugeColor = "var(--gae-warning)";
      badgeClass = "gae-badge--warning";
    } else if (riskLevel === "HIGH") {
      gaugeColor = "var(--gae-danger)";
      badgeClass = "gae-badge--danger";
    }
    
    gaugeEl.style.setProperty("--gauge-color", gaugeColor);
    gaugeEl.style.background = `radial-gradient(circle, var(--gae-surface) 60%, transparent 60.5%),
                                conic-gradient(${gaugeColor} ${riskScore}%, var(--gae-border) ${riskScore}%)`;

    // Render Classification Badge
    const riskBadge = document.getElementById("viewRiskLevel");
    riskBadge.className = `gae-badge fs-6 px-3 py-1 ${badgeClass}`;
    riskBadge.textContent = riskLevel;

    // Render Recommendation & Policy
    document.getElementById("viewRecommendation").textContent = recommendation;
    document.getElementById("viewPolicyName").textContent = policyName;

    // Render Factor Breakdown Grid
    const factorGrid = document.getElementById("factorGrid");
    const factorCard = document.getElementById("factorBreakdownCard");
    
    if (factors && Object.keys(factors).length > 0) {
      factorCard.classList.remove("d-none");
      factorGrid.innerHTML = "";
      
      Object.entries(factors).forEach(([key, val]) => {
        const percent = Math.min(100, Math.max(0, val));
        let fillClass = "gae-progress__fill--success";
        if (percent > 35 && percent <= 70) {
          fillClass = "gae-progress__fill--warning";
        } else if (percent > 70) {
          fillClass = "gae-progress__fill--danger";
        }

        const label = formatFactorName(key);
        factorGrid.innerHTML += `
          <div class="gae-factor-card">
            <div class="gae-factor-card__header">
              <span class="gae-factor-card__name">${escapeHtml(label)}</span>
              <span class="gae-factor-card__value">${percent}%</span>
            </div>
            <div class="progress gae-progress">
              <div class="progress-bar gae-progress__fill ${fillClass}" role="progressbar" style="width: ${percent}%" aria-valuenow="${percent}" aria-valuemin="0" aria-valuemax="100"></div>
            </div>
          </div>
        `;
      });
    } else {
      factorCard.classList.add("d-none");
    }

    // C. Render Execution Flow Card
    const execCard = document.getElementById("executionCard");
    const iconEl = document.getElementById("executionCardIcon");
    
    // Reset displays
    document.getElementById("flowCompletedState").classList.add("d-none");
    document.getElementById("flowConfirmationState").classList.add("d-none");
    document.getElementById("flowReviewState").classList.add("d-none");
    document.getElementById("flowCancelledState").classList.add("d-none");

    const flowStatus = (workflow.workflow_status ?? workflow.status ?? "UNKNOWN").toUpperCase();

    if (flowStatus === "CANCELLED" || flowStatus.startsWith("REVIEW_REJECTED") || flowStatus.startsWith("CONFIRMATION_REJECTED")) {
      // Cancellation State
      execCard.style.setProperty("--flow-border-color", "var(--gae-text-muted)");
      iconEl.className = "bi bi-x-circle me-2 text-muted";
      
      const cancelText = document.getElementById("cancelReasonText");
      cancelText.textContent = resultObj.reason ?? resultObj.execution_message ?? "Action aborted by governance controls.";
      document.getElementById("flowCancelledState").classList.remove("d-none");

    } else if (decision === "AUTONOMOUS_EXECUTION" || flowStatus === "EXECUTED" || flowStatus.includes("APPROVED")) {
      // Completed / Execution state
      execCard.style.setProperty("--flow-border-color", "var(--gae-success)");
      iconEl.className = "bi bi-check2-all me-2 text-success";
      document.getElementById("flowCompletedState").classList.remove("d-none");

    } else if (decision === "USER_CONFIRMATION" || flowStatus.includes("CONFIRMATION")) {
      // Medium risk / Confirmation Required
      execCard.style.setProperty("--flow-border-color", "var(--gae-warning)");
      iconEl.className = "bi bi-person-exclamation me-2 text-warning";
      
      const confBtn = document.getElementById("goToConfirmationBtn");
      confBtn.href = `/confirmation?action_id=${action.id}`;
      confBtn.onclick = null; // Remove the click alert handler
      document.getElementById("flowConfirmationState").classList.remove("d-none");

    } else if (decision === "HUMAN_REVIEW" || flowStatus.includes("REVIEW")) {
      // High risk / Review Required
      execCard.style.setProperty("--flow-border-color", "var(--gae-danger)");
      iconEl.className = "bi bi-shield-lock me-2 text-danger";

      const revBtn = document.getElementById("goToReviewBtn");
      revBtn.href = `/review?action_id=${action.id}`;
      revBtn.onclick = null; // Remove the click alert handler
      document.getElementById("flowReviewState").classList.remove("d-none");
    }

    // Hide loader, show data
    document.getElementById("loadingState").classList.add("d-none");
    document.getElementById("dataState").classList.remove("d-none");
  }

  /** Formats underscore casing to friendly UI title */
  function formatFactorName(str) {
    return str
      .replace(/_/g, " ")
      .replace(/\w\S*/g, (txt) => txt.charAt(0).toUpperCase() + txt.substr(1).toLowerCase());
  }

  // Display toggles
  function showLoadingState() {
    document.getElementById("loadingState").classList.remove("d-none");
    document.getElementById("errorState").classList.add("d-none");
    document.getElementById("emptyState").classList.add("d-none");
    document.getElementById("dataState").classList.add("d-none");
  }

  function showEmptyState() {
    document.getElementById("loadingState").classList.add("d-none");
    document.getElementById("errorState").classList.add("d-none");
    document.getElementById("emptyState").classList.remove("d-none");
    document.getElementById("dataState").classList.add("d-none");
  }

  function showErrorState(msg) {
    document.getElementById("errorMessage").textContent = msg;
    document.getElementById("loadingState").classList.add("d-none");
    document.getElementById("errorState").classList.remove("d-none");
    document.getElementById("emptyState").classList.add("d-none");
    document.getElementById("dataState").classList.add("d-none");
  }

  function escapeHtml(value) {
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }
})();
