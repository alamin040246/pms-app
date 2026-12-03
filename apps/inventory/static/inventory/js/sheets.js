(function () {
  const SCRIM_MS = 300;
  const reduced =
    window.matchMedia &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function showScrim(scrim) {
    if (!scrim) return;
    scrim.hidden = false;
    if (reduced) {
      scrim.classList.add("is-visible");
      return;
    }
    requestAnimationFrame(function () {
      requestAnimationFrame(function () {
        scrim.classList.add("is-visible");
      });
    });
  }

  function hideScrim(scrim) {
    if (!scrim) return;
    scrim.classList.remove("is-visible");
    const delay = reduced ? 0 : SCRIM_MS;
    setTimeout(function () {
      if (!scrim.classList.contains("is-visible")) {
        scrim.hidden = true;
      }
    }, delay);
  }

  function bindSheet(sheet) {
    const scrimId = sheet.dataset.scrim;
    const scrim = scrimId ? document.getElementById(scrimId) : null;
    const openSelector = sheet.dataset.openSelector;
    const closeSelector = sheet.dataset.closeSelector;
    if (!openSelector || !closeSelector) return;

    function openSheet() {
      showScrim(scrim);
      requestAnimationFrame(function () {
        sheet.classList.add("open");
      });
      sheet.setAttribute("aria-hidden", "false");
      document.body.classList.add("sheet-open");
      const first = sheet.querySelector(".inp:not([type=hidden])");
      if (first) {
        setTimeout(function () {
          first.focus();
        }, reduced ? 50 : 320);
      }
    }

    function closeSheet() {
      sheet.classList.remove("open");
      hideScrim(scrim);
      sheet.setAttribute("aria-hidden", "true");
      if (!document.querySelector(".sheet.open")) {
        document.body.classList.remove("sheet-open");
      }
    }

    document.body.addEventListener("click", function (e) {
      if (openSelector && e.target.closest(openSelector)) {
        const opener = e.target.closest(openSelector);
        if (opener && !sheet.contains(opener)) {
          openSheet();
        }
      }
    });

    document.body.addEventListener("click", function (e) {
      if (!closeSelector) return;
      const closer = e.target.closest(closeSelector);
      if (!closer) return;
      if (closer === scrim || sheet.contains(closer)) {
        closeSheet();
      }
    });

    if (scrim) {
      scrim.addEventListener("click", closeSheet);
    }

    sheet._closeSheet = closeSheet;
    sheet._openSheet = openSheet;

    if (sheet.dataset.openOnLoad === "true") {
      openSheet();
    }
  }

  document.querySelectorAll(".sheet[data-sheet]").forEach(bindSheet);

  window.bedluOpenSheet = function (sheetId) {
    const sheet = document.getElementById(sheetId);
    if (sheet && typeof sheet._openSheet === "function") {
      sheet._openSheet();
    }
  };

  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    const open = document.querySelector(".sheet.open");
    if (open && open._closeSheet) open._closeSheet();
  });
})();