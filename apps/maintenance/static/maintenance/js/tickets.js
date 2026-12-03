(function () {
  function qs(sel, root) {
    return (root || document).querySelector(sel);
  }

  function bindTicketCostToggle(root) {
    const scope = root || document;
    const amt = qs("[data-tkt-cost]", scope);
    const money = qs("[data-tkt-money]", scope);
    const payee = qs("[data-tkt-payee]", scope);
    if (!amt || !money) return;

    const sync = () => {
      const on = (parseFloat(amt.value) || 0) > 0;
      money.hidden = !on;
      if (payee) payee.disabled = !on;
    };
    amt.addEventListener("input", sync);
    sync();
  }

  document.addEventListener("htmx:afterSwap", (ev) => {
    if (ev.detail.target.id !== "ticket-detail-inner") return;
    bindTicketCostToggle(ev.detail.target);
    if (typeof window.bedluOpenSheet === "function") {
      window.bedluOpenSheet("ticket-detail-sheet");
    }
  });

  document.addEventListener("DOMContentLoaded", () => {
    bindTicketCostToggle(document);
  });
})();