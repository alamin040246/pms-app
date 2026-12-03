(function () {
  document.body.addEventListener("htmx:configRequest", function (evt) {
    const el = evt.detail.elt;
    if (!el || !el.getAttribute) return;
    const target = el.getAttribute("hx-target") || "";
    if (target === "#expense-sheet-inner" || target === "#ticket-detail-inner") {
      evt.detail.headers["HX-Push-Url"] = "false";
    }
  });

  function qs(sel, root) {
    return (root || document).querySelector(sel);
  }

  function qsa(sel, root) {
    return Array.from((root || document).querySelectorAll(sel));
  }

  function payTimingIsNow(form) {
    const hidden = qs("[data-exp-pay-timing-input]", form);
    if (hidden) return hidden.value === "now";
    const now = qs('input[name="pay_timing"][value="now"]', form);
    return !!(now && now.checked);
  }

  function syncPayTiming(form) {
    if (!form) return;
    const isNow = payTimingIsNow(form);
    const nowBlock = qs("[data-exp-pay-now]", form);
    const laterBlock = qs("[data-exp-pay-later]", form);
    if (nowBlock) nowBlock.hidden = !isNow;
    if (laterBlock) laterBlock.hidden = isNow;
  }

  function setPayMethod(form, method) {
    const hidden = qs('[name="pay_method"]', form);
    if (hidden) hidden.value = method;
    qsa("[data-exp-pay-method]", form).forEach((btn) => {
      btn.classList.toggle("on", btn.getAttribute("data-exp-pay-method") === method);
    });
    const bkash = qs("[data-exp-bkash-txn]", form);
    if (bkash) bkash.hidden = method !== "bkash";
  }

  function bindPayControls(root) {
    qsa("form", root || document).forEach((form) => {
      if (!form.querySelector("[data-exp-pay-method], [data-exp-timing], [name=pay_timing]")) return;
      syncPayTiming(form);
      syncPayTimingLabels(form);
      const method = qs('[name="pay_method"]', form);
      if (method) setPayMethod(form, method.value || "cash");
    });
  }

  document.body.addEventListener("click", function (ev) {
    const timing = ev.target.closest("[data-exp-timing]");
    if (timing) {
      const form = timing.closest("form");
      if (!form) return;
      const value = timing.getAttribute("data-exp-timing");
      const hidden = qs("[data-exp-pay-timing-input]", form);
      if (hidden) {
        hidden.value = value;
        qsa("[data-exp-timing]", form).forEach((btn) => {
          btn.classList.toggle("on", btn === timing);
        });
        syncPayTiming(form);
        return;
      }
    }

    const methodBtn = ev.target.closest("[data-exp-pay-method]");
    if (methodBtn) {
      const form = methodBtn.closest("form");
      if (!form) return;
      ev.preventDefault();
      setPayMethod(form, methodBtn.getAttribute("data-exp-pay-method"));
    }
  });

  function syncPayTimingLabels(form) {
    if (!form) return;
    qsa('input[name="pay_timing"]', form).forEach((radio) => {
      const lbl = radio.closest("label");
      if (lbl) lbl.classList.toggle("on", radio.checked);
    });
  }

  document.body.addEventListener("change", function (ev) {
    if (ev.target.matches('input[name="pay_timing"]')) {
      const form = ev.target.closest("form");
      syncPayTiming(form);
      syncPayTimingLabels(form);
    }
    if (ev.target.matches("[data-exp-attachment]")) {
      const form = ev.target.closest("form");
      const nameEl = form && form.querySelector("[data-exp-file-name]");
      const file = ev.target.files && ev.target.files[0];
      if (!nameEl) return;
      if (file) {
        nameEl.textContent = file.name;
        nameEl.hidden = false;
      } else {
        nameEl.textContent = "";
        nameEl.hidden = true;
      }
    }
  });

  function bindTabSwitch() {
    qsa("[data-exp-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const tab = btn.getAttribute("data-exp-tab");
        const input = qs("#exp-tab-input");
        if (input) input.value = tab;
        const form = qs("#exp-form");
        if (form && typeof htmx !== "undefined") {
          htmx.trigger(form, "submit");
        } else if (form) {
          const url = new URL(form.action, window.location.origin);
          url.searchParams.set("tab", tab);
          window.location.href = url.toString();
        }
      });
    });
  }

  function openSheetAfterHtmx() {
    document.body.addEventListener("htmx:afterSwap", (ev) => {
      const id = ev.detail.target.id;
      if (id !== "expense-sheet-inner" && id !== "ticket-detail-inner") return;
      bindPayControls(ev.detail.target);
      const sheetId =
        id === "expense-sheet-inner" ? "expense-sheet" : "ticket-detail-sheet";
      if (typeof window.bedluOpenSheet === "function") {
        window.bedluOpenSheet(sheetId);
      }
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    bindPayControls(document);
    bindTabSwitch();
    openSheetAfterHtmx();

    qsa(".exp-row").forEach((row) => {
      row.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          const btn = qs("[data-open-expense-sheet]", row);
          if (btn) btn.click();
        }
      });
    });
  });
})();