(function () {
  document.addEventListener("DOMContentLoaded", function () {
    const root = document.querySelector(".cash-page");
    if (!root) return;

    root.querySelectorAll("tr[data-shift-id]").forEach(function (row) {
      row.addEventListener("click", function () {
        const id = row.getAttribute("data-shift-id");
        const panelUrl = root.getAttribute("data-panel-url");
        const inner = document.getElementById("cash-sheet-inner");
        const sheet = document.getElementById("cash-sheet");
        if (!id || !panelUrl || !inner || !sheet) return;
        fetch(panelUrl + "?kind=shift&id=" + encodeURIComponent(id))
          .then(function (r) {
            return r.text();
          })
          .then(function (html) {
            inner.innerHTML = html;
            if (typeof window.bedluOpenSheet === "function") {
              window.bedluOpenSheet("cash-sheet");
            } else if (typeof sheet._openSheet === "function") {
              sheet._openSheet();
            } else {
              sheet.setAttribute("aria-hidden", "false");
              sheet.classList.add("open");
            }
          });
      });
    });

    const openOnLoad = root.getAttribute("data-open-sheet");
    if (openOnLoad) {
      const btn = root.querySelector(
        '[data-open-cash-sheet="' + openOnLoad + '"]'
      );
      if (btn) btn.click();
    }
  });
})();