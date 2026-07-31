/**
 * GAE Human Review Queue — review.js
 *
 * Responsibilities (Phase 9.5 — Human Review):
 *   1. Read the Action UUID from search parameter `action_id`.
 *   2. Load action details and human review status.
 *   3. Handle claim assignment POST via `/execution/reviews/{review_id}/assign`.
 *   4. Render modals for approve/reject confirmation with reviewer comments.
 *   5. POST decisions to existing backend endpoints with appropriate payloads.
 *   6. Handle loading, success, and error indicators.
 */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", initReview);

  let globalReviewId = null;
  let globalActionId = null;
  let globalReviewerName = null;

  // Bootstrap Modals
  let approveModalObj = null;
  let rejectModalObj = null;

  async function initReview() {
    const urlParams = new URLSearchParams(window.location.search);
    const actionId = urlParams.get("action_id")?.trim();

    // Instantiate Modals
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
        if (actionId) loadReviewData(actionId);
      });
    }

    if (!actionId) {
      showEmptyState();
      return;
    }

    globalActionId = actionId;

    // Set back-to-workflow link dynamically
    const backBtn = document.getElementById("backToWorkflowBtn");
    if (backBtn) {
      backBtn.href = `/workflow?action_id=${actionId}`;
    }

    await loadReviewData(actionId);
    setupClaimHandler();
    setupDecisionHandlers();
  }

  /**
   * Fetches required action and human review workflow metadata.
   */
  async function loadReviewData(actionId) {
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

      // 2. Fetch execution workflow review status
      const statusRes = await fetch(`/execution/actions/${actionId}/status`);
      if (!statusRes.ok) {
        throw new Error(`Failed to load execution status (${statusRes.status})`);
      }
      const workflowData = await statusRes.json();

      // Validate that this action requires human review
      const targetObj = workflowData.execution_result || workflowData.confirmation || workflowData.review || workflowData;
      const decision = targetObj.decision ?? workflowData.decision ?? actionData.decision ?? "UNKNOWN";
      const status = (workflowData.workflow_status ?? workflowData.status ?? "UNKNOWN").toUpperCase();

      if (decision !== "HUMAN_REVIEW" && !status.includes("REVIEW")) {
        throw new Error(`This action has decision level '${decision}' and does not require Human Review.`);
      }

      const isFinalized = status.includes("APPROVED") || status.includes("REJECTED") || status === "EXECUTED";
      globalReviewId = targetObj.review_id || workflowData.review_id;
      if (!globalReviewId && !isFinalized) {
        throw new Error("No pending human review ID could be resolved for this workflow action.");
      }

      globalReviewerName = targetObj.reviewer_name || null;

      // Render details
      renderReviewView(actionData, workflowData);
    } catch (err) {
      console.error("Review load error:", err);
      showErrorState(err.message || "Failed to load action review details.");
    }
  }

  /**
   * Renders details and reviewer state options.
   */
  function renderReviewView(action, workflow) {
    // A. Metadata Summary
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
    const reason = targetObj.reason ?? workflow.message ?? "Blocked by high-risk policy threshold constraints.";

    document.getElementById("viewRiskScore").textContent = riskScore;
    document.getElementById("viewRecommendation").textContent = recommendation;
    document.getElementById("viewPolicyName").textContent = policyName;
    document.getElementById("viewReason").textContent = reason;

    // Reset reviewer panel
    document.getElementById("reviewerUnassignedState").classList.add("d-none");
    document.getElementById("reviewerActiveState").classList.add("d-none");
    document.getElementById("reviewFinalizedState").classList.add("d-none");

    const flowStatus = (workflow.workflow_status ?? workflow.status ?? "UNKNOWN").toUpperCase();

    if (flowStatus.includes("APPROVED") || flowStatus.includes("REJECTED")) {
      // Finalized Review State
      renderFinalizedState(flowStatus, targetObj);
    } else if (!globalReviewerName) {
      // Unassigned Review State
      document.getElementById("reviewerUnassignedState").classList.remove("d-none");
    } else {
      // Assigned Active Review State
      document.getElementById("viewAssignedReviewer").textContent = globalReviewerName;
      document.getElementById("reviewerActiveState").classList.remove("d-none");
    }

    // Toggle panels
    document.getElementById("loadingState").classList.add("d-none");
    document.getElementById("dataState").classList.remove("d-none");
  }

  /**
   * Renders the finalized state details.
   */
  function renderFinalizedState(status, targetObj) {
    const stateEl = document.getElementById("reviewFinalizedState");
    const badgeContainer = document.getElementById("finalizedBadgeContainer");
    const detailsEl = document.getElementById("finalizedDetailsText");

    stateEl.classList.remove("d-none");

    let badgeHtml = "";
    let reviewer = targetObj.reviewer_name || "n/a";
    let comments = targetObj.comments || "No reviewer comments provided.";

    if (status.includes("APPROVED")) {
      badgeHtml = `
        <span class="badge bg-success-subtle text-success border border-success-subtle px-3 py-2 fs-6 mb-2 d-inline-block">
          <i class="bi bi-check-circle-fill me-2"></i>Review Approved
        </span>
      `;
    } else {
      badgeHtml = `
        <span class="badge bg-danger-subtle text-danger border border-danger-subtle px-3 py-2 fs-6 mb-2 d-inline-block">
          <i class="bi bi-x-circle-fill me-2"></i>Review Rejected
        </span>
      `;
    }

    badgeContainer.innerHTML = badgeHtml;
    detailsEl.innerHTML = `
      <span class="gae-text-muted small d-block">Authorized Reviewer</span>
      <strong class="d-block text-dark mb-2">${escapeHtml(reviewer)}</strong>
      <span class="gae-text-muted small d-block mb-1">Decision Comments</span>
      <p class="text-secondary bg-light p-2 rounded border small text-start mb-0">${escapeHtml(comments)}</p>
    `;
  }

  /**
   * Reviewer claim self-assignment event listener.
   */
  function setupClaimHandler() {
    const claimForm = document.getElementById("assignReviewerForm");
    if (!claimForm) return;

    claimForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const reviewerName = document.getElementById("assignReviewerName")?.value?.trim();
      if (!reviewerName) return;

      showLoadingState();
      clearAlerts();

      try {
        const response = await fetch(`/execution/reviews/${globalReviewId}/assign`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ reviewer_name: reviewerName })
        });

        if (!response.ok) {
          const errData = await response.json().catch(() => ({}));
          throw new Error(errData.detail || `Failed to claim review request (${response.status})`);
        }

        showAlert("success", `Review successfully claimed by reviewer '${reviewerName}'.`);
        
        if (globalActionId) {
          await loadReviewData(globalActionId);
        }
      } catch (err) {
        console.error("Assignment error:", err);
        showAlert("danger", `Claim failed: ${err.message}`);
        
        document.getElementById("loadingState").classList.add("d-none");
        document.getElementById("dataState").classList.remove("d-none");
      }
    });
  }

  /**
   * Action Approval & Rejection decision triggers.
   */
  function setupDecisionHandlers() {
    const approveBtn = document.getElementById("approveReviewBtn");
    const rejectBtn = document.getElementById("rejectReviewBtn");

    if (approveBtn) {
      approveBtn.addEventListener("click", () => {
        const comments = document.getElementById("reviewComments")?.value?.trim() || "";
        document.getElementById("approveCommentsText").textContent = comments || "None";
        if (approveModalObj) approveModalObj.show();
      });
    }

    if (rejectBtn) {
      rejectBtn.addEventListener("click", () => {
        const comments = document.getElementById("reviewComments")?.value?.trim() || "";
        document.getElementById("rejectCommentsText").textContent = comments || "None";
        if (rejectModalObj) rejectModalObj.show();
      });
    }

    // Modal confirm action submissions
    const confirmApproveSubmit = document.getElementById("confirmApproveSubmit");
    if (confirmApproveSubmit) {
      confirmApproveSubmit.addEventListener("click", async () => {
        if (approveModalObj) approveModalObj.hide();
        const comments = document.getElementById("reviewComments")?.value?.trim() || "";
        await submitReviewDecision(true, comments);
      });
    }

    const confirmRejectSubmit = document.getElementById("confirmRejectSubmit");
    if (confirmRejectSubmit) {
      confirmRejectSubmit.addEventListener("click", async () => {
        if (rejectModalObj) rejectModalObj.hide();
        const comments = document.getElementById("reviewComments")?.value?.trim() || "";
        await submitReviewDecision(false, comments);
      });
    }
  }

  /**
   * Dispatches the review decision payload.
   */
  async function submitReviewDecision(isApprove, comments) {
    showLoadingState();
    clearAlerts();

    const actionWord = isApprove ? "approve" : "reject";
    const endpoint = `/execution/reviews/${globalReviewId}/${actionWord}`;
    const payload = {
      reviewer_name: globalReviewerName,
      comments: comments || null
    };

    try {
      const response = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });

      if (!response.ok) {
        const errData = await response.json().catch(() => ({}));
        throw new Error(errData.detail || `Failed to submit review decision (${response.status})`);
      }

      showAlert(
        "success",
        isApprove
          ? `Action review approved successfully. Execution initiated.`
          : `Action review rejected. Execution canceled.`
      );

      // Reload
      if (globalActionId) {
        await loadReviewData(globalActionId);
      }
    } catch (err) {
      console.error(`Review decision error (${actionWord}):`, err);
      showAlert("danger", `Decision submission failed: ${err.message}`);
      
      document.getElementById("loadingState").classList.add("d-none");
      document.getElementById("dataState").classList.remove("d-none");
    }
  }

  // State utility view toggles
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
