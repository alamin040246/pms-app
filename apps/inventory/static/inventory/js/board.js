(function () {
  const sheet = document.getElementById("hk-sheet");
  const sheetHost = document.getElementById("hk-sheet-host");
  const scrim = document.getElementById("hk-scrim");
  const boardPanel = document.getElementById("board-panel");

  function csrfToken() {
    const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  }

  document.body.addEventListener("htmx:configRequest", function (e) {
    const token = csrfToken();
    if (token) e.detail.headers["X-CSRFToken"] = token;
  });

  function currentFilter() {
    if (!boardPanel) return "all";
    const root = boardPanel.querySelector("[data-board-filter]");
    return root ? root.getAttribute("data-board-filter") || "all" : "all";
  }

  function openSheet() {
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

  function closeSheet() {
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

  function refreshBoard() {
    if (!boardPanel || !window.htmx) return;
    const panelUrl = boardPanel.getAttribute("data-board-panel-url");
    if (!panelUrl) return;
    const f = currentFilter();
    const url = f === "clean" ? panelUrl + "?filter=clean" : panelUrl;
    htmx.ajax("GET", url, { target: "#board-panel", swap: "innerHTML" }).then(
      function () {
        htmx.process(boardPanel);
      }
    );
  }

  function showBoardToast(payload) {
    if (!payload || !payload.text || !window.BedluToast) return;
    window.BedluToast.show(payload.text, payload.kind || "ok");
    if (!payload.undo || !window.htmx) return;

    const toastRoot = document.getElementById("app-toast");
    const dismiss = toastRoot ? toastRoot.querySelector(".toast-dismiss") : null;
    if (!toastRoot || !dismiss) return;

    const existing = toastRoot.querySelector(".toast-btn");
    if (existing) existing.remove();

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn sm primary toast-btn";
    btn.textContent = "Undo";
    btn.addEventListener("click", function () {
      const undo = payload.undo;
      const targetSelector =
        undo.source === "sheet" && sheet && sheet.classList.contains("open")
          ? "#hk-sheet-host"
          : "#board-panel";
      window.BedluToast.dismiss();
      htmx
        .ajax("POST", undo.url, {
          target: targetSelector,
          swap: "innerHTML",
          values: {
            action: "undo",
            undo_status: undo.undo_status,
            source: targetSelector === "#hk-sheet-host" ? "sheet" : "tile",
            filter: currentFilter(),
          },
        })
        .then(function () {
          const el = document.querySelector(targetSelector);
          if (el) htmx.process(el);
        });
    });
    toastRoot.insertBefore(btn, dismiss);
  }

  document.body.addEventListener("click", function (e) {
    const closeBtn = e.target.closest("[data-close-hk-sheet]");
    if (closeBtn) {
      closeSheet();
      return;
    }

    const trigger = e.target.closest("[data-hk-sheet-url]");
    if (trigger && sheetHost && window.htmx) {
      e.preventDefault();
      const url = trigger.getAttribute("data-hk-sheet-url");
      if (!url) return;
      openSheet();
      htmx.ajax("GET", url, { target: "#hk-sheet-host", swap: "innerHTML" }).then(
        function () {
          htmx.process(sheetHost);
        }
      );
      return;
    }

    const oosOpen = e.target.closest("[data-hk-oos-open]");
    if (oosOpen && sheetHost) {
      const formWrap = sheetHost.querySelector("[data-hk-oos-form]");
      const actionsWrap = sheetHost.querySelector("[data-hk-actions-wrap]");
      const foot = sheetHost.querySelector("[data-hk-sheet-foot]");
      if (formWrap) formWrap.hidden = false;
      if (actionsWrap) actionsWrap.hidden = true;
      if (foot) foot.hidden = true;
      const inp = sheetHost.querySelector("#hkOosWhy");
      if (inp) setTimeout(function () { inp.focus(); }, 20);
      return;
    }

    const oosCancel = e.target.closest("[data-hk-oos-cancel]");
    if (oosCancel && sheetHost) {
      const formWrap = sheetHost.querySelector("[data-hk-oos-form]");
      const actionsWrap = sheetHost.querySelector("[data-hk-actions-wrap]");
      const foot = sheetHost.querySelector("[data-hk-sheet-foot]");
      if (formWrap) formWrap.hidden = true;
      if (actionsWrap) actionsWrap.hidden = false;
      if (foot) foot.hidden = false;
      return;
    }

    // Close open "more" popovers when clicking outside
    document.querySelectorAll("details.board-more[open]").forEach(function (det) {
      if (!det.contains(e.target)) det.removeAttribute("open");
    });
  });

  if (scrim) {
    scrim.addEventListener("click", closeSheet);
  }

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") {
      if (sheet && sheet.classList.contains("open")) {
        closeSheet();
      }
      document.querySelectorAll("details.board-more[open]").forEach(function (det) {
        det.removeAttribute("open");
      });
    }
  });

  document.body.addEventListener("boardRefresh", refreshBoard);

  document.body.addEventListener("boardToast", function (e) {
    showBoardToast(e.detail);
  });

  document.body.addEventListener("htmx:afterSwap", function (e) {
    if (!window.htmx || !e.detail || !e.detail.target) return;
    if (
      e.detail.target.id === "board-panel" ||
      e.detail.target.id === "hk-sheet-host"
    ) {
      htmx.process(e.detail.target);
    }
  });
})();
