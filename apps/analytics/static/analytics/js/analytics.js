(() => {
  function closeAllInfo() {
    document.querySelectorAll(".analytics-page .info.open").forEach((el) => {
      el.classList.remove("open");
    });
  }

  document.addEventListener("click", (e) => {
    const info = e.target.closest('.analytics-page .info[data-act="info"]');
    if (info) {
      e.preventDefault();
      const wasOpen = info.classList.contains("open");
      closeAllInfo();
      if (!wasOpen) {
        info.classList.add("open");
      }
      return;
    }
    if (!e.target.closest(".analytics-page .info")) {
      closeAllInfo();
    }
  });
})();