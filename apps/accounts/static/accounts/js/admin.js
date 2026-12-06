document.addEventListener("DOMContentLoaded", () => {
  const activeToggle = document.getElementById("uiActive");
  const passwordInput = document.getElementById("uiP");
  const passwordHint = document.getElementById("uiPHint");
  const syncInviteActive = () => {
    if (!activeToggle || !passwordInput) return;
    const active = activeToggle.checked;
    passwordInput.required = active;
    if (passwordHint) {
      passwordHint.textContent = active
        ? "At least 8 characters. Required for an active account."
        : "Optional. Leave blank to let them choose a password on the join page.";
    }
  };
  activeToggle?.addEventListener("change", syncInviteActive);
  syncInviteActive();

  document.querySelectorAll("[data-open-deact-sheet]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const form = document.getElementById("deact-form");
      const title = document.getElementById("deact-sheet-title");
      if (!form || !title) return;
      form.action = btn.dataset.deactUrl || "";
      const name = btn.dataset.deactName || "this user";
      title.textContent = `Deactivate ${name}?`;
    });
  });
});