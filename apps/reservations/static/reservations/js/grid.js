(function () {
  const form = document.getElementById("grid-form");
  const span = document.getElementById("gSpan");
  const jump = document.getElementById("gJump");

  function submitForm() {
    if (form) form.requestSubmit();
  }

  if (span) span.addEventListener("change", submitForm);
  if (jump) jump.addEventListener("change", submitForm);

  document.querySelectorAll("[data-act=toggle-group]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const grp = btn.closest(".g-grp");
      if (!grp) return;
      const typeId = grp.getAttribute("data-type");
      const body = document.querySelector(
        '[data-type-body="' + typeId + '"]'
      );
      const open = btn.getAttribute("aria-expanded") === "true";
      btn.setAttribute("aria-expanded", open ? "false" : "true");
      if (body) body.classList.toggle("is-collapsed", open);
    });
  });

  const sheet = document.getElementById("res-sheet");
  const scrim = document.getElementById("res-scrim");

  function openResSheet() {
    if (!sheet) return;
    if (scrim) {
      scrim.hidden = false;
      requestAnimationFrame(function () {
        scrim.classList.add("is-visible");
      });
    }
    sheet.classList.add("open");
    sheet.setAttribute("aria-hidden", "false");
    document.body.classList.add("sheet-open");
  }

  function closeResSheet() {
    if (!sheet) return;
    sheet.classList.remove("open");
    sheet.setAttribute("aria-hidden", "true");
    if (scrim) {
      scrim.classList.remove("is-visible");
      setTimeout(function () {
        if (!scrim.classList.contains("is-visible")) scrim.hidden = true;
      }, 300);
    }
    if (!document.querySelector(".sheet.open")) {
      document.body.classList.remove("sheet-open");
    }
  }

  function resetResSheetChrome() {
    if (!sheet) return;
    sheet.dataset.resLoaded = "0";
    const hero = document.getElementById("res-sheet-hero");
    if (hero) hero.classList.add("res-sheet-hero--empty");
    const loaded = document.getElementById("res-sheet-foot-loaded");
    const empty = document.getElementById("res-sheet-foot-empty");
    if (loaded) loaded.hidden = true;
    if (empty) empty.hidden = false;
  }

  window.openResSheet = openResSheet;

  function csrfToken() {
    const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  }

  document.body.addEventListener("htmx:configRequest", function (e) {
    const token = csrfToken();
    if (token) e.detail.headers["X-CSRFToken"] = token;
  });

  function markActiveGridBar() {
    if (!sheet || !sheet.dataset.resId) return;
    document.querySelectorAll(".bar.hit").forEach(function (el) {
      el.classList.remove("hit");
    });
    const bar = document.getElementById("res-grid-bar-" + sheet.dataset.resId);
    if (bar) bar.classList.add("hit");
  }

  function refreshResGrid() {
    const form = document.getElementById("grid-form");
    const wrap = document.getElementById("gridWrap");
    if (!form || !wrap || !window.htmx) return;
    const timelineUrl = form.getAttribute("data-grid-timeline-url");
    if (!timelineUrl) return;
    const qs = new URLSearchParams(new FormData(form)).toString();
    const url = timelineUrl + (qs ? "?" + qs : "");
    const openGroups = {};
    document.querySelectorAll(".g-grpbtn[aria-expanded]").forEach(function (btn) {
      const grp = btn.closest(".g-grp");
      if (!grp) return;
      const typeId = grp.getAttribute("data-type");
      if (typeId) openGroups[typeId] = btn.getAttribute("aria-expanded") === "true";
    });
    return htmx.ajax("GET", url, { target: "#gridWrap", swap: "innerHTML" }).then(
      function () {
        Object.keys(openGroups).forEach(function (typeId) {
          if (!openGroups[typeId]) {
            const btn = document.querySelector(
              '.g-grp[data-type="' + typeId + '"] .g-grpbtn'
            );
            const body = document.querySelector(
              '[data-type-body="' + typeId + '"]'
            );
            if (btn) btn.setAttribute("aria-expanded", "false");
            if (body) body.classList.add("is-collapsed");
          }
        });
        htmx.process(wrap);
        markActiveGridBar();
      }
    );
  }

  function triggerWantsGridRefresh(xhr) {
    if (!xhr || !xhr.getResponseHeader) return false;
    const raw = xhr.getResponseHeader("HX-Trigger");
    if (!raw) return false;
    try {
      return !!JSON.parse(raw).resGridRefresh;
    } catch (err) {
      return false;
    }
  }

  document.body.addEventListener("htmx:beforeRequest", function (e) {
    const elt = e.detail.elt;
    const target = elt && elt.getAttribute("hx-target");
    if (
      elt &&
      elt.classList &&
      (elt.classList.contains("bar") || elt.classList.contains("stay-row")) &&
      sheet
    ) {
      const id = elt.getAttribute("data-res-id");
      if (id) sheet.dataset.resId = id;
    }
    if (
      target === "#res-sheet-panels" ||
      target === "#res-sheet-body" ||
      target === "#res-pay-modal-host"
    ) {
      openResSheet();
    }
  });

  function clearResQueryParam() {
    const url = new URL(window.location.href);
    if (!url.searchParams.has("res")) return;
    url.searchParams.delete("res");
    window.history.replaceState({}, "", url.pathname + url.search + url.hash);
  }

  function resSheetUrl(resId) {
    return "/reservations/sheet/" + encodeURIComponent(resId) + "/";
  }

  function loadResSheet(resId) {
    if (!sheet || !window.htmx) return;
    sheet.dataset.resId = String(resId);
    openResSheet();
    return htmx.ajax("GET", resSheetUrl(resId), {
      target: "#res-sheet-panels",
      swap: "innerHTML",
    });
  }

  function bootstrapFromResQuery() {
    const params = new URLSearchParams(window.location.search);
    const res = params.get("res");
    if (!res || !/^\d+$/.test(res)) return;
    loadResSheet(res);
  }

  function leaveResSheet() {
    closeResSheet();
    resetResSheetChrome();
    clearResQueryParam();
  }

  document.addEventListener("click", function (e) {
    const closeEl = e.target.closest("[data-close-res]");
    if (closeEl) {
      leaveResSheet();
    }
  });
  if (scrim) {
    scrim.addEventListener("click", leaveResSheet);
  }

  document.body.addEventListener("click", function (e) {
    const tab = e.target.closest("[data-res-tab]");
    if (!tab || !sheet || !sheet.contains(tab)) return;
    const key = tab.getAttribute("data-res-tab");
    const panels = document.getElementById("res-sheet-panels");
    const tabBar = document.getElementById("res-sheet-tabs");
    const tabScope = tabBar || sheet;
    tabScope.querySelectorAll("[data-res-tab]").forEach(function (btn) {
      const on = btn.getAttribute("data-res-tab") === key;
      btn.classList.toggle("on", on);
      btn.setAttribute("aria-selected", on ? "true" : "false");
    });
    if (!panels) return;
    panels.querySelectorAll("[data-res-panel]").forEach(function (panel) {
      const show = panel.getAttribute("data-res-panel") === key;
      panel.hidden = !show;
    });
  });

  function syncResFoot() {
    const loaded = document.getElementById("res-sheet-foot-loaded");
    const empty = document.getElementById("res-sheet-foot-empty");
    const code = document.getElementById("res-sheet-code");
    const open = code && code.textContent && code.textContent.includes("·");
    if (!open) return;
    if (loaded) loaded.hidden = false;
    if (empty) empty.hidden = true;
  }

  function activeResTabKey() {
    const tabBar = document.getElementById("res-sheet-tabs");
    const active = tabBar && tabBar.querySelector("[data-res-tab].on");
    return (active && active.getAttribute("data-res-tab")) || "folio";
  }

  function syncResTabPanels() {
    const key = activeResTabKey();
    const panels = document.getElementById("res-sheet-panels");
    if (!panels) return;
    panels.querySelectorAll("[data-res-panel]").forEach(function (panel) {
      panel.hidden = panel.getAttribute("data-res-panel") !== key;
    });
  }

  function paymentPostPath(xhr) {
    if (!xhr || !xhr.responseURL) return "";
    try {
      return new URL(xhr.responseURL).pathname;
    } catch (err) {
      return xhr.responseURL.split("?")[0];
    }
  }

  function isSheetMutationXhr(xhr) {
    return /\/sheet\/\d+\/(payment|check-in|check-out)\/?$/.test(
      paymentPostPath(xhr)
    );
  }

  function footerTotalsFromTriggerHeader(xhr) {
    if (!xhr || !xhr.getResponseHeader) return null;
    const raw = xhr.getResponseHeader("HX-Trigger");
    if (!raw) return null;
    try {
      const parsed = JSON.parse(raw);
      return parsed.resPaymentApplied || null;
    } catch (err) {
      return null;
    }
  }

  function resSheetSumEl() {
    const loaded = document.getElementById("res-sheet-foot-loaded");
    if (loaded) {
      const inner = loaded.querySelector("#res-sheet-sum");
      if (inner) return inner;
    }
    return document.getElementById("res-sheet-sum");
  }

  function updateResSheetFooterTotals(d) {
    if (!d) return;
    const sum = resSheetSumEl();
    if (!sum) return;
    const left = sum.querySelector(".nb-sum-l");
    const amount = sum.querySelector(".nb-sum-t");
    if (left) {
      left.innerHTML =
        '<div class="nb-sum-d">Charges ' +
        d.charges_fmt +
        "</div>" +
        '<div class="nb-sum-d">Paid ' +
        d.paid_fmt +
        "</div>";
    }
    if (amount) {
      amount.textContent = d.due_fmt;
      amount.classList.toggle("is-zero", !!d.due_zero);
    }
    const actions = document.getElementById("res-sheet-actions");
    const recBtn =
      actions &&
      actions.querySelector('[hx-get*="payment/modal"]');
    if (recBtn) {
      recBtn.disabled = !d.can_record;
      recBtn.classList.toggle("primary", !!d.can_record);
      if (d.can_record) {
        recBtn.removeAttribute("title");
      } else {
        recBtn.setAttribute("title", "Nothing due to collect");
      }
    }
  }

  function replaceNodeFromDoc(doc, id) {
    const src = doc.getElementById(id);
    const dst = document.getElementById(id);
    if (!src || !dst) return;
    dst.replaceWith(src.cloneNode(true));
  }

  function applyResSheetChromeFromHtml(responseText) {
    if (!responseText) return;
    const doc = new DOMParser().parseFromString(responseText, "text/html");
    replaceNodeFromDoc(doc, "res-sheet-code");
    replaceNodeFromDoc(doc, "res-sheet-hero");
  }

  function applyResSheetFootFromHtml(responseText) {
    if (!responseText) return false;
    const doc = new DOMParser().parseFromString(responseText, "text/html");
    const srcFoot = doc.getElementById("res-sheet-foot-loaded");
    const dstFoot = document.getElementById("res-sheet-foot-loaded");
    if (srcFoot && dstFoot) {
      dstFoot.replaceWith(srcFoot.cloneNode(true));
      return true;
    }
    const srcSum = doc.getElementById("res-sheet-sum");
    const dstSum = resSheetSumEl();
    if (srcSum && dstSum) {
      dstSum.innerHTML = srcSum.innerHTML;
    }
    const srcAct = doc.getElementById("res-sheet-actions");
    const dstAct = document.getElementById("res-sheet-actions");
    if (srcAct && dstAct) {
      dstAct.replaceWith(srcAct.cloneNode(true));
    }
    return !!(srcSum || srcFoot);
  }

  function isPaymentPostPath(xhr) {
    return /\/sheet\/\d+\/payment\/?$/.test(paymentPostPath(xhr));
  }

  function finishSheetMutationRefresh(xhr) {
    if (!xhr || !xhr.responseText) return;
    const totals = footerTotalsFromTriggerHeader(xhr);
    if (totals) updateResSheetFooterTotals(totals);
    applyResSheetChromeFromHtml(xhr.responseText);
    applyResSheetFootFromHtml(xhr.responseText);
    const doc = new DOMParser().parseFromString(xhr.responseText, "text/html");
    const panels = document.getElementById("res-sheet-panels");
    const tabs = doc.querySelectorAll(".res-tab-panel");
    if (panels && tabs.length) {
      panels.innerHTML = "";
      tabs.forEach(function (tab) {
        panels.appendChild(tab.cloneNode(true));
      });
    }
    if (totals) updateResSheetFooterTotals(totals);
    if (sheet) sheet.dataset.resLoaded = "1";
    const hero = document.getElementById("res-sheet-hero");
    if (hero) hero.classList.remove("res-sheet-hero--empty");
    syncResFoot();
    syncResTabPanels();
    processResSheetHtmx();
    if (isPaymentPostPath(xhr)) closeResPayModal();
    if (triggerWantsGridRefresh(xhr)) {
      refreshResGrid();
    } else if (isPaymentPostPath(xhr) && typeof window.refreshStayPanel === "function") {
      window.refreshStayPanel();
    }
  }

  document.body.addEventListener("resPaymentApplied", function (e) {
    updateResSheetFooterTotals(e.detail);
    syncResFoot();
  });

  document.body.addEventListener("resGridRefresh", function () {
    refreshResGrid();
    if (typeof window.refreshStayPanel === "function") {
      window.refreshStayPanel();
    }
  });

  document.body.addEventListener("resSheetToast", function (e) {
    const msg =
      typeof e.detail === "string"
        ? e.detail
        : e.detail && (e.detail.value || e.detail.message);
    if (msg && window.BedluToast) {
      const kind = msg.indexOf("Checked") === 0 ? "ok" : "bad";
      window.BedluToast.show(msg, kind);
    }
  });

  document.body.addEventListener("htmx:afterSettle", function () {
    syncResFoot();
  });

  function processResSheetHtmx() {
    if (!window.htmx) return;
    const sheetEl = document.getElementById("res-sheet");
    const panels = document.getElementById("res-sheet-panels");
    const payHost = document.getElementById("res-pay-modal-host");
    if (panels) htmx.process(panels);
    if (sheetEl) htmx.process(sheetEl);
    const actions = document.getElementById("res-sheet-actions");
    if (actions) htmx.process(actions);
    if (payHost && !payHost.hidden) htmx.process(payHost);
  }

  document.body.addEventListener("htmx:afterSwap", function (e) {
    const targetId = e.detail.target.id;

    if (targetId === "res-sheet-panels") {
      const xhr = e.detail.xhr;
      if (xhr && isSheetMutationXhr(xhr)) {
        finishSheetMutationRefresh(xhr);
      } else {
        syncResFoot();
        processResSheetHtmx();
      }
      if (sheet) sheet.dataset.resLoaded = "1";
      const hero = document.getElementById("res-sheet-hero");
      if (hero) hero.classList.remove("res-sheet-hero--empty");
      const loaded = document.getElementById("res-sheet-foot-loaded");
      const empty = document.getElementById("res-sheet-foot-empty");
      if (loaded) loaded.hidden = false;
      if (empty) empty.hidden = true;
      syncResTabPanels();
      markActiveGridBar();
      return;
    }

    if (targetId === "res-pay-modal-host") {
      const host = e.detail.target;
      host.hidden = false;
      document.body.classList.add("modal-open");
      processResSheetHtmx();
      setResPayMethod("Cash");
      const amt = document.getElementById("resPayAmt");
      if (amt) {
        amt.focus();
        amt.select();
      }
    }
  });

  function closeResPayModal() {
    const host = document.getElementById("res-pay-modal-host");
    if (!host) return;
    host.innerHTML = "";
    host.hidden = true;
    document.body.classList.remove("modal-open");
  }

  function setResPayMethod(method) {
    const modal = document.getElementById("res-pay-modal");
    if (!modal) return;
    const hidden = modal.querySelector("#resPayMethod");
    const wrap = modal.querySelector("#resPayTxnWrap");
    const txn = modal.querySelector("#resPayTxn");
    if (hidden) hidden.value = method;
    if (wrap) wrap.hidden = method !== "bKash";
    if (txn) {
      const bkash = method === "bKash";
      txn.required = bkash;
      txn.disabled = !bkash;
      if (!bkash) txn.value = "";
    }
    modal.querySelectorAll("[data-res-pay-method]").forEach(function (btn) {
      btn.classList.toggle("on", btn.getAttribute("data-res-pay-method") === method);
    });
  }

  document.body.addEventListener("click", function (e) {
    const closeBtn = e.target.closest("[data-res-pay-close]");
    if (closeBtn) {
      closeResPayModal();
      return;
    }
    const methodBtn = e.target.closest("[data-res-pay-method]");
    if (methodBtn && document.getElementById("res-pay-modal")) {
      setResPayMethod(methodBtn.getAttribute("data-res-pay-method"));
    }
  });

  document.body.addEventListener("resPayClose", closeResPayModal);

  document.body.addEventListener("click", function (e) {
    const copyBtn = e.target.closest("[data-copy]");
    if (!copyBtn || !sheet || !sheet.contains(copyBtn)) return;
    const text = copyBtn.getAttribute("data-copy") || "";
    if (!text || !navigator.clipboard) return;
    navigator.clipboard.writeText(text).catch(function () {});
  });

  bootstrapFromResQuery();

  const hit = document.querySelector(".bar.hit");
  const wrap = document.getElementById("gridWrap");
  if (hit && wrap) {
    const hr = hit.getBoundingClientRect();
    const wr = wrap.getBoundingClientRect();
    if (hr.top < wr.top + 60 || hr.bottom > wr.bottom) {
      wrap.scrollTop += hr.top - wr.top - 120;
    }
  }
})();