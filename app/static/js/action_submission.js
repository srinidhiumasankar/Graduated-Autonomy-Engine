/**
 * Handles submission of the AI Action Submission form.
 * Performs client-side validation, AJAX POST to /actions,
 * and provides user feedback through alerts.
 */
(function () {
  const API_ENDPOINT = "/actions";
  const CONFIDENCE_DIVISOR = 100;

  document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("actionForm");
    if (!form) {
      console.warn("action_submission.js: form #actionForm not found.");
      return;
    }

    const confidenceInput = document.getElementById("confidence");
    const confidenceValue = document.getElementById("confidenceValue");
    const submitBtn = document.getElementById("submitBtn");
    const loadingSpinner = document.getElementById("loadingSpinner");
    const alertContainer = document.getElementById("alertContainer");

    // Live-update confidence label.
    confidenceInput?.addEventListener("input", () => {
      if (confidenceValue) {
        confidenceValue.textContent = confidenceInput.value;
      }
    });

    form.addEventListener("submit", (event) => handleSubmit(event, {
      form,
      confidenceInput,
      confidenceValue,
      submitBtn,
      loadingSpinner,
      alertContainer,
    }));

    // Restore confidence display and clear validation state on Clear button.
    form.addEventListener("reset", () => {
      if (confidenceValue) confidenceValue.textContent = "75";
      form.classList.remove("was-validated");
      clearAlerts(alertContainer);
    });
  });

  /**
   * Validates the form, builds the payload, and posts it to the API.
   */
  async function handleSubmit(event, refs) {
    const {
      form,
      confidenceInput,
      confidenceValue,
      submitBtn,
      loadingSpinner,
      alertContainer,
    } = refs;

    event.preventDefault();
    event.stopPropagation();

    clearAlerts(alertContainer);

    if (!form.checkValidity()) {
      form.classList.add("was-validated");
      showAlert(alertContainer, "danger", "Please correct the highlighted fields.");
      return;
    }

    const payload = buildPayload(confidenceInput);

    setLoadingState(submitBtn, loadingSpinner, true);

    try {
      const response = await fetch(API_ENDPOINT, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        const errorBody = await response.json().catch(() => ({}));
        const message = errorBody.detail || `Request failed with status ${response.status}.`;
        throw new Error(message);
      }

      const result = await response.json();
      showAlert(
        alertContainer,
        "success",
        `Action submitted successfully (ID: ${result.id ?? "n/a"}). Evaluating risk and redirecting to decision dashboard...`
      );
      resetForm(form, confidenceValue);
      setTimeout(() => {
        window.location.href = `/workflow?action_id=${result.id}`;
      }, 1500);
    } catch (error) {
      console.error("Action submission failed:", error);
      showAlert(
        alertContainer,
        "danger",
        `Failed to submit action: ${error.message || "Network error."}`
      );
    } finally {
      setLoadingState(submitBtn, loadingSpinner, false);
    }
  }

  /**
   * Builds the JSON payload matching the ActionCreate schema.
   */
  function buildPayload(confidenceInput) {
    return {
      agent_name: getValue("agentName"),
      action_type: getValue("actionType"),
      description: getValue("description"),
      domain: getValue("domain"),
      records_affected: Number(getValue("recordsAffected")),
      confidence: Number(confidenceInput.value) / CONFIDENCE_DIVISOR,
      submitted_by: getValue("userName"),
      status: "PENDING",
    };
  }

  /** Returns the trimmed value of an element by id. */
  function getValue(id) {
    const el = document.getElementById(id);
    return el ? el.value.trim() : "";
  }

  /** Resets the form and reverts UI helpers. */
  function resetForm(form, confidenceValue) {
    form.reset();
    form.classList.remove("was-validated");
    if (confidenceValue) {
      confidenceValue.textContent = "75";
    }
  }

  /** Toggles loading state and disables the submit button. */
  function setLoadingState(button, spinner, isLoading) {
    if (!button) return;
    button.disabled = isLoading;
    if (spinner) {
      spinner.classList.toggle("d-none", !isLoading);
    }
  }

  /** Renders a GAE-styled alert inside the provided container. */
  function showAlert(container, type, message) {
    if (!container) return;
    const cfg = {
      success: { icon: "bi-check-circle-fill", title: "Action Submitted Successfully" },
      danger: { icon: "bi-exclamation-triangle-fill", title: "Submission Failed" },
    };
    const { icon, title } = cfg[type] ?? { icon: "bi-info-circle-fill", title: "Notice" };
    container.innerHTML = `
      <div class="gae-alert gae-alert--${type}" role="alert">
        <i class="bi ${icon} gae-alert__icon"></i>
        <div class="gae-alert__body">
          <div class="gae-alert__title">${title}</div>
          <div class="gae-alert__message">${escapeHtml(message)}</div>
        </div>
        <button class="gae-alert__close" aria-label="Dismiss"
                onclick="this.closest('.gae-alert').remove()">
          <i class="bi bi-x-lg"></i>
        </button>
      </div>
    `;
    container.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  /** Removes any existing alerts from the container. */
  function clearAlerts(container) {
    if (container) container.innerHTML = "";
  }

  /** Minimal HTML escape to prevent injection in alerts. */
  function escapeHtml(value) {
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }
})();
