(function () {
  const prefersReduced =
    window.matchMedia &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const EASE_MS = 300;

  /** Smooth height for details without .panel-reveal (older browsers). */
  function bindDetailsFallback(details) {
    if (details.querySelector(".panel-reveal")) return;
    if (!window.CSS || !CSS.supports || CSS.supports("selector(details::details-content)")) {
      return;
    }

    const inner = details.querySelector(".panel-inner") || details.querySelector(":scope > :not(summary)");
    if (!inner) return;

    const summary = details.querySelector("summary");
    if (!summary) return;

    summary.addEventListener("click", function (e) {
      if (prefersReduced) return;

      e.preventDefault();
      if (details.open) {
        const h = inner.scrollHeight;
        inner.style.overflow = "hidden";
        inner.style.height = h + "px";
        inner.offsetHeight;
        inner.style.transition = "height " + EASE_MS + "ms cubic-bezier(0.32, 0.72, 0, 1), opacity 0.2s ease";
        inner.style.height = "0";
        inner.style.opacity = "0";
        inner.addEventListener(
          "transitionend",
          function done(ev) {
            if (ev.propertyName !== "height") return;
            inner.removeEventListener("transitionend", done);
            details.open = false;
            inner.style.height = "";
            inner.style.opacity = "";
            inner.style.overflow = "";
            inner.style.transition = "";
          },
          { once: false }
        );
      } else {
        details.open = true;
        inner.style.overflow = "hidden";
        inner.style.height = "0";
        inner.style.opacity = "0";
        inner.offsetHeight;
        inner.style.transition = "height " + EASE_MS + "ms cubic-bezier(0.32, 0.72, 0, 1), opacity 0.25s ease";
        inner.style.height = inner.scrollHeight + "px";
        inner.style.opacity = "1";
        inner.addEventListener(
          "transitionend",
          function done(ev) {
            if (ev.propertyName !== "height") return;
            inner.removeEventListener("transitionend", done);
            inner.style.height = "";
            inner.style.overflow = "";
            inner.style.opacity = "";
            inner.style.transition = "";
          },
          { once: false }
        );
      }
    });
  }

  function initCollapsibles() {
    document.querySelectorAll("details.tcard-panel, details.collapse-anim").forEach(bindDetailsFallback);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initCollapsibles);
  } else {
    initCollapsibles();
  }
})();