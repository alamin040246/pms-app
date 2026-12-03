(function () {
  const sheet = document.getElementById("stock-sheet");
  const scrim = document.getElementById("stock-sheet-scrim");

  document.body.addEventListener("htmx:configRequest", function (evt) {
    const el = evt.detail.elt;
    if (!el || !el.getAttribute) return;
    if (el.getAttribute("hx-target") === "#stock-sheet-inner") {
      evt.detail.headers["HX-Push-Url"] = "false";
    }
  });

  function openStockPanelFromQuery() {
    const params = new URLSearchParams(window.location.search);
    if (params.get("panel") !== "1" || !window.htmx) return;
    const root = document.querySelector(".stock-page[data-stock-panel-url]");
    const base = root && root.getAttribute("data-stock-panel-url");
    if (!base) return;
    const qs = new URLSearchParams();
    [
      "type",
      "new",
      "id",
      "sup",
      "item",
      "action",
      "tab",
      "partial",
    ].forEach(function (key) {
      const val = params.get(key);
      if (val) qs.set(key, val);
    });
    const url = qs.toString() ? base + "?" + qs.toString() : base;
    params.delete("panel");
    const clean =
      window.location.pathname +
      (params.toString() ? "?" + params.toString() : "");
    window.history.replaceState(null, "", clean);
    htmx.ajax("GET", url, {
      target: "#stock-sheet-inner",
      swap: "innerHTML",
      headers: { "HX-Request": "true", "HX-Push-Url": "false" },
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", openStockPanelFromQuery);
  } else {
    openStockPanelFromQuery();
  }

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

  function formatPurchaseMoney(n) {
    const v = Number(n);
    if (!Number.isFinite(v)) return "—";
    return (
      "৳ " +
      v.toLocaleString("en-US", {
        minimumFractionDigits: 0,
        maximumFractionDigits: 2,
      })
    );
  }

  function trimQty(value) {
    const n = Number(value);
    if (!Number.isFinite(n)) return "";
    return String(n);
  }

  function syncStockLineUnit(selectEl) {
    if (!selectEl || !selectEl.matches("[data-stock-line-item]")) return;
    const row = selectEl.closest(".stock-line-row");
    if (!row) return;
    const hint = row.querySelector("[data-stock-line-hint]");
    if (!hint) return;
    const opt = selectEl.selectedOptions[0];
    if (!opt || !selectEl.value) {
      hint.textContent = "";
      return;
    }
    const qty = trimQty(opt.dataset.qty);
    const min = trimQty(opt.dataset.min);
    const unit = (opt.dataset.unit || "").trim();
    hint.textContent = qty + " " + unit + " left · minimum " + min;
  }

  function purchaseForm(node) {
    return (node && node.closest && node.closest("#stock-purchase-form")) || document.getElementById("stock-purchase-form");
  }

  function setSeg(form, name, value) {
    const input = form.querySelector("[name=" + name + "]");
    if (input) input.value = value;
    form.querySelectorAll('[data-stock-seg="' + (name === "receive_now" ? "receive" : "pay") + '"]').forEach(function (btn) {
      btn.classList.toggle("on", btn.dataset.value === value);
    });
  }

  function syncPurchaseModes(form) {
    if (!form) return;
    const received = form.querySelector("[name=receive_now]");
    const paid = form.querySelector("[name=pay_now]");
    const note = form.querySelector("[data-stock-receive-note]");
    const expected = form.querySelector("[data-stock-expected]");
    const payExtra = form.querySelector("[data-stock-pay-extra]");
    const method = form.querySelector("[name=pay_method]");
    const txn = form.querySelector("[data-stock-pay-txn]");
    if (note) note.hidden = !received || received.value !== "1";
    if (expected) expected.hidden = !received || received.value === "1";
    if (payExtra) payExtra.hidden = !paid || paid.value !== "1";
    if (txn) txn.hidden = !method || method.value !== "bkash" || (paid && paid.value !== "1");
  }

  function lowItems(form) {
    const supplier = form.querySelector("[data-stock-supplier]");
    const sample = form.querySelector("[data-stock-line-item]");
    if (!supplier || !sample || !supplier.value) return [];
    const used = new Set();
    form.querySelectorAll("[data-stock-line-item]").forEach(function (sel) {
      if (sel.value) used.add(sel.value);
    });
    return Array.from(sample.options).filter(function (opt) {
      if (!opt.value || used.has(opt.value) || opt.dataset.supplier !== supplier.value) return false;
      const qty = Number(opt.dataset.qty);
      const min = Number(opt.dataset.min);
      return Number.isFinite(qty) && Number.isFinite(min) && min > 0 && qty <= min;
    });
  }

  function itemMatchesSupplier(opt, supId) {
    if (!supId) return true;
    const itemSup = (opt.dataset.supplier || "").trim();
    return itemSup === supId || itemSup === "";
  }

  function syncSupplierItemOptions(form) {
    if (!form) return;
    const supplier = form.querySelector("[data-stock-supplier]");
    if (!supplier) return;
    const supId = supplier.value;
    form.querySelectorAll("[data-stock-line-item]").forEach(function (sel) {
      Array.from(sel.options).forEach(function (opt, idx) {
        if (idx === 0) return;
        const ok = itemMatchesSupplier(opt, supId);
        opt.hidden = !ok;
        opt.disabled = !ok;
      });
      if (sel.value) {
        const selected = sel.selectedOptions[0];
        if (selected && selected.disabled) {
          sel.value = "";
          syncStockLineUnit(sel);
        }
      }
    });
  }

  function refreshLowSuggest(form) {
    const box = form.querySelector("[data-stock-low]");
    const text = form.querySelector("[data-stock-low-text]");
    const btn = form.querySelector("[data-stock-add-low]");
    if (!box || !text || !btn) return;
    const items = lowItems(form);
    if (!items.length) {
      box.hidden = true;
      return;
    }
    const names = items.map(function (opt) { return opt.dataset.name || opt.textContent; }).join(", ");
    const used = form.querySelector("[data-stock-line-item]") && Array.from(form.querySelectorAll("[data-stock-line-item]")).some(function (sel) { return sel.value; });
    const other = used ? "other " : "";
    const noun = items.length === 1 ? other + "item" : other + "items";
    const verb = items.length === 1 ? "is" : "are";
    text.textContent = items.length + " " + noun + " from this supplier " + verb + " low: " + names + ".";
    btn.textContent = items.length === 1 ? "Add it" : "Add them";
    box.hidden = false;
  }

  function addPurchaseLine(container) {
    const template = document.getElementById("stock-purchase-line-template");
    if (!container || !template) return null;
    const idx = parseInt(container.dataset.nextIndex || "0", 10);
    const html = template.innerHTML.replace(/__INDEX__/g, String(idx));
    const wrap = document.createElement("div");
    wrap.innerHTML = html.trim();
    const row = wrap.firstElementChild;
    container.appendChild(row);
    container.dataset.nextIndex = String(idx + 1);
    if (window.htmx) htmx.process(container);
    return row;
  }

  function syncPurchaseTotals(root) {
    const scope = root && root.querySelector ? root : document;
    const tbody = scope.querySelector
      ? scope.querySelector("#stock-purchase-lines")
      : document.getElementById("stock-purchase-lines");
    if (!tbody) return;
    let grand = 0;
    tbody.querySelectorAll(".stock-line-row").forEach(function (row) {
      const qtyEl = row.querySelector("[data-stock-line-qty]");
      const costEl = row.querySelector("[data-stock-line-cost]");
      const qty = qtyEl ? parseFloat(qtyEl.value) : 0;
      const cost = costEl ? parseFloat(costEl.value) : 0;
      const valid = Number.isFinite(qty) && Number.isFinite(cost) && qty > 0;
      const lineTotal = valid ? qty * cost : 0;
      if (valid) grand += lineTotal;
      const cell = row.querySelector("[data-stock-line-total]");
      if (cell) {
        cell.textContent = valid ? formatPurchaseMoney(lineTotal) : formatPurchaseMoney(0);
      }
    });
    const totalEl = scope.querySelector
      ? scope.querySelector("[data-stock-purchase-total]")
      : document.querySelector("[data-stock-purchase-total]");
    if (totalEl) totalEl.textContent = formatPurchaseMoney(grand);
  }

  function initPurchaseForm(root) {
    const form = (root && root.querySelector && root.querySelector("#stock-purchase-form")) || (root && root.id === "stock-purchase-form" ? root : null) || document.getElementById("stock-purchase-form");
    if (!form) return;
    syncSupplierItemOptions(form);
    form.querySelectorAll("[data-stock-line-item]").forEach(syncStockLineUnit);
    syncPurchaseTotals(form);
    syncPurchaseModes(form);
    refreshLowSuggest(form);
  }

  document.body.addEventListener("htmx:afterSwap", function (e) {
    if (e.detail.target && e.detail.target.id === "stock-sheet-inner") {
      openStockSheet();
      syncStockItemTypeFields(e.detail.target);
      initPurchaseForm(e.detail.target);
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
    if (!container) return;
    addPurchaseLine(container);
    const form = purchaseForm(container);
    syncSupplierItemOptions(form);
    syncPurchaseTotals(form);
    refreshLowSuggest(form);
  });

  document.body.addEventListener("click", function (e) {
    const addLow = e.target.closest("[data-stock-add-low]");
    if (!addLow) return;
    e.preventDefault();
    const form = purchaseForm(addLow);
    const container = document.getElementById("stock-purchase-lines");
    if (!form || !container) return;
    lowItems(form).forEach(function (opt) {
      let row = Array.from(container.querySelectorAll(".stock-line-row")).find(function (line) {
        const sel = line.querySelector("[data-stock-line-item]");
        return sel && !sel.value;
      });
      if (!row) row = addPurchaseLine(container);
      if (!row) return;
      const sel = row.querySelector("[data-stock-line-item]");
      const qty = row.querySelector("[data-stock-line-qty]");
      if (sel) sel.value = opt.value;
      const onHand = Number(opt.dataset.qty);
      const min = Number(opt.dataset.min);
      if (qty && Number.isFinite(min)) {
        const need = Math.max(min - (Number.isFinite(onHand) ? onHand : 0), 1);
        qty.value = String(need);
      }
      syncStockLineUnit(sel);
    });
    syncPurchaseTotals(form);
    refreshLowSuggest(form);
  });

  document.body.addEventListener("click", function (e) {
    const seg = e.target.closest("[data-stock-seg]");
    if (!seg) return;
    const form = purchaseForm(seg);
    if (!form) return;
    const name = seg.dataset.stockSeg === "receive" ? "receive_now" : "pay_now";
    setSeg(form, name, seg.dataset.value);
    syncPurchaseModes(form);
  });

  document.body.addEventListener("click", function (e) {
    const method = e.target.closest("[data-stock-pay-method]");
    if (!method) return;
    const form = purchaseForm(method);
    if (!form) return;
    const input = form.querySelector("[name=pay_method]");
    if (input) input.value = method.dataset.stockPayMethod;
    form.querySelectorAll("[data-stock-pay-method]").forEach(function (btn) {
      btn.classList.toggle("on", btn === method);
    });
    syncPurchaseModes(form);
  });

  document.body.addEventListener("click", function (e) {
    const row = e.target.closest(".stock-line-row");
    const rm = e.target.closest("[data-stock-remove-line]");
    if (!rm || !row) return;
    e.preventDefault();
    const parent = document.getElementById("stock-purchase-lines");
    if (parent && parent.querySelectorAll(".stock-line-row").length > 1) {
      row.remove();
      const form = purchaseForm(parent);
      syncPurchaseTotals(form);
      refreshLowSuggest(form);
    }
  });

  document.body.addEventListener("input", function (e) {
    if (e.target.matches("[data-stock-line-qty], [data-stock-line-cost]")) {
      syncPurchaseTotals(e.target.closest("form") || document);
    }
  });

  document.body.addEventListener("change", function (e) {
    if (e.target.matches("[data-stock-bill-file]")) {
      const form = purchaseForm(e.target);
      const nameEl = form && form.querySelector("[data-stock-file-name]");
      const file = e.target.files && e.target.files[0];
      if (!nameEl) return;
      if (file) {
        nameEl.textContent = file.name;
        nameEl.hidden = false;
      } else {
        nameEl.textContent = "";
        nameEl.hidden = true;
      }
    }
    if (e.target.matches("[data-stock-line-item]")) {
      syncStockLineUnit(e.target);
      const form = purchaseForm(e.target);
      syncPurchaseTotals(form);
      refreshLowSuggest(form);
    }
    if (e.target.matches("[data-stock-supplier]")) {
      const form = purchaseForm(e.target);
      syncSupplierItemOptions(form);
      refreshLowSuggest(form);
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