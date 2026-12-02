(function () {
  const form = document.getElementById("stay-form");
  const panel = document.getElementById("stay-panel");

  function syncTabInput(tab) {
    const input = document.getElementById("stay-tab-input");
    if (input && tab) input.value = tab;
  }

  document.querySelectorAll("[data-stay-tab]").forEach(function (link) {
    link.addEventListener("click", function () {
      syncTabInput(link.getAttribute("data-stay-tab"));
    });
  });

  function refreshStayPanel() {
    if (!form || !panel || !window.htmx) return;
    const url = form.getAttribute("hx-get");
    if (!url) return;
    const qs = new URLSearchParams(new FormData(form)).toString();
    const full = url + (qs ? "?" + qs : "");
    return htmx.ajax("GET", full, { target: "#stay-panel", swap: "innerHTML" }).then(
      function () {
        htmx.process(panel);
      }
    );
  }

  window.refreshStayPanel = refreshStayPanel;

  document.body.addEventListener("click", function (e) {
    if (e.target.closest("[data-stay-action]")) {
      e.stopPropagation();
    }
  });

  document.body.addEventListener("htmx:afterSwap", function (e) {
    if (e.detail.target.id === "stay-panel" && window.htmx) {
      htmx.process(e.detail.target);
    }
  });
})();