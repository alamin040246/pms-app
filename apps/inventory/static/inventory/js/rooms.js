(function () {
  const search = document.getElementById("rooms-search");
  const table = document.getElementById("rooms-table");
  const emptyMsg = document.getElementById("rooms-search-empty");
  if (search && table) {
    function syncGroups() {
      table.querySelectorAll("tbody.room-group").forEach(function (tbody) {
        const rows = tbody.querySelectorAll("tr.room-row");
        const visible = Array.prototype.filter.call(rows, function (r) {
          return !r.hidden;
        });
        const grp = tbody.querySelector("tr.grp");
        if (grp) grp.hidden = visible.length === 0;
      });
    }

    function applyFilter() {
      const q = search.value.trim().toLowerCase();
      let anyVisible = false;
      table.querySelectorAll("tr.room-row").forEach(function (row) {
        const text = row.textContent.toLowerCase();
        const show = !q || text.includes(q);
        row.hidden = !show;
        if (show) anyVisible = true;
      });
      syncGroups();
      if (emptyMsg) emptyMsg.hidden = !q || anyVisible;
    }

    search.addEventListener("input", applyFilter);
    search.addEventListener("search", applyFilter);
  }

  const editSheet = document.getElementById("room-edit-sheet");
  const deleteForm = document.getElementById("room-delete-form");
  const confirmLayer = document.getElementById("room-delete-confirm");
  const confirmBody = document.getElementById("room-delete-confirm-body");
  const confirmBtn = document.getElementById("room-delete-confirm-btn");
  const deleteId = document.getElementById("room-delete-id");

  const titleEl = document.getElementById("room-edit-title");
  const editId = document.getElementById("room-edit-id");
  const typeSelect = document.getElementById("room-edit-type");
  const floorSelect = document.getElementById("room-edit-floor");
  const typeNote = document.getElementById("room-edit-type-note");

  if (!editSheet && !confirmLayer) return;

  let lockedTypeInput = document.getElementById("room-edit-type-locked");

  function syncHallTypeOptions(isHall) {
    if (!typeSelect) return;
    Array.prototype.forEach.call(typeSelect.options, function (opt) {
      const hall = opt.dataset.isHall === "1";
      if (isHall) {
        opt.hidden = !hall;
        opt.disabled = !hall;
      } else {
        opt.hidden = hall;
        opt.disabled = hall;
      }
    });
  }

  function setTypeFieldLocked(locked, typeId) {
    if (!typeSelect) return;
    if (locked) {
      typeSelect.disabled = true;
      typeSelect.removeAttribute("name");
      if (!lockedTypeInput) {
        lockedTypeInput = document.createElement("input");
        lockedTypeInput.type = "hidden";
        lockedTypeInput.name = "room_type";
        lockedTypeInput.id = "room-edit-type-locked";
        typeSelect.insertAdjacentElement("afterend", lockedTypeInput);
      }
      lockedTypeInput.value = typeId;
    } else {
      typeSelect.disabled = false;
      typeSelect.setAttribute("name", "room_type");
      if (lockedTypeInput) {
        lockedTypeInput.remove();
        lockedTypeInput = null;
      }
    }
  }

  function populateEditSheet(btn) {
    const id = btn.dataset.roomId;
    const number = btn.dataset.roomNumber;
    const typeId = btn.dataset.roomType;
    const floorId = btn.dataset.floor;
    const typeLocked = btn.dataset.typeLocked === "1";
    const isHall = btn.dataset.isHall === "1";

    if (titleEl) titleEl.textContent = "Edit room " + number;
    if (editId) editId.value = id;

    syncHallTypeOptions(isHall);
    if (typeSelect) {
      typeSelect.value = typeId;
      setTypeFieldLocked(typeLocked, typeId);
    }
    if (floorSelect) floorSelect.value = floorId;
    if (typeNote) typeNote.hidden = !typeLocked;
  }

  if (editSheet) {
    document.addEventListener(
      "click",
      function (e) {
        const btn = e.target.closest("[data-open-room-edit]");
        if (!btn) return;
        populateEditSheet(btn);
      },
      true
    );

    const openOnLoad = editSheet.dataset.openEditOnLoad;
    if (openOnLoad && editSheet._openSheet) {
      const btn = document.querySelector(
        '[data-open-room-edit][data-room-id="' + openOnLoad + '"]'
      );
      if (btn) {
        populateEditSheet(btn);
        editSheet._openSheet();
      }
    }
  }

  function closeDeleteConfirm() {
    if (!confirmLayer) return;
    confirmLayer.classList.remove("is-open");
    setTimeout(function () {
      if (!confirmLayer.classList.contains("is-open")) {
        confirmLayer.hidden = true;
      }
    }, 280);
  }

  function openDeleteConfirm(roomId, roomNumber) {
    if (!confirmLayer || !deleteForm) return;
    if (deleteId) deleteId.value = roomId;
    if (confirmBody) {
      confirmBody.textContent =
        "Room " +
        roomNumber +
        " will be removed from the property. This can't be undone.";
    }
    confirmLayer.hidden = false;
    requestAnimationFrame(function () {
      requestAnimationFrame(function () {
        confirmLayer.classList.add("is-open");
        if (confirmBtn) confirmBtn.focus();
      });
    });
  }

  document.addEventListener("click", function (e) {
    const del = e.target.closest("[data-room-delete]");
    if (del) {
      if (del.disabled) return;
      e.preventDefault();
      e.stopPropagation();
      openDeleteConfirm(del.dataset.roomId, del.dataset.roomNumber);
      return;
    }
    if (e.target.closest("[data-close-room-delete-confirm]")) {
      closeDeleteConfirm();
    }
  });

  if (confirmBtn && deleteForm) {
    confirmBtn.addEventListener("click", function () {
      deleteForm.submit();
    });
  }

  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    if (confirmLayer && !confirmLayer.hidden) {
      closeDeleteConfirm();
    }
  });
})();