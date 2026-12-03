(function () {
  const sheet = document.getElementById("stock-sheet");
  const scrim = document.getElementById("stock-sheet-scrim");

  function openStockSheet() {
    if (!sheet) return;
    if (scrim) {
      scrim.hidden = false;
      requestAnimationFrame(function () {
        scrim.classList.add("is-visible");
      });
    }
    requestAnimationFrame(function () {
      sheet.classList.add("open");
    });
    sheet.setAttribute("aria-hidden", "false");
    document.body.classList.add("sheet-open");
  }

  function closeStockSheet() {
    if (!sheet) return;
    sheet.classList.remove("open");
    if (scrim) {
      scrim.classList.remove("is-visible");
      setTimeout(function () {
        if (!scrim.classList.contains("is-visible")) {
          scrim.hidden = true;
        }
      }, 300);
    }
    sheet.setAttribute("aria-hidden", "true");
    const inner = document.getElementById("stock-sheet-inner");
    if (inner) inner.innerHTML = "";
    if (!document.querySelector(".sheet.open")) {
      document.body.classList.remove("sheet-open");
    }
  }

  document.body.addEventListener("click", function (e) {
    if (!e.target.closest("[data-close-stock-sheet]")) return;
    closeStockSheet();
  });

  if (sheet) {
    sheet._closeSheet = closeStockSheet;
  }

  function syncAmenityUsageRequired(scope) {
    if (!scope) return;
    const qtyEl = scope.querySelector("[name=checkin_qty]");
    const needUsage =
      qtyEl && qtyEl.value.trim() !== "" && !Number.isNaN(Number(qtyEl.value)) && Number(qtyEl.value) > 0;
    scope.querySelectorAll("[data-stock-usage-required]").forEach(function (mark) {
      mark.hidden = !needUsage;
    });
    ["usage_per", "usage_frequency"].forEach(function (name) {
      const el = scope.querySelector("[name=" + name + "]");
      if (!el) return;
      if (needUsage) el.setAttribute("required", "");
      else el.removeAttribute("required");
    });
  }

  function syncStockItemTypeFields(root) {
    const form = (root || document).querySelector(".stock-item-form, form.stock-item-form");
    const scope = form || root;
    if (!scope) return;
    const typeEl = scope.querySelector("[data-stock-item-type]");
    if (!typeEl) return;
    const type = typeEl.value;
    const amenity = scope.querySelector("[data-stock-show-amenity]");
    const saleReq = scope.querySelector("[data-stock-sale-required]");
    const sellInput = scope.querySelector("[name=sell_price]");
    if (amenity) {
      amenity.hidden = type !== "amenity";
    }
    if (saleReq) {
      saleReq.hidden = type !== "sale";
    }
    if (sellInput) {
      if (type === "sale") sellInput.setAttribute("required", "");
      else sellInput.removeAttribute("required");
    }
    if (type === "amenity") {
      syncAmenityUsageRequired(scope);
    } else {
      scope.querySelectorAll("[data-stock-usage-required]").forEach(function (mark) {
        mark.hidden = true;
      });
    }
  }

  document.body.addEventListener("change", function (e) {
    if (e.target.matches("[data-stock-item-type]")) {
      syncStockItemTypeFields(e.target.closest("form"));
    }
    if (e.target.matches("[name=checkin_qty]")) {
      syncAmenityUsageRequired(e.target.closest("form, .stock-item-form-fields"));
    }
  });

  document.body.addEventListener("input", function (e) {
    if (e.target.matches("[name=checkin_qty]")) {
      syncAmenityUsageRequired(e.target.closest("form, .stock-item-form-fields"));
    }
  });

  document.body.addEventListener("htmx:afterSwap", function (e) {
    if (e.detail.target && e.detail.target.id === "stock-sheet-inner") {
      openStockSheet();
      syncStockItemTypeFields(e.detail.target);
      if (window.htmx) htmx.process(e.detail.target);
    }
    if (e.detail.target && e.detail.target.id === "stockContent" && window.htmx) {
      htmx.process(e.detail.target);
    }
  });

  document.body.addEventListener("stockRefresh", function () {
    const form = document.getElementById("stock-form");
    const panel = document.getElementById("stockContent");
    closeStockSheet();
    if (!form || !window.htmx || !panel) return;
    const url = form.getAttribute("action") || window.location.pathname;
    const qs = new URLSearchParams(new FormData(form)).toString();
    const full = url + (qs ? "?" + qs : "");
    htmx.ajax("GET", full, {
      target: "#stockContent",
      swap: "innerHTML",
      headers: { "HX-Request": "true" },
    });
  });

  const kitEditBtn = document.getElementById("kitEditBtn");
  const kitPage = document.getElementById("stock-kit-panel");
  if (kitEditBtn && kitPage) {
    kitEditBtn.addEventListener("click", function () {
      kitPage.classList.toggle("stock-kit--edit");
      const on = kitPage.classList.contains("stock-kit--edit");
      kitEditBtn.textContent = on ? "Done editing" : "Edit rules";
      const saveRow = document.getElementById("kitSaveRow");
      if (saveRow) saveRow.hidden = !on;
    });
  }

  document.body.addEventListener("click", function (e) {
    const addLine = e.target.closest("[data-stock-add-line]");
    if (!addLine) return;
    e.preventDefault();
    const container = document.getElementById("stock-purchase-lines");
    const template = document.getElementById("stock-purchase-line-template");
    if (!container || !template) return;
    const idx = parseInt(container.dataset.nextIndex || "0", 10);
    const html = template.innerHTML.replace(/__INDEX__/g, String(idx));
    const wrap = document.createElement("div");
    wrap.innerHTML = html.trim();
    container.appendChild(wrap.firstElementChild);
    container.dataset.nextIndex = String(idx + 1);
    if (window.htmx) htmx.process(container);
  });

  document.body.addEventListener("click", function (e) {
    const row = e.target.closest(".stock-line-row");
    const rm = e.target.closest("[data-stock-remove-line]");
    if (!rm || !row) return;
    e.preventDefault();
    const parent = document.getElementById("stock-purchase-lines");
    if (parent && parent.querySelectorAll(".stock-line-row").length > 1) {
      row.remove();
    }
  });

  document.body.addEventListener("click", function (e) {
    const tr = e.target.closest("tr[data-stock-open]");
    const inner = e.target.closest("button, a, input, select, textarea");
    if (tr && !inner) {
      const url = tr.getAttribute("data-stock-open");
      if (url && window.htmx) {
        htmx.ajax("GET", url, {
          target: "#stock-sheet-inner",
          swap: "innerHTML",
          headers: { "HX-Push-Url": "false" },
        });
      }
    }
  });
})();