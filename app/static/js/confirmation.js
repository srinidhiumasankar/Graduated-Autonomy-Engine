/**
 * GAE Confirmation Dashboard — confirmation.js
 *
 * Responsibilities (Phase 9.4 — User Confirmation):
 *   1. Extract query parameter `action_id`.
 *   2. Load action details and confirmation status.
 *   3. Listen for approve/reject events, prompting with Bootstrap modals.
 *   4. POST decisions to existing backend endpoints with appropriate payloads.
 *   5. Show loading, success, and error notifications.
 */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", initConfirmation);

  let confirmationId = null;
  let globalActionId = null;

  // Modals cache
  let approveModalObj = null;
  let rejectModalObj = null;

  async function initConfirmation() {
    const urlParams = new URLSearchParams(window.location.search);
    const actionId = urlParams.get("action_id")?.trim();

    // Instantiate Bootstrap Modals
    const approveModalEl = document.getElementById("approveModal");
    const rejectModalEl = document.getElementById("rejectModal");
    if (window.bootstrap) {
      if (approveModalEl) approveModalObj = new bootstrap.Modal(approveModalEl);
      if (rejectModalEl) rejectModalObj = new bootstrap.Modal(rejectModalEl);
    }

    // Set up retry button
    const retryBtn = document.getElementById("retryBtn");
    if (retryBtn) {
      retryBtn.addEventListener("click", () => {
        if (actionId) loadConfirmationData(actionId);
      });
    }

    if (!actionId) {
      showEmptyState();
      return;
    }

    globalActionId = actionId;

    // Set back-to-workflow button dynamically
    const backBtn = document.getElementById("backToWorkflowBtn");
    if (backBtn) {
      backBtn.href = `/workflow?action_id=${actionId}`;
    }

    await loadConfirmationData(actionId);
    setupDecisionHandlers();
  }

  /**
   * Fetches required action and workflow confirmation metadata.
   */
  async function loadConfirmationData(actionId) {
    showLoadingState();
    clearAlerts();

    try {
      // 1. Fetch action model data
      const actionRes = await fetch(`/actions/${actionId}`);
      if (!actionRes.ok) {
        throw new Error(
          actionRes.status === 404
            ? "Action metadata not found."
            : `Failed to retrieve action metadata (${actionRes.status})`
        );
      }
      const actionData = await actionRes.json();

      // 2. Fetch execution workflow confirmation status
      const statusRes = await fetch(`/execution/actions/${actionId}/status`);
      if (!statusRes.ok) {
        throw new Error(`Failed to load execution status (${statusRes.status})`);
      }
      const workflowData = await statusRes.json();
      console.log("FULL RESPONSE", workflowData);

      // Validate that this action requires confirmation
      const targetObj = workflowData.execution_result || workflowData.confirmation || workflowData.review || workflowData;
      const decision = targetObj.decision ?? workflowData.decision ?? actionData.decision ?? "UNKNOWN";
      const status = (workflowData.workflow_status ?? workflowData.status ?? "UNKNOWN").toUpperCase();

      if (decision !== "USER_CONFIRMATION" && !status.includes("CONFIRMATION")) {
        throw new Error(`This action has decision level '${decision}' and does not require User Confirmation.`);
      }

      const isFinalized = status.includes("APPROVED") || status.includes("REJECTED") || status === "EXECUTED";
      confirmationId = targetObj.confirmation_id || targetObj.id || workflowData.confirmation_id || workflowData.id;
      console.log("confirmationId =", confirmationId);
      if (!confirmationId && !isFinalized) {
        throw new Error("No pending confirmation ID could be resolved for this workflow action.");
      }

      // Render the details
      renderConfirmationView(actionData, workflowData);
    } catch (err) {
      console.error("Confirmation load error:", err);
      showErrorState(err.message || "Failed to load action details.");
    }
  }

  /**
   * Renders details and confirmation properties.
   */
  function renderConfirmationView(action, workflow) {
    // A. Metadata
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

    const targetObj = workflow.execution_result || workflow.confirmation || workflow.review || workflow;
    const riskScore = targetObj.risk_score ?? targetObj.overall_risk_score ?? action.overall_risk_score ?? 0;
    const recommendation = targetObj.recommendation ?? action.recommendation ?? "No recommendation available.";
    const policyName = targetObj.policy_used ?? action.policy_used ?? "default_policy.yaml";
    const reason = targetObj.reason ?? workflow.message ?? "Pausing execution due to Medium-risk policy checks.";

    document.getElementById("viewRiskScore").textContent = riskScore;
    document.getElementById("viewRecommendation").textContent = recommendation;
    document.getElementById("viewPolicyName").textContent = policyName;
    document.getElementById("viewReason").textContent = reason;

    // Check if it's already finalized
    const flowStatus = (workflow.workflow_status ?? workflow.status ?? "UNKNOWN").toUpperCase();
    if (flowStatus.includes("APPROVED") || flowStatus.includes("REJECTED")) {
      renderFinalizedState(flowStatus, targetObj);
    } else {
      // Show action buttons
      document.getElementById("decisionButtonContainer").classList.remove("d-none");
      document.getElementById("decisionStatusMessage").classList.add("d-none");
    }

    // Toggle cards
    document.getElementById("loadingState").classList.add("d-none");
    document.getElementById("dataState").classList.remove("d-none");
  }

  /**
   * Renders the confirmation if it is already approved or rejected.
   */
  function renderFinalizedState(status, targetObj) {
    document.getElementById("decisionButtonContainer").classList.add("d-none");
    const statusMsgEl = document.getElementById("decisionStatusMessage");
    statusMsgEl.classList.remove("d-none");

    if (status.includes("APPROVED")) {
      statusMsgEl.innerHTML = `
        <div class="alert alert-success d-flex align-items-center justify-content-center gap-2 mb-0 py-2 border-success-subtle">
          <i class="bi bi-check-circle-fill"></i>
          <span><strong>Action Approved:</strong> Simulated execution executed.</span>
        </div>
      `;
    } else {
      statusMsgEl.innerHTML = `
        <div class="alert alert-secondary d-flex align-items-center justify-content-center gap-2 mb-0 py-2 border-secondary-subtle">
          <i class="bi bi-x-circle-fill"></i>
          <span><strong>Action Rejected:</strong> Execution canceled.</span>
        </div>
      `;
    }
  }

  /**
   * Modals and Submit Event Listeners.
   */
  function setupDecisionHandlers() {
    const approveBtn = document.getElementById("approveBtn");
    const rejectBtn = document.getElementById("rejectBtn");

    if (approveBtn) {
      approveBtn.addEventListener("click", () => {
        if (approveModalObj) approveModalObj.show();
      });
    }

    if (rejectBtn) {
      rejectBtn.addEventListener("click", () => {
        if (rejectModalObj) rejectModalObj.show();
      });
    }

    // Modal forms submission
    const approveForm = document.getElementById("approveForm");
    if (approveForm) {
      approveForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const actor = document.getElementById("approveActor")?.value?.trim();
        if (!actor) return;

        if (approveModalObj) approveModalObj.hide();
        await submitConfirmationDecision(true, { actor });
      });
    }

    const rejectForm = document.getElementById("rejectForm");
    if (rejectForm) {
      rejectForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const actor = document.getElementById("rejectActor")?.value?.trim();
        const reason = document.getElementById("rejectReason")?.value?.trim();

        if (!actor || !reason || reason.length < 5) {
          rejectForm.classList.add("was-validated");
          return;
        }

        if (rejectModalObj) rejectModalObj.hide();
        await submitConfirmationDecision(false, { actor, reason });
      });
    }
  }

  /**
   * Performs the HTTP request to approve or reject the confirmation.
   */
  async function submitConfirmationDecision(isApprove, payload) {
    if (!confirmationId || confirmationId === "undefined" || confirmationId === "null") {
      showAlert("danger", "Invalid confirmation ID. Decision cannot be submitted.");
      console.error("Decision submission blocked: confirmationId is invalid:", confirmationId);
      return;
    }

    showLoadingState();
    clearAlerts();
    
    const actionWord = isApprove ? "approve" : "reject";
    console.log("Submitting confirmation ID:", confirmationId);
    const endpoint = `/execution/confirmations/${confirmationId}/${actionWord}`;

    try {
      const response = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });

      if (!response.ok) {
        const errData = await response.json().catch(() => ({}));
        throw new Error(errData.detail || `Failed to submit confirmation decision (${response.status})`);
      }

      // Success
      showAlert(
        "success",
        isApprove
          ? `Confirmation approved successfully. Redirecting to decision dashboard...`
          : `Confirmation rejected. Action execution canceled. Redirecting to decision dashboard...`
      );

      // Transition directly to the completed execution/workflow state
      setTimeout(() => {
        if (globalActionId) {
          window.location.href = `/workflow?action_id=${globalActionId}`;
        }
      }, 1500);
    } catch (err) {
      console.error(`Error during confirmation ${actionWord}:`, err);
      showAlert("danger", `Decision submission failed: ${err.message}`);

      // Return to showing buttons & details
      document.getElementById("loadingState").classList.add("d-none");
      document.getElementById("dataState").classList.remove("d-none");
    }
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

  function showAlert(type, message) {
    const alertContainer = document.getElementById("alertContainer");
    if (!alertContainer) return;
    const cfg = {
      success: { icon: "bi-check-circle-fill", title: "Success" },
      danger: { icon: "bi-exclamation-triangle-fill", title: "Error" }
    };
    const { icon, title } = cfg[type] ?? { icon: "bi-info-circle-fill", title: "Notice" };
    alertContainer.innerHTML = `
      <div class="gae-alert gae-alert--${type}" role="alert">
        <i class="bi ${icon} gae-alert__icon"></i>
        <div class="gae-alert__body">
          <div class="gae-alert__title">${title}</div>
          <div class="gae-alert__message">${escapeHtml(message)}</div>
        </div>
        <button class="gae-alert__close" aria-label="Dismiss" onclick="this.closest('.gae-alert').remove()">
          <i class="bi bi-x-lg"></i>
        </button>
      </div>
    `;
    alertContainer.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function clearAlerts() {
    const alertContainer = document.getElementById("alertContainer");
    if (alertContainer) alertContainer.innerHTML = "";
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
