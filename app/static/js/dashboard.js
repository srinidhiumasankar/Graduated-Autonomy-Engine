/**
 * GAE Dashboard — dashboard.js
 *
 * Responsibilities (Phase 9.1 — Foundation only):
 *   1. Drive the live clock in the top navbar.
 *   2. Toggle the sidebar on mobile with a translucent backdrop.
 *
 * No API calls, no business logic. All backend integration happens in later phases.
 */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", initDashboard);

  function initDashboard() {
    initClock();
    initSidebarToggle();
    loadDashboardStats();
  }

  /* ── Live Clock ─────────────────────────────────────────────────────────── */

  function initClock() {
    const clockEl = document.getElementById("gaeClock");
    if (!clockEl) return;

    function tick() {
      const now = new Date();
      clockEl.textContent = now.toLocaleTimeString(undefined, {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        hour12: false,
      });
    }

    tick();
    setInterval(tick, 1000);
  }

  /* ── Mobile Sidebar Toggle ──────────────────────────────────────────────── */

  function initSidebarToggle() {
    const sidebar   = document.getElementById("gaeSidebar");
    const toggleBtn = document.getElementById("sidebarToggle");
    if (!sidebar || !toggleBtn) return;

    // Create and insert backdrop element.
    const backdrop = document.createElement("div");
    backdrop.className = "gae-sidebar-backdrop";
    backdrop.setAttribute("aria-hidden", "true");
    document.body.appendChild(backdrop);

    function openSidebar() {
      sidebar.classList.add("sidebar-open");
      backdrop.classList.add("show");
      document.body.style.overflow = "hidden"; // prevent body scroll
    }

    function closeSidebar() {
      sidebar.classList.remove("sidebar-open");
      backdrop.classList.remove("show");
      document.body.style.overflow = "";
    }

    toggleBtn.addEventListener("click", function () {
      sidebar.classList.contains("sidebar-open") ? closeSidebar() : openSidebar();
    });

    backdrop.addEventListener("click", closeSidebar);

    // Close on Escape key.
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && sidebar.classList.contains("sidebar-open")) {
        closeSidebar();
      }
    });
  }

  /* ── Load Dynamic Statistics and Activity Feed ──────────────────────────── */

  async function loadDashboardStats() {
    // Only query if elements exist on page
    if (!document.getElementById("statTotalActions")) return;

    try {
      const response = await fetch("/actions");
      if (!response.ok) {
        throw new Error(`Failed to fetch actions data list (${response.status})`);
      }
      const actions = await response.json();

      let total = actions.length;
      let low = 0;
      let medium = 0;
      let high = 0;

      let pendingConf = 0;
      let pendingRev = 0;
      let completed = 0;

      actions.forEach(action => {
        const score = action.overall_risk_score ?? 0;
        const level = (action.risk_level ?? "").toUpperCase();
        const status = (action.status ?? "").toUpperCase();

        if (level === "LOW") {
          low++;
        } else if (level === "MEDIUM") {
          medium++;
        } else if (level === "HIGH") {
          high++;
        } else {
          // Fallback based on score
          if (score <= 35) low++;
          else if (score <= 70) medium++;
          else high++;
        }

        if (status === "EXECUTED" || status === "COMPLETED" || status.includes("APPROVED")) {
          completed++;
        } else if (status === "PENDING" || status.includes("CONFIRMATION")) {
          pendingConf++;
        } else if (status.includes("REVIEW")) {
          pendingRev++;
        }
      });

      // Populate UI
      document.getElementById("statTotalActions").textContent = total;
      document.getElementById("statLowRisk").textContent = low;
      document.getElementById("statMediumRisk").textContent = medium;
      document.getElementById("statHighRisk").textContent = high;

      document.getElementById("statPendingConf").textContent = pendingConf;
      document.getElementById("statPendingReviews").textContent = pendingRev;
      document.getElementById("statCompleted").textContent = completed;

      // Risk Breakdown progress bar animation
      const lowPct = total > 0 ? Math.round((low / total) * 100) : 0;
      const medPct = total > 0 ? Math.round((medium / total) * 100) : 0;
      const highPct = total > 0 ? Math.round((high / total) * 100) : 0;

      updateProgressBar("pctLowVal", "pctLowBar", lowPct);
      updateProgressBar("pctMediumVal", "pctMediumBar", medPct);
      updateProgressBar("pctHighVal", "pctHighBar", highPct);

      // Render Recent Activity Feed (latest 6)
      const tbody = document.getElementById("recentActivityBody");
      if (tbody) {
        tbody.innerHTML = "";
        const sorted = [...actions].reverse().slice(0, 6);

        if (sorted.length === 0) {
          tbody.innerHTML = `
            <tr>
              <td colspan="6" class="text-center text-muted py-4">
                <i class="bi bi-inbox d-block fs-3 mb-2" style="color:var(--gae-text-muted)"></i>
                No actions registered in database. Use <strong>Submit Action</strong> to start.
              </td>
            </tr>
          `;
          return;
        }

        sorted.forEach(act => {
          const lvl = (act.risk_level ?? "LOW").toUpperCase();
          const stat = (act.status ?? "PENDING").toUpperCase();

          let riskClass = "gae-badge--success";
          let decText = "Auto";
          if (lvl === "MEDIUM") {
            riskClass = "gae-badge--warning";
            decText = "Confirmation";
          } else if (lvl === "HIGH") {
            riskClass = "gae-badge--danger";
            decText = "Human Review";
          }

          let statClass = "gae-badge--warning";
          if (stat === "EXECUTED" || stat === "COMPLETED" || stat.includes("APPROVED")) {
            statClass = "gae-badge--success";
          } else if (stat === "CANCELLED" || stat.includes("REJECTED")) {
            statClass = "gae-badge--muted";
          }

          const shortId = act.id ? act.id.substring(0, 8) : "n/a";

          tbody.innerHTML += `
            <tr>
              <td>
                <a href="/workflow?action_id=${act.id}" class="gae-code text-decoration-none text-primary" style="font-family:monospace">
                  ${escapeHtml(shortId)}
                </a>
              </td>
              <td>${escapeHtml(act.agent_name ?? "n/a")}</td>
              <td>${escapeHtml(act.action_type ?? "n/a")}</td>
              <td><span class="gae-badge ${riskClass}">${escapeHtml(lvl)}</span></td>
              <td>${escapeHtml(decText)}</td>
              <td><span class="gae-badge ${statClass}">${escapeHtml(stat)}</span></td>
            </tr>
          `;
        });
      }
    } catch (err) {
      console.error("Failed to load dashboard metrics:", err);
    }
  }

  function updateProgressBar(valId, barId, pct) {
    const valEl = document.getElementById(valId);
    const barEl = document.getElementById(barId);
    if (valEl) valEl.textContent = `${pct}%`;
    if (barEl) {
      barEl.style.width = `${pct}%`;
      barEl.setAttribute("aria-valuenow", pct);
    }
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
