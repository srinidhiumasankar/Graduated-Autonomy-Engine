/**
 * GAE Audit Timeline — audit_timeline.js
 *
 * Responsibilities (Phase 9.6 — Audit Timeline):
 *   1. Poll governance audit log history from `/execution/audit` endpoint.
 *   2. Filter by status, decision level, search term (action_id), and chronology.
 *   3. Build a scrollable vertical activity feed indicating state transitions.
 *   4. Show pagination, loading, error, and empty states.
 */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", initAuditTimeline);

  let currentPage = 1;
  const recordsPerPage = 15;

  async function initAuditTimeline() {
    const filterForm = document.getElementById("filterForm");
    const resetBtn = document.getElementById("resetFiltersBtn");
    
    // Pagination event listeners
    const prevBtn = document.getElementById("prevPageBtn");
    const nextBtn = document.getElementById("nextPageBtn");

    if (filterForm) {
      filterForm.addEventListener("submit", (e) => {
        e.preventDefault();
        currentPage = 1;
        loadAuditTimeline();
      });
    }

    if (resetBtn) {
      resetBtn.addEventListener("reset", (e) => {
        // Reset inputs on form manually to guarantee correct values
        document.getElementById("filterActionId").value = "";
        document.getElementById("filterStatus").value = "";
        document.getElementById("filterDecision").value = "";
        document.getElementById("filterSort").value = "desc";
        
        currentPage = 1;
        // Small delay to ensure clear inputs are propagated
        setTimeout(loadAuditTimeline, 50);
      });
    }

    if (prevBtn) {
      prevBtn.addEventListener("click", () => {
        if (currentPage > 1) {
          currentPage--;
          loadAuditTimeline();
        }
      });
    }

    if (nextBtn) {
      nextBtn.addEventListener("click", () => {
        currentPage++;
        loadAuditTimeline();
      });
    }

    // Set up retry button
    const retryBtn = document.getElementById("retryBtn");
    if (retryBtn) {
      retryBtn.addEventListener("click", loadAuditTimeline);
    }

    await loadAuditTimeline();
  }

  /**
   * Fetches audit history data using queries.
   */
  async function loadAuditTimeline() {
    showLoadingState();
    clearAlerts();

    const actionId = document.getElementById("filterActionId")?.value?.trim() || "";
    const statusVal = document.getElementById("filterStatus")?.value || "";
    const decisionVal = document.getElementById("filterDecision")?.value || "";
    const sortVal = document.getElementById("filterSort")?.value || "desc";

    const skip = (currentPage - 1) * recordsPerPage;
    
    // Assemble API query parameters
    const params = new URLSearchParams({
      sort_order: sortVal,
      limit: recordsPerPage + 1, // Fetch 1 extra to check if a next page exists
      skip: skip
    });

    if (actionId) params.append("action_id", actionId);
    if (statusVal) params.append("status_filter", statusVal);
    if (decisionVal) params.append("decision", decisionVal);

    try {
      const response = await fetch(`/execution/audit?${params.toString()}`);
      if (!response.ok) {
        throw new Error(`Failed to fetch audit log ledger (${response.status})`);
      }

      const rawLogs = await response.json();
      
      // Determine if a next page is available
      const hasMore = rawLogs.length > recordsPerPage;
      const displayLogs = rawLogs.slice(0, recordsPerPage);

      if (displayLogs.length === 0) {
        showEmptyState();
        updatePaginationUI(0, false);
      } else {
        renderTimeline(displayLogs);
        updatePaginationUI(displayLogs.length, hasMore);
      }
    } catch (err) {
      console.error("Audit log retrieval failed:", err);
      showErrorState(err.message || "Failed to communicate with the audit storage.");
    }
  }

  /**
   * Renders the list of audit log entry cards.
   */
  function renderTimeline(logs) {
    const container = document.getElementById("timelineContainer");
    container.innerHTML = "";

    logs.forEach((log) => {
      const eventType = log.event_type || "UNKNOWN_EVENT";
      const badgeConfig = getBadgeConfig(eventType, log.new_status);
      const formattedDate = log.created_at ? new Date(log.created_at).toLocaleString() : "n/a";
      
      const meta = log.meta || {};
      const riskScore = meta.risk_score ?? meta.overall_risk_score ?? null;
      const riskLevel = meta.risk_level ?? null;
      const decision = meta.decision ?? null;
      const policyUsed = meta.policy_used ?? null;

      // Card structure
      const itemEl = document.createElement("div");
      itemEl.className = `gae-timeline-item ${badgeConfig.class}`;
      
      // Build internal details section dynamically
      let detailsHtml = "";
      if (riskScore !== null || riskLevel || decision || policyUsed) {
        detailsHtml = `
          <div class="row g-2 mt-2 pt-2 border-top small text-secondary">
            ${riskScore !== null ? `
              <div class="col-6 col-sm-3">
                <span class="text-muted d-block" style="font-size:0.7rem">Risk Score</span>
                <strong>${riskScore}/100</strong>
              </div>
            ` : ""}
            ${riskLevel ? `
              <div class="col-6 col-sm-3">
                <span class="text-muted d-block" style="font-size:0.7rem">Risk Level</span>
                <strong>${escapeHtml(riskLevel)}</strong>
              </div>
            ` : ""}
            ${decision ? `
              <div class="col-6 col-sm-3">
                <span class="text-muted d-block" style="font-size:0.7rem">Autonomy Decision</span>
                <span class="badge bg-light text-primary border">${escapeHtml(decision)}</span>
              </div>
            ` : ""}
            ${policyUsed ? `
              <div class="col-6 col-sm-3">
                <span class="text-muted d-block" style="font-size:0.7rem">Governance Policy</span>
                <strong>${escapeHtml(policyUsed)}</strong>
              </div>
            ` : ""}
          </div>
        `;
      }

      // Check for comments or reason text
      let noteHtml = "";
      const noteText = log.message || meta.reason || meta.comments || meta.execution_message || null;
      if (noteText) {
        noteHtml = `
          <div class="bg-light p-2 rounded mt-2 border text-secondary small" style="font-family: inherit">
            ${escapeHtml(noteText)}
          </div>
        `;
      }

      itemEl.innerHTML = `
        <div class="gae-timeline-badge">
          <i class="bi ${badgeConfig.icon}"></i>
        </div>
        <div class="gae-card p-3 shadow-sm">
          <div class="d-flex justify-content-between align-items-start gap-2 flex-wrap mb-1">
            <div>
              <strong class="text-dark">${escapeHtml(formatEventName(eventType))}</strong>
              <span class="mx-1 text-muted">&bull;</span>
              <a href="/workflow?action_id=${log.action_id}" class="small text-decoration-none text-primary" style="font-family:monospace">
                ${log.action_id.substring(0, 8)}...
              </a>
            </div>
            <span class="text-muted small" style="font-size:0.75rem">${formattedDate}</span>
          </div>
          
          <div class="text-secondary small mt-1">
            <span class="text-muted">Actor:</span> <strong>${escapeHtml(log.actor)}</strong>
            <span class="mx-1 text-muted">&bull;</span>
            <span class="text-muted">Status:</span> 
            <span class="badge bg-light text-dark border">${log.previous_status ? `${escapeHtml(log.previous_status)} &rarr; ` : ""}${escapeHtml(log.new_status)}</span>
          </div>

          ${noteHtml}
          ${detailsHtml}
        </div>
      `;
      
      container.appendChild(itemEl);
    });

    document.getElementById("loadingState").classList.add("d-none");
    document.getElementById("dataState").classList.remove("d-none");
  }

  /**
   * Event Icon mappings.
   */
  function getBadgeConfig(eventType, status) {
    const statusUpper = (status || "").toUpperCase();
    
    // Default config
    let icon = "bi-journal-code";
    let cls = "gae-timeline-item--info";

    if (eventType.includes("SUBMITTED")) {
      icon = "bi-robot";
      cls = "gae-timeline-item--info";
    } else if (eventType.includes("CALCULATED")) {
      icon = "bi-shield-check";
      cls = "gae-timeline-item--info";
    } else if (eventType.includes("CONFIRMATION_CREATED")) {
      icon = "bi-hourglass-split";
      cls = "gae-timeline-item--warning";
    } else if (eventType.includes("CONFIRMATION_APPROVED") || eventType.includes("REVIEW_APPROVED")) {
      icon = "bi-check-circle-fill";
      cls = "gae-timeline-item--success";
    } else if (eventType.includes("REJECTED") || statusUpper === "CANCELLED") {
      icon = "bi-x-circle-fill";
      cls = "gae-timeline-item--danger";
    } else if (eventType.includes("REVIEW_SUBMITTED") || eventType.includes("REVIEWER_ASSIGNED")) {
      icon = "bi-shield-lock-fill";
      cls = "gae-timeline-item--warning";
    } else if (eventType.includes("STARTED")) {
      icon = "bi-gear-fill";
      cls = "gae-timeline-item--info";
    } else if (eventType.includes("COMPLETED")) {
      icon = "bi-check2-all";
      cls = "gae-timeline-item--success";
    }

    return { icon, class: cls };
  }

  /**
   * Normalizes event labels into friendly UI names.
   */
  function formatEventName(str) {
    return str
      .replace(/_/g, " ")
      .replace(/\w\S*/g, (txt) => txt.charAt(0).toUpperCase() + txt.substr(1).toLowerCase());
  }

  /** Updates pagination label buttons */
  function updatePaginationUI(itemCount, hasMore) {
    const prevBtn = document.getElementById("prevPageBtn");
    const nextBtn = document.getElementById("nextPageBtn");
    const statusText = document.getElementById("paginationStatus");

    prevBtn.disabled = currentPage === 1;
    nextBtn.disabled = !hasMore;

    const startIdx = itemCount > 0 ? (currentPage - 1) * recordsPerPage + 1 : 0;
    const endIdx = (currentPage - 1) * recordsPerPage + itemCount;

    statusText.textContent = `Showing records ${startIdx} - ${endIdx}`;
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
