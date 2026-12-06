(function () {
  const profileSheet = document.getElementById("guest-profile-sheet");
  const formSheet = document.getElementById("guest-form-sheet");
  const profileScrim = document.getElementById("guest-scrim");
  const formScrim = document.getElementById("guest-form-scrim");

  const FORM_CREATE_URL = "/guests/sheet/form/";
  const SCRIM_MS = 300;

  function formEditUrl(id) {
    return "/guests/sheet/" + id + "/edit/";
  }

  function sheetUrl(id) {
    const row = document.querySelector('tr[data-guest-sheet-url][data-guest-id="' + id + '"]');
    if (row) return row.getAttribute("data-guest-sheet-url");
    return "/guests/sheet/" + id + "/";
  }

  function csrfToken() {
    const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  }

  document.body.addEventListener("htmx:configRequest", function (e) {
    const token = csrfToken();
    if (token) e.detail.headers["X-CSRFToken"] = token;
  });

  function openSheetEl(sheet, scrim) {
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

  function closeSheetEl(sheet, scrim) {
    if (!sheet) return;
    sheet.classList.remove("open");
    sheet.setAttribute("aria-hidden", "true");
    if (scrim) {
      scrim.classList.remove("is-visible");
      setTimeout(function () {
        if (!scrim.classList.contains("is-visible")) scrim.hidden = true;
      }, SCRIM_MS);
    }
    if (!document.querySelector(".sheet.open")) {
      document.body.classList.remove("sheet-open");
    }
  }

  function openProfileSheet() {
    openSheetEl(profileSheet, profileScrim);
  }

  function closeProfileSheet() {
    closeSheetEl(profileSheet, profileScrim);
    clearGuestQueryParams(["guest", "saved"]);
  }

  function openFormSheet() {
    if (profileSheet && profileSheet.classList.contains("open")) {
      closeSheetEl(profileSheet, profileScrim);
    }
    openSheetEl(formSheet, formScrim);
  }

  function closeFormSheet() {
    closeSheetEl(formSheet, formScrim);
    clearGuestQueryParams(["mode"]);
  }

  function clearGuestQueryParams(keys) {
    const url = new URL(window.location.href);
    let changed = false;
    keys.forEach(function (k) {
      if (url.searchParams.has(k)) {
        url.searchParams.delete(k);
        changed = true;
      }
    });
    if (changed) {
      window.history.replaceState({}, "", url.pathname + url.search + url.hash);
    }
  }

  function setGuestQueryParam(key, value) {
    const url = new URL(window.location.href);
    if (value == null || value === "") {
      url.searchParams.delete(key);
    } else {
      url.searchParams.set(key, value);
    }
    window.history.replaceState({}, "", url.pathname + url.search + url.hash);
  }

  function syncGuestTabPanels() {
    const tabBar = document.getElementById("guest-sheet-tabs");
    const panels = document.getElementById("guest-sheet-panels");
    if (!tabBar || !panels) return;
    const active = tabBar.querySelector("[data-guest-tab].on");
    const key = (active && active.getAttribute("data-guest-tab")) || "stays";
    panels.querySelectorAll("[data-guest-panel]").forEach(function (panel) {
      panel.hidden = panel.getAttribute("data-guest-panel") !== key;
    });
  }

  function syncProfileFoot() {
    const code = document.getElementById("guest-sheet-code");
    const loaded = document.getElementById("guest-sheet-foot-loaded");
    const empty = document.getElementById("guest-sheet-foot-empty");
    const open = code && code.textContent && code.textContent.indexOf("·") !== -1;
    if (loaded) loaded.hidden = !open;
    if (empty) empty.hidden = open;
  }

  function replaceFromDoc(doc, id) {
    const src = doc.getElementById(id);
    const dst = document.getElementById(id);
    if (src && dst) dst.replaceWith(src.cloneNode(true));
  }

  function applyProfileChromeFromHtml(html) {
    if (!html) return;
    const doc = new DOMParser().parseFromString(html, "text/html");
    ["guest-sheet-code", "guest-sheet-hero", "guest-sheet-foot-loaded", "guest-sheet-foot-empty"].forEach(
      function (id) {
        replaceFromDoc(doc, id);
      }
    );
  }

  function applyFormChromeFromHtml(html) {
    if (!html) return;
    const doc = new DOMParser().parseFromString(html, "text/html");
    replaceFromDoc(doc, "guest-form-sheet-code");
    replaceFromDoc(doc, "guest-form-sheet-foot");
  }

  function loadProfileSheet(guestId, tab) {
    if (!window.htmx || !guestId) return Promise.resolve();
    const url = sheetUrl(guestId) + (tab ? "?tab=" + encodeURIComponent(tab) : "");
    profileSheet.dataset.guestId = String(guestId);
    openProfileSheet();
    setGuestQueryParam("guest", guestId);
    clearGuestQueryParams(["mode"]);
    return htmx.ajax("GET", url, {
      target: "#guest-sheet-panels",
      swap: "innerHTML",
    }).then(function () {
      syncProfileFoot();
      syncGuestTabPanels();
      const hero = document.getElementById("guest-sheet-hero");
      if (hero) hero.classList.remove("res-sheet-hero--empty");
    });
  }

  function loadFormSheet(url) {
    if (!window.htmx) return Promise.resolve();
    openFormSheet();
    return htmx.ajax("GET", url, {
      target: "#guest-form-sheet-body",
      swap: "innerHTML",
    });
  }

  document.body.addEventListener("click", function (e) {
    const row = e.target.closest("tr[data-guest-sheet-url]");
    if (row && !e.target.closest("a, button")) {
      const id = row.getAttribute("data-guest-id");
      loadProfileSheet(id, "stays");
      return;
    }

    const createBtn = e.target.closest("[data-open-guest-create]");
    if (createBtn) {
      e.preventDefault();
      setGuestQueryParam("mode", "create");
      clearGuestQueryParams(["guest"]);
      loadFormSheet(FORM_CREATE_URL);
      return;
    }

    const editBtn = e.target.closest("[data-open-guest-form]");
    if (editBtn) {
      const id = editBtn.getAttribute("data-guest-id");
      if (id) {
        setGuestQueryParam("guest", id);
        setGuestQueryParam("mode", "edit");
        loadFormSheet(formEditUrl(id));
      }
    }
  });

  document.body.addEventListener("keydown", function (e) {
    const row = e.target.closest("tr[data-guest-sheet-url]");
    if (row && (e.key === "Enter" || e.key === " ")) {
      e.preventDefault();
      loadProfileSheet(row.getAttribute("data-guest-id"), "stays");
    }
    if (e.key === "Escape") {
      if (formSheet && formSheet.classList.contains("open")) {
        closeFormSheet();
      } else if (profileSheet && profileSheet.classList.contains("open")) {
        closeProfileSheet();
      }
    }
  });

  document.body.addEventListener("click", function (e) {
    const tab = e.target.closest("[data-guest-tab]");
    if (!tab || !profileSheet || !profileSheet.contains(tab)) return;
    const key = tab.getAttribute("data-guest-tab");
    const tabBar = document.getElementById("guest-sheet-tabs");
    tabBar.querySelectorAll("[data-guest-tab]").forEach(function (btn) {
      const on = btn.getAttribute("data-guest-tab") === key;
      btn.classList.toggle("on", on);
      btn.setAttribute("aria-selected", on ? "true" : "false");
    });
    syncGuestTabPanels();
  });

  if (profileScrim) {
    profileScrim.addEventListener("click", closeProfileSheet);
  }
  if (formScrim) {
    formScrim.addEventListener("click", closeFormSheet);
  }

  document.body.addEventListener("click", function (e) {
    if (e.target.closest("[data-close-guest]") && !e.target.closest("#guest-form-sheet")) {
      closeProfileSheet();
    }
    if (e.target.closest("[data-close-guest-form]")) {
      closeFormSheet();
    }
  });

  document.body.addEventListener("click", function (e) {
    const copyBtn = e.target.closest("[data-copy]");
    if (!copyBtn || !profileSheet || !profileSheet.contains(copyBtn)) return;
    const text = copyBtn.getAttribute("data-copy") || "";
    if (text && navigator.clipboard) {
      navigator.clipboard.writeText(text).catch(function () {});
    }
  });

  document.body.addEventListener("htmx:afterSwap", function (e) {
    if (e.detail.target.id === "guest-sheet-panels") {
      const xhr = e.detail.xhr;
      if (xhr) applyProfileChromeFromHtml(xhr.responseText);
      syncProfileFoot();
      syncGuestTabPanels();
      const hero = document.getElementById("guest-sheet-hero");
      if (hero) hero.classList.remove("res-sheet-hero--empty");
      if (window.htmx) htmx.process(e.detail.target);
    }
    if (e.detail.target.id === "guest-form-sheet-body") {
      const xhr = e.detail.xhr;
      if (xhr) applyFormChromeFromHtml(xhr.responseText);
      if (window.htmx) {
        htmx.process(e.detail.target);
        htmx.process(formSheet);
      }
    }
  });

  function bootstrapFromQuery() {
    const params = new URLSearchParams(window.location.search);
    const guest = params.get("guest");
    const mode = params.get("mode");
    if (mode === "create") {
      loadFormSheet(FORM_CREATE_URL);
      return;
    }
    if (mode === "edit" && guest) {
      loadFormSheet(formEditUrl(guest));
      return;
    }
    if (guest) {
      loadProfileSheet(guest, "stays");
    }
    if (params.get("saved") && window.BedluToast) {
      window.BedluToast.show("Guest profile saved.", "ok");
      clearGuestQueryParams(["saved"]);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bootstrapFromQuery);
  } else {
    bootstrapFromQuery();
  }
})();