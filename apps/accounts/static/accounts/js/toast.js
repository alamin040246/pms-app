(function () {
  const TOAST_MS = 3000;
  const ICONS = {
    check:
      '<svg class="ic toast-ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 14L8.5 17.5L19 6.5"/></svg>',
    warn:
      '<svg class="ic toast-ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M13.9248 21H10.0752C5.44476 21 3.12955 21 2.27636 19.4939C1.42317 17.9879 2.60736 15.9914 4.97574 11.9985L6.90057 8.75333C9.17559 4.91778 10.3131 3 12 3C13.6869 3 14.8244 4.91777 17.0994 8.75332L19.0243 11.9985C21.3926 15.9914 22.5768 17.9879 21.7236 19.4939C20.8704 21 18.5552 21 13.9248 21Z"/><path d="M12 9V13"/><path d="M12.125 16.75H12M12.25 16.75C12.25 16.8881 12.1381 17 12 17C11.8619 17 11.75 16.8881 11.75 16.75C11.75 16.6119 11.8619 16.5 12 16.5C12.1381 16.5 12.25 16.6119 12.25 16.75Z"/></svg>',
    x: '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 6L6.00081 17.9992M17.9992 18L6 6.00085"/></svg>',
  };

  const root = document.getElementById("app-toast");
  if (!root) return;

  let hideTimer = null;
  let queue = [];
  let draining = false;

  function tagsToKind(tags) {
    const t = (tags || "").split(/\s+/);
    if (t.indexOf("error") !== -1 || t.indexOf("danger") !== -1) return "bad";
    if (t.indexOf("warning") !== -1) return "warn";
    return "ok";
  }

  function clearTimer() {
    if (hideTimer) {
      clearTimeout(hideTimer);
      hideTimer = null;
    }
  }

  function hideToast(done) {
    clearTimer();
    root.classList.remove("show");
    const finish = function () {
      root.hidden = true;
      root.innerHTML = "";
      if (done) done();
    };
    if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setTimeout(finish, 280);
    } else {
      finish();
    }
  }

  function renderToast(text, kind) {
    const bad = kind === "bad" || kind === "error";
    const icon = bad || kind === "warn" ? ICONS.warn : ICONS.check;
    root.className = "toast" + (bad ? " bad" : kind === "warn" ? " warn" : "");
    root.innerHTML =
      icon +
      '<span class="toast-text">' +
      escapeHtml(text) +
      '</span><button type="button" class="btn sm icon ghost toast-dismiss" aria-label="Dismiss notification">' +
      ICONS.x +
      "</button>";
    root.hidden = false;
    requestAnimationFrame(function () {
      root.classList.add("show");
    });
    const dismiss = root.querySelector(".toast-dismiss");
    if (dismiss) {
      dismiss.addEventListener("click", function () {
        hideToast(drainQueue);
      });
    }
    clearTimer();
    hideTimer = setTimeout(function () {
      hideToast(drainQueue);
    }, TOAST_MS);
  }

  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function drainQueue() {
    if (!queue.length) {
      draining = false;
      return;
    }
    draining = true;
    const next = queue.shift();
    renderToast(next.text, next.kind);
  }

  function showToast(text, kind) {
    if (!text) return;
    queue.push({ text: text, kind: kind || "ok" });
    if (!draining) drainQueue();
  }

  window.BedluToast = {
    show: showToast,
    dismiss: function () {
      queue = [];
      hideToast(function () {
        draining = false;
      });
    },
  };

  const flash = document.getElementById("flash-messages");
  if (flash) {
    flash.querySelectorAll("[data-flash]").forEach(function (el) {
      queue.push({
        text: el.textContent.trim(),
        kind: tagsToKind(el.getAttribute("data-tags")),
      });
    });
    flash.remove();
    if (queue.length && !draining) drainQueue();
  }
})();