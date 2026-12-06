(function () {
  function csvEscape(s) {
    const str = String(s);
    return /[",\n]/.test(str) ? '"' + str.replace(/"/g, '""') + '"' : str;
  }

  document.addEventListener("click", function (e) {
    const tr = e.target.closest("tr.click[data-pnl-toggle]");
    if (tr && !e.target.closest("a")) {
      const href = tr.getAttribute("data-href");
      if (href) {
        window.location.href = href;
        return;
      }
    }
    const btn = e.target.closest("[data-pnl-copy]");
    if (!btn) return;
    e.preventDefault();
    const table = document.querySelector(".tbl.pnl");
    if (!table) return;
    const rows = [];
    rows.push(["Line", "This period", "Previous", "Change"]);
    table.querySelectorAll("tbody tr").forEach(function (tr) {
      if (tr.classList.contains("pnl-s") || tr.classList.contains("pnl-d")) return;
      const cells = tr.querySelectorAll("td");
      if (cells.length < 5) return;
      rows.push([
        cells[0].innerText.replace(/\s+/g, " ").trim(),
        cells[1].innerText.trim(),
        cells[2].innerText.trim(),
        cells[3].innerText.trim() + " " + cells[4].innerText.trim(),
      ]);
    });
    const csv = rows.map((r) => r.map(csvEscape).join(",")).join("\n");
    navigator.clipboard.writeText(csv).then(function () {
      const label = btn.getAttribute("data-label") || "Copied";
      const old = btn.textContent;
      btn.textContent = label;
      setTimeout(function () {
        btn.textContent = old;
      }, 2000);
    });
  });

  document.addEventListener("keydown", function (e) {
    if (e.key !== "Enter") return;
    const tr = e.target;
    if (tr.matches && tr.matches("tr.click[data-pnl-toggle]")) {
      e.preventDefault();
      const href = tr.getAttribute("data-href");
      if (href) window.location.href = href;
    }
  });
})();