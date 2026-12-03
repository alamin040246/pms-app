(function () {
  /** Avoid browser step mismatch (“nearest valid values…”) on amount/qty fields. */
  function relaxNumberSteps(root) {
    var scope = root && root.querySelectorAll ? root : document;
    scope.querySelectorAll("input[type='number']").forEach(function (inp) {
      inp.step = "any";
    });
  }

  function init() {
    relaxNumberSteps(document);
    if (typeof MutationObserver === "undefined" || !document.body) return;
    new MutationObserver(function (mutations) {
      mutations.forEach(function (m) {
        m.addedNodes.forEach(function (node) {
          if (node.nodeType !== 1) return;
          if (node.matches && node.matches("input[type='number']")) {
            node.step = "any";
          } else {
            relaxNumberSteps(node);
          }
        });
      });
    }).observe(document.body, { childList: true, subtree: true });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();