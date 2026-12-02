(function () {
  const sheet = document.getElementById("nb-booking-sheet");
  if (!sheet) return;

  const scrim = document.getElementById("nb-scrim");
  const bodyEl = document.getElementById("nb-steps");
  const footEl = document.getElementById("nb-foot");
  const openBtns = document.querySelectorAll("[data-open-booking]");

  const cfg = {
    today: sheet.dataset.today || "",
    availabilityUrl: sheet.dataset.availabilityUrl || "",
    guestsUrl: sheet.dataset.guestsUrl || "",
    createUrl: sheet.dataset.createUrl || "",
    canRate: sheet.dataset.canRate === "1",
    sources: [],
  };

  function normalizeSources(raw) {
    if (Array.isArray(raw)) return raw;
    if (typeof raw === "string") {
      try {
        const parsed = JSON.parse(raw);
        return Array.isArray(parsed) ? parsed : [];
      } catch (e) {
        return [];
      }
    }
    return [];
  }

  const srcEl = document.getElementById("nb-booking-sources");
  if (srcEl) {
    try {
      cfg.sources = normalizeSources(JSON.parse(srcEl.textContent));
    } catch (e) {
      cfg.sources = [];
    }
  }

  const DOWS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

  let NB = null;
  let availTypes = [];
  let availTimer = null;
  let guestResults = [];
  let guestMatchMore = 0;
  let guestStepReady = false;
  const guestPickById = Object.create(null);

  const IC_SEARCH =
    '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M17 17L21 21"/><path d="M19 11C19 6.58172 15.4183 3 11 3C6.58172 3 3 6.58172 3 11C3 15.4183 6.58172 19 11 19C15.4183 19 19 15.4183 19 11Z"/></svg>';

  const IC_CHECK =
    '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 14L8.5 17.5L19 6.5"/></svg>';

  const ID_TYPES = ["NID", "Driving licence", "Passport"];
  const DOC_MAX = 10 * 1024 * 1024;
  const ID_ART = {
    front:
      '<svg viewBox="0 0 48 30" aria-hidden="true"><rect x=".75" y=".75" width="46.5" height="28.5" rx="3.5" fill="none" stroke="currentColor" stroke-width="1.5"/><rect x="6" y="8" width="11" height="14" rx="1.5" fill="currentColor" opacity=".35"/><path d="M22 10h20M22 15h20M22 20h13" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>',
    back:
      '<svg viewBox="0 0 48 30" aria-hidden="true"><rect x=".75" y=".75" width="46.5" height="28.5" rx="3.5" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M6 8h36M6 12.5h24" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/><path d="M7 18v6M10 18v6M14 18v6M17 18v6M21 18v6M25 18v6M28 18v6M32 18v6M35 18v6M39 18v6M41 18v6" stroke="currentColor" stroke-width="1.5"/></svg>',
  };

  let idDropBound = false;

  function idTwoSided(type) {
    return type !== "Passport";
  }

  function idSideName(type, side) {
    if (!idTwoSided(type)) return "Photo page";
    return side === "back" ? "Back side" : "Front side";
  }

  function docKind(doc) {
    if (!doc) return "";
    return (doc.type || "").indexOf("image/") === 0 ? "Image" : "PDF";
  }

  function docFrom(file) {
    if (!/^image\/|^application\/pdf$/.test(file.type)) {
      if (window.BedluToast) {
        window.BedluToast.show("Upload a photo or a PDF of the ID.", "bad");
      }
      return null;
    }
    if (file.size > DOC_MAX) {
      if (window.BedluToast) {
        window.BedluToast.show(
          "That file is over 10 MB. Take a smaller photo.",
          "bad"
        );
      }
      return null;
    }
    return {
      name: file.name,
      type: file.type,
      size: file.size,
      url: URL.createObjectURL(file),
      file: file,
    };
  }

  function dropDoc(d) {
    if (d && d.url) URL.revokeObjectURL(d.url);
  }

  function dropNgDocs() {
    if (!NB || !NB.ng) return;
    dropDoc(NB.ng.doc);
    dropDoc(NB.ng.docBack);
  }

  function idTypePickHtml(cur) {
    return (
      '<div class="nb-id-seg" role="radiogroup" aria-label="ID type">' +
      ID_TYPES.map(function (t) {
        return (
          '<button type="button" role="radio" class="' +
          (t === cur ? "on" : "") +
          '" data-nb-id-type="' +
          esc(t) +
          '">' +
          esc(t) +
          "</button>"
        );
      }).join("") +
      "</div>"
    );
  }

  function idSlotHtml(side, label, doc, opts) {
    const multi = opts && opts.multi;
    const hint = (opts && opts.hint) || "Click or drop a photo or PDF";
    if (!doc) {
      return (
        '<label class="id-slot" data-nb-id-src="ng" data-nb-id-side="' +
        side +
        '"><input type="file" class="id-file" accept="image/*,application/pdf"' +
        (multi ? " multiple" : "") +
        ' data-nb-id-pick="' +
        side +
        '" aria-label="' +
        esc(label) +
        ': upload photo or PDF"><span class="id-art">' +
        ID_ART[side] +
        "</span><b>" +
        esc(label) +
        '</b><span class="small muted id-how">' +
        esc(hint) +
        "</span></label>"
      );
    }
    const thumb =
      docKind(doc) === "Image"
        ? '<button type="button" class="id-thumb" data-nb-id-preview="' +
          side +
          '" aria-label="Preview ' +
          esc(label) +
          '"><img src="' +
          esc(doc.url) +
          '" alt=""></button>'
        : '<button type="button" class="id-thumb" data-nb-id-preview="' +
          side +
          '" aria-label="Preview ' +
          esc(label) +
          '"><span class="small">PDF</span></button>';
    return (
      '<div class="id-slot filled" data-nb-id-src="ng" data-nb-id-side="' +
      side +
      '">' +
      thumb +
      '<div class="id-meta"><b>' +
      IC_CHECK +
      esc(label) +
      '</b><span class="small muted id-name" title="' +
      esc(doc.name) +
      '">' +
      esc(doc.name) +
      '</span></div><div class="id-acts"><label class="btn sm filebtn">Replace<input type="file" class="id-file" accept="image/*,application/pdf" data-nb-id-pick="' +
      side +
      '" aria-label="Replace ' +
      esc(label) +
      '"></label><button type="button" class="btn sm ghost" data-nb-id-rm="' +
      side +
      '">Remove</button></div></div>'
    );
  }

  function idSlotsHtml(type, front, back) {
    const two = idTwoSided(type);
    const both = two && !front && !back;
    const hintBack =
      front && docKind(front) === "PDF"
        ? "Skip this if the PDF has both sides"
        : "Click or drop a photo or PDF";
    let h =
      '<div class="id-slots' +
      (two ? "" : " one") +
      '">' +
      idSlotHtml("front", idSideName(type, "front"), front, {
        multi: both,
      });
    if (two) {
      h += idSlotHtml("back", idSideName(type, "back"), back, {
        multi: both,
        hint: hintBack,
      });
    }
    h += "</div>";
    const bothPending =
      two && front && back && !front.at && !back.at;
    if (bothPending) {
      h +=
        '<button type="button" class="btn sm ghost" data-nb-id-swap>Swap front and back</button>';
    }
    return h;
  }

  function refreshNgIdBlock() {
    const el = document.getElementById("ngIdBlock");
    if (!el || !NB.ng) return;
    el.innerHTML =
      idTypePickHtml(NB.ng.idType) + idSlotsHtml(NB.ng.idType, NB.ng.doc, NB.ng.docBack);
    bindNewGuestIdHandlers();
  }

  function idAdd(side, fileList) {
    if (!NB.ng) return;
    const files = Array.from(fileList || []).slice(0, 2);
    const docs = files.map(docFrom).filter(Boolean);
    if (!docs.length) return;
    const two = idTwoSided(NB.ng.idType);
    const other = side === "back" ? "front" : "back";
    const place = function (s, d) {
      const key = s === "back" ? "docBack" : "doc";
      dropDoc(NB.ng[key]);
      NB.ng[key] = d;
    };
    place(two ? side : "front", docs[0]);
    const otherKey = side === "back" ? "doc" : "docBack";
    const second = docs[1] && two && !NB.ng[otherKey];
    if (second) {
      place(other, docs[1]);
    } else if (docs[1]) {
      dropDoc(docs[1]);
    }
    refreshNgIdBlock();
    renderFoot();
  }

  function bindIdDropOnce() {
    if (idDropBound) return;
    idDropBound = true;
    bodyEl.addEventListener("dragover", function (e) {
      const slot = e.target.closest(".id-slot[data-nb-id-src]");
      if (!slot || slot.classList.contains("filled")) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = "copy";
      slot.classList.add("drag");
    });
    bodyEl.addEventListener("dragleave", function (e) {
      const slot = e.target.closest(".id-slot[data-nb-id-src]");
      if (slot && !slot.contains(e.relatedTarget)) {
        slot.classList.remove("drag");
      }
    });
    bodyEl.addEventListener("drop", function (e) {
      const slot = e.target.closest(".id-slot[data-nb-id-src]");
      if (!slot || slot.classList.contains("filled")) return;
      e.preventDefault();
      slot.classList.remove("drag");
      idAdd(slot.getAttribute("data-nb-id-side"), e.dataTransfer.files);
    });
  }

  function bindNewGuestIdHandlers() {
    bodyEl.querySelectorAll("[data-nb-id-type]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        if (!NB.ng) return;
        NB.ng.idType = btn.getAttribute("data-nb-id-type");
        if (!idTwoSided(NB.ng.idType) && NB.ng.docBack) {
          dropDoc(NB.ng.docBack);
          NB.ng.docBack = null;
        }
        refreshNgIdBlock();
      });
    });
    bodyEl.querySelectorAll("[data-nb-id-pick]").forEach(function (inp) {
      inp.addEventListener("change", function () {
        const side = inp.getAttribute("data-nb-id-pick");
        idAdd(side, inp.files);
        inp.value = "";
      });
    });
    bodyEl.querySelectorAll("[data-nb-id-rm]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        if (!NB.ng) return;
        const side = btn.getAttribute("data-nb-id-rm");
        const key = side === "back" ? "docBack" : "doc";
        dropDoc(NB.ng[key]);
        NB.ng[key] = null;
        refreshNgIdBlock();
        renderFoot();
      });
    });
    const swap = bodyEl.querySelector("[data-nb-id-swap]");
    if (swap) {
      swap.addEventListener("click", function () {
        if (!NB.ng) return;
        const f = NB.ng.doc;
        NB.ng.doc = NB.ng.docBack;
        NB.ng.docBack = f;
        refreshNgIdBlock();
      });
    }
    bodyEl.querySelectorAll("[data-nb-id-preview]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        if (!NB.ng) return;
        const side = btn.getAttribute("data-nb-id-preview");
        const doc = side === "back" ? NB.ng.docBack : NB.ng.doc;
        if (doc && doc.url) window.open(doc.url, "_blank", "noopener");
      });
    });
  }

  function esc(s) {
    return String(s || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function digits(s) {
    return String(s || "").replace(/\D/g, "");
  }

  function phoneKey(s) {
    return digits(s).replace(/^(00)?88(?=01)/, "");
  }

  function phoneOk(s) {
    const k = phoneKey(s);
    return k.startsWith("01") ? k.length === 11 : k.length >= 7;
  }

  function phoneHint(s) {
    const k = phoneKey(s);
    return k.startsWith("01")
      ? "Bangladesh mobile numbers have 11 digits."
      : "Enter the full number.";
  }

  function isPhoneQ(s) {
    return /^[+\d\s()-]+$/.test(s) && digits(s).length > 0;
  }

  function parseIso(d) {
    const p = String(d).split("-").map(Number);
    return new Date(p[0], p[1] - 1, p[2]);
  }

  function addDays(iso, n) {
    const d = parseIso(iso);
    d.setDate(d.getDate() + n);
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const day = String(d.getDate()).padStart(2, "0");
    return y + "-" + m + "-" + day;
  }

  function nbQValue() {
    const el = document.getElementById("nbQ");
    if (!el) return (NB.q || "").trim();
    NB.q = el.value;
    return (NB.q || "").trim();
  }

  function monthYear(iso) {
    if (!iso) return "";
    const mon = [
      "Jan",
      "Feb",
      "Mar",
      "Apr",
      "May",
      "Jun",
      "Jul",
      "Aug",
      "Sep",
      "Oct",
      "Nov",
      "Dec",
    ];
    const p = String(iso).split("-");
    return mon[+p[1] - 1] + " " + p[0];
  }

  function guestQueryReady(q) {
    const raw = (q || "").trim();
    if (raw.length < 2) return false;
    if (isPhoneQ(raw) && phoneKey(raw).length < 4) return false;
    return true;
  }

  function shortDate(iso) {
    const d = parseIso(iso);
    const mon = [
      "Jan",
      "Feb",
      "Mar",
      "Apr",
      "May",
      "Jun",
      "Jul",
      "Aug",
      "Sep",
      "Oct",
      "Nov",
      "Dec",
    ];
    return d.getDate() + " " + mon[d.getMonth()];
  }

  function nbN() {
    if (!NB) return 0;
    return Math.round((parseIso(NB.co) - parseIso(NB.ci)) / 86400000);
  }

  function money(n) {
    return "৳ " + Number(n || 0).toLocaleString("en-US");
  }

  function plural(n, one, many) {
    const m = many || one + "s";
    return n === 1 ? "1 " + one : n + " " + m;
  }

  function getCookie(name) {
    const m = document.cookie.match(
      "(^|;)\\s*" + name + "\\s*=\\s*([^;]+)"
    );
    return m ? m.pop() : "";
  }

  function typeById(id) {
    return availTypes.find(function (t) {
      return String(t.type_id) === String(id);
    });
  }

  function nbV1() {
    return (
      NB.ci >= cfg.today && NB.co > NB.ci && nbN() <= 60 && nbN() >= 1
    );
  }

  function nbV2() {
    const t = typeById(NB.typeId);
    return (
      nbV1() &&
      t &&
      !t.sold_out &&
      t.fits &&
      (!NB.roomId || roomStillFree(NB.roomId))
    );
  }

  function roomStillFree(roomId) {
    const t = typeById(NB.typeId);
    if (!t) return false;
    return t.rooms.some(function (r) {
      return String(r.id) === String(roomId);
    });
  }

  function syncNgFromDom() {
    if (!NB || !NB.ng) return;
    const ngPhone = document.getElementById("ngPhone");
    const ngName = document.getElementById("ngName");
    const ngEmail = document.getElementById("ngEmail");
    if (ngPhone) NB.ng.phone = ngPhone.value;
    if (ngName) NB.ng.name = ngName.value;
    if (ngEmail) NB.ng.email = ngEmail.value;
  }

  function syncGuestPick() {
    if (!NB) return;
    if (NB.guestPick && !NB.guestId) NB.guestId = NB.guestPick.id;
    if (NB.guestId && !NB.guestPick && guestPickById[NB.guestId]) {
      NB.guestPick = guestPickById[NB.guestId];
    }
  }

  function guestReady() {
    syncNgFromDom();
    syncGuestPick();
    if (NB.guestId || NB.guestPick) return true;
    if (NB.ng) {
      return NB.ng.name.trim().length > 1 && phoneOk(NB.ng.phone);
    }
    return false;
  }

  function nbV3() {
    return nbV2() && guestReady();
  }

  function baseRate() {
    const t = typeById(NB.typeId);
    return t ? +t.base_rate : 0;
  }

  function syncStep4FromDom() {
    const rateEl = document.getElementById("nbRate");
    if (rateEl && cfg.canRate) NB.rate = +rateEl.value;
    const payAmtEl = document.getElementById("nbPayAmt");
    if (payAmtEl) NB.payAmt = payAmtEl.value;
    const txnEl = document.getElementById("nbPayTxn");
    if (txnEl) NB.payTxn = txnEl.value;
    const reasonEl = document.getElementById("nbReason");
    if (reasonEl) NB.rateReason = reasonEl.value;
  }

  function primeStep4State() {
    if (!nbV3()) return;
    if (NB.rate == null || !NB.rateTouched) NB.rate = baseRate();
    if (!NB.sourceTouched && !NB.source) NB.source = defaultSource();
    if (!NB.payTouched) NB.pay = defaultPay();
    if (!NB.payAmtTouched) NB.payAmt = (+NB.rate || 0) * nbN();
  }

  function nbV4() {
    if (!nbV3()) return false;
    primeStep4State();
    const rate = +NB.rate;
    const base = baseRate();
    if (!(rate > 0)) return false;
    if (rate < base && NB.rateReason.trim().length <= 2) return false;
    if (NB.pay === "now" && !(+NB.payAmt > 0)) return false;
    return !!NB.source;
  }

  function companyPaysGuest(g) {
    return (
      g &&
      g.company &&
      (g.company_pays === "room" || g.company_pays === "all")
    );
  }

  function defaultSource() {
    if (NB.guestPick && companyPaysGuest(NB.guestPick)) return "corporate";
    if (NB.ci === cfg.today) return "walk_in";
    return "phone";
  }

  function nbCompanyName() {
    if (NB.guestPick && companyPaysGuest(NB.guestPick)) {
      return NB.guestPick.company;
    }
    return null;
  }

  function defaultPay() {
    return NB.ci === cfg.today && !nbCompanyName() ? "now" : "arrival";
  }

  function sourceWhy() {
    const co = nbCompanyName();
    if (co) return co + " pays this guest's room";
    return NB.ci === cfg.today ? "check-in is today" : "check-in is a later date";
  }

  function sourceLabel(val) {
    for (let i = 0; i < cfg.sources.length; i++) {
      if (cfg.sources[i][0] === val) return cfg.sources[i][1];
    }
    return val;
  }

  function payMethodFieldHtml() {
    const methods = ["Cash", "bKash"];
    let h =
      '<div class="field"><span class="flabel">Method</span><div class="nb-pay-seg" role="radiogroup">';
    methods.forEach(function (m) {
      h +=
        '<button type="button" role="radio" class="' +
        (NB.payMethod === m ? "on" : "") +
        '" data-nb-pay-method="' +
        m +
        '">' +
        esc(m) +
        "</button>";
    });
    h += "</div>";
    if (NB.payMethod === "bKash") {
      h +=
        '<input id="nbPayTxn" class="inp mono" type="text" inputmode="numeric" maxlength="4" placeholder="TrxID last 4" aria-label="Last 4 digits of the bKash transaction ID" value="' +
        esc(NB.payTxn) +
        '">';
    }
    h += "</div>";
    return h;
  }

  function resetState() {
    NB = {
      ci: cfg.today,
      co: addDays(cfg.today, 1),
      adults: 1,
      children: 0,
      typeId: null,
      roomId: "",
      guestId: null,
      guestPick: null,
      ng: null,
      q: "",
      qErr: "",
      rate: null,
      rateTouched: false,
      rateReason: "",
      source: null,
      sourceTouched: false,
      pay: "arrival",
      payTouched: false,
      payAmt: "",
      payAmtTouched: false,
      payMethod: "Cash",
      payTxn: "",
      err: "",
      submitting: false,
    };
    availTypes = [];
    guestResults = [];
    guestStepReady = false;
  }

  function showScrim() {
    if (!scrim) return;
    scrim.hidden = false;
    requestAnimationFrame(function () {
      scrim.classList.add("is-visible");
    });
  }

  function hideScrim() {
    if (!scrim) return;
    scrim.classList.remove("is-visible");
    setTimeout(function () {
      if (!scrim.classList.contains("is-visible")) scrim.hidden = true;
    }, 300);
  }

  function openSheet() {
    bindIdDropOnce();
    resetState();
    renderAll();
    showScrim();
    sheet.classList.add("open");
    sheet.setAttribute("aria-hidden", "false");
    document.body.classList.add("sheet-open");
    fetchAvailability();
    const ci = document.getElementById("nbCi");
    if (ci) setTimeout(function () { ci.focus(); }, 320);
  }

  function closeSheet() {
    sheet.classList.remove("open");
    sheet.setAttribute("aria-hidden", "true");
    hideScrim();
    if (!document.querySelector(".sheet.open")) {
      document.body.classList.remove("sheet-open");
    }
  }

  openBtns.forEach(function (btn) {
    btn.addEventListener("click", openSheet);
  });
  document.querySelectorAll("[data-close-booking]").forEach(function (el) {
    el.addEventListener("click", closeSheet);
  });
  if (scrim) scrim.addEventListener("click", closeSheet);

  function fetchAvailability() {
    if (!nbV1() || !cfg.availabilityUrl) return;
    const url =
      cfg.availabilityUrl +
      "?ci=" +
      encodeURIComponent(NB.ci) +
      "&co=" +
      encodeURIComponent(NB.co) +
      "&adults=" +
      encodeURIComponent(NB.adults);
    fetch(url, { credentials: "same-origin" })
      .then(function (r) {
        return r.json();
      })
      .then(function (data) {
        availTypes = data.types || [];
        if (NB.typeId && !typeById(NB.typeId)) {
          NB.typeId = null;
          NB.roomId = "";
        }
        if (NB.roomId && !roomStillFree(NB.roomId)) {
          NB.roomId = "";
        }
        if (!NB.rateTouched && NB.typeId) {
          NB.rate = baseRate();
        }
        refreshBooking(["2", "3", "4"]);
      })
      .catch(function () {
        NB.err = "Could not load availability.";
        renderFoot();
      });
  }

  function scheduleAvailability() {
    clearTimeout(availTimer);
    availTimer = setTimeout(fetchAvailability, 280);
  }

  function hasGuestDraft() {
    return !!(NB.guestPick || NB.guestId || NB.ng);
  }

  function stepStayHtml() {
    if (!nbV1()) {
      return (
        '<div class="nb-stay-in bad"><span class="small attn">Check-out must be after check-in, from today onward.</span></div>'
      );
    }
    const n = nbN();
    return (
      '<div class="nb-stay-in"><b class="nb-stay-n">' +
      esc(plural(n, "night")) +
      '</b><div class="nb-stay-d"><span class="small muted">Check-in</span><span>' +
      esc(DOWS[parseIso(NB.ci).getDay()] + " " + shortDate(NB.ci)) +
      '</span></div><div class="nb-stay-d"><span class="small muted">Check-out</span><span>' +
      esc(DOWS[parseIso(NB.co).getDay()] + " " + shortDate(NB.co)) +
      "</span></div></div>"
    );
  }

  function refreshStep1Stay() {
    const box = document.querySelector("#st1 .nb-stay");
    if (box) box.innerHTML = stepStayHtml();
  }

  function mountStep(id, html) {
    const el = document.getElementById(id);
    if (!el) return;
    const tmp = document.createElement("div");
    tmp.innerHTML = html;
    const next = tmp.firstElementChild;
    if (next) el.replaceWith(next);
  }

  function stepHasGuestUi(st3) {
    return !!st3.querySelector("#ngPhone, #nbQ, .gsel");
  }

  function step4Interactive() {
    const st4 = document.getElementById("st4");
    if (!st4) return false;
    return !!(
      st4.querySelector(".nb-pay-seg") ||
      st4.querySelector("#nbRate") ||
      st4.querySelector("#nbTotal")
    );
  }

  function applyStepLocks() {
    const st2 = document.getElementById("st2");
    const st3 = document.getElementById("st3");
    const st4 = document.getElementById("st4");
    if (st2) st2.classList.toggle("locked", !nbV1());
    if (st3) {
      const guestOpen = hasGuestDraft() || stepHasGuestUi(st3);
      st3.classList.toggle("locked", !nbV2() && !guestOpen);
    }
    if (st4) st4.classList.remove("locked");
  }

  function revalidateAfterStayChange() {
    if (NB.typeId) {
      const t = typeById(NB.typeId);
      if (!t || t.sold_out || !t.fits) {
        NB.typeId = null;
        NB.roomId = "";
        NB.rateTouched = false;
        NB.rate = null;
      }
    }
    if (NB.roomId && !roomStillFree(NB.roomId)) {
      NB.roomId = "";
    }
    refreshStep1Stay();
    if (!nbV1()) {
      refreshBooking(["2", "3", "4"]);
      return;
    }
    refreshBooking(["2", "3", "4"]);
    scheduleAvailability();
  }

  function refreshBooking(parts) {
    const keys = parts || ["2", "3", "4"];
    if (!parts || keys.indexOf("1") >= 0) refreshStep1Stay();
    if (keys.indexOf("2") >= 0) mountStep("st2", renderStep2());
    if (keys.indexOf("3") >= 0) mountStep("st3", renderStep3());
    if (keys.indexOf("4") >= 0) mountStep("st4", renderStep4());
    applyStepLocks();
    bindStepHandlers();
    guestStepReady = nbV3();
    renderFoot();
  }

  function syncGuestResultsFromDom() {
    guestResults = [];
    guestMatchMore = 0;
    const moreEl = document.querySelector("#nbSug [data-guest-more]");
    if (moreEl) guestMatchMore = +moreEl.getAttribute("data-guest-more") || 0;
    document.querySelectorAll("#nbSug [data-nb-pick]").forEach(function (btn) {
      const g = {
        id: +btn.getAttribute("data-nb-pick"),
        name: btn.getAttribute("data-guest-name") || "",
        phone: btn.getAttribute("data-guest-phone") || "",
        email: btn.getAttribute("data-guest-email") || "",
        company: btn.getAttribute("data-guest-company") || "",
        company_pays: btn.getAttribute("data-guest-company-pays") || "none",
        stay_count: +(btn.getAttribute("data-guest-stays") || 0),
        last_stay: btn.getAttribute("data-guest-last") || null,
      };
      guestResults.push(g);
      guestPickById[g.id] = g;
    });
  }

  function renderStep1() {
    return (
      '<section class="step" id="st1"><h3><span class="stepn">1</span>Dates</h3>' +
      '<div class="nb-dates"><div class="nb-dates-f">' +
      '<div class="row2"><div class="field"><label for="nbCi">Check-in</label>' +
      '<input id="nbCi" class="inp" type="date" min="' +
      esc(cfg.today) +
      '" value="' +
      esc(NB.ci) +
      '"></div>' +
      '<div class="field"><label for="nbCo">Check-out</label>' +
      '<input id="nbCo" class="inp" type="date" min="' +
      esc(addDays(cfg.today, 1)) +
      '" value="' +
      esc(NB.co) +
      '"></div></div>' +
      '<div class="row2"><div class="field"><label for="nbAd">Adults</label>' +
      '<select id="nbAd" class="inp">' +
      [1, 2, 3, 4]
        .map(function (n) {
          return (
            '<option value="' +
            n +
            '"' +
            (n === NB.adults ? " selected" : "") +
            ">" +
            esc(plural(n, "adult")) +
            "</option>"
          );
        })
        .join("") +
      '</select></div><div class="field"><label for="nbCh">Children <span class="muted">(under 12)</span></label>' +
      '<select id="nbCh" class="inp">' +
      [0, 1, 2, 3]
        .map(function (n) {
          return (
            '<option value="' +
            n +
            '"' +
            (n === NB.children ? " selected" : "") +
            ">" +
            (n ? n + " children" : "None") +
            "</option>"
          );
        })
        .join("") +
      "</select></div></div></div>" +
      '<div class="nb-stay" aria-live="polite">' +
      stepStayHtml() +
      "</div></div></section>"
    );
  }

  function renderStep2() {
    const on = nbV1();
    let h = '<section class="step" id="st2">';
    h += "<h3><span class=\"stepn\">2</span>Room</h3>";
    if (!on) {
      h +=
        '<div class="inert"><p class="muted small">Pick valid dates to see what\'s free.</p></div></section>';
      return h;
    }
    h += '<div class="cards">';
    availTypes.forEach(function (t) {
      const dis = t.sold_out || !t.fits;
      const avLabel = !t.fits
        ? "Sleeps " + t.max_occupancy
        : t.is_hall
          ? t.free_count
            ? "Free · up to " + t.max_occupancy + " guests"
            : "Booked"
          : t.free_count + " available";
      const selected = String(NB.typeId) === String(t.type_id);
      h +=
        '<button type="button" class="tcard' +
        (selected ? " on" : "") +
        '"' +
        (dis ? " disabled" : "") +
        ' aria-pressed="' +
        (selected ? "true" : "false") +
        '" data-nb-type="' +
        t.type_id +
        '"><b>' +
        esc(t.name) +
        "</b><span" +
        (t.free_count ? "" : ' class="attn"') +
        ">" +
        esc(avLabel) +
        '</span><span class="rate">' +
        money(t.base_rate) +
        "<small>/night</small></span></button>";
    });
    h += "</div>";
    const t = typeById(NB.typeId);
    if (t && t.rooms.length) {
      const auto = t.rooms[0];
      h +=
        '<div class="field inline"><label for="nbRoom">Room number <span class="muted">(optional)</span></label>' +
        '<select id="nbRoom" class="inp"><option value="">Assign automatically' +
        (auto ? " (Room " + esc(auto.number) + ")" : "") +
        "</option>";
      t.rooms.forEach(function (r) {
        h +=
          '<option value="' +
          r.id +
          '"' +
          (String(NB.roomId) === String(r.id) ? " selected" : "") +
          ">Room " +
          esc(r.number) +
          (r.floor_code ? " · Floor " + esc(r.floor_code) : "") +
          "</option>";
      });
      h += "</select></div>";
    }
    h += "</section>";
    return h;
  }

  function guestLine(g) {
    const stays = g.stay_count || 0;
    let extra = "";
    if (stays > 1) {
      extra =
        ' · <span class="ret-t">↩' + stays + " stays</span>";
    } else if (stays === 1) {
      extra = " · 1 stay";
    }
    if (g.last_stay) {
      extra += " · last: " + esc(monthYear(g.last_stay));
    }
    return (
      '<b class="gname">' +
      esc(g.name) +
      "</b> · " +
      esc(g.phone) +
      extra
    );
  }

  function nbQEnter() {
    const raw = nbQValue();
    if (!raw) return;
    const focusFirst = function () {
      const f = bodyEl.querySelector("#nbSug [role=option]");
      if (f) f.focus();
      return !!f;
    };
    if (!isPhoneQ(raw)) {
      if (!focusFirst()) startNewGuest(raw, false);
      return;
    }
    const k = phoneKey(raw);
    const same = guestResults.filter(function (g) {
      return phoneKey(g.phone) === k;
    });
    if (same.length === 1) {
      pickGuest(same[0]);
      return;
    }
    if (same.length > 1) {
      focusFirst();
      return;
    }
    if (!phoneOk(raw)) {
      NB.qErr = phoneHint(raw);
      const errBox = document.getElementById("nbQErr");
      if (errBox) {
        errBox.innerHTML =
          '<p class="small attn nb-q-err">' + esc(NB.qErr) + "</p>";
      }
      return;
    }
    startNewGuest(raw, true);
  }

  function renderStep3() {
    const roomOk = nbV2();
    const hasGuest = hasGuestDraft();
    let h = '<section class="step" id="st3">';
    h += "<h3><span class=\"stepn\">3</span>Guest</h3>";
    if (!roomOk && !hasGuest) {
      h +=
        '<div class="inert"><p class="muted small">Choose a room type first.</p></div></section>';
      return h;
    }
    if (!roomOk && hasGuest) {
      h +=
        '<p class="small attn">Update step 2 — the room type no longer fits these dates or guests.</p>';
    }
    syncGuestPick();
    if (NB.ng) {
      const n = NB.ng;
      h +=
        '<div class="form-stack">' +
        '<div class="field"><label for="ngPhone">Mobile number</label>' +
        '<input id="ngPhone" class="inp" type="tel" enterkeyhint="next" value="' +
        esc(n.phone) +
        '" autocomplete="off" placeholder="e.g. 01712 345678">' +
        '<div id="ngPhoneNote"></div></div>' +
        '<div class="field"><label for="ngName">Full name</label>' +
        '<input id="ngName" class="inp" enterkeyhint="next" value="' +
        esc(n.name) +
        '" autocomplete="off"><div id="ngNameNote"></div></div>' +
        '<div class="field"><label for="ngEmail">Email <span class="muted">(optional)</span></label>' +
        '<input id="ngEmail" class="inp" type="email" enterkeyhint="next" value="' +
        esc(n.email) +
        '"></div>' +
        '<div class="field"><span class="flabel">ID document <span class="muted">(needed at check-in)</span></span>' +
        '<div id="ngIdBlock">' +
        idTypePickHtml(n.idType) +
        idSlotsHtml(n.idType, n.doc, n.docBack) +
        "</div></div>" +
        '<button type="button" class="btn sm ghost start" data-nb-guest-clear>Search existing guests instead</button></div>';
    } else if (guestReady() && (NB.guestPick || NB.guestId)) {
      const g = NB.guestPick || guestPickById[NB.guestId];
      if (!g) {
        h +=
          '<p class="muted small">Guest selected. Reload the guest list if this looks wrong.</p></section>';
        return h;
      }
      const co = companyPaysGuest(g);
      h +=
        '<div class="gsel"><div>' +
        guestLine(g) +
        "</div>" +
        (co
          ? '<div class="small"><span class="chip ink">Company pays room</span> ' +
            esc(g.company) +
            ".</div>"
          : "") +
        '<button type="button" class="btn sm ghost" data-nb-guest-clear>Change guest</button></div>';
    } else {
      h +=
        '<div class="field"><label for="nbQ">Mobile number</label>' +
        '<div class="search wide">' +
        IC_SEARCH +
        '<input id="nbQ" name="q" class="inp" type="tel" enterkeyhint="go" value="' +
        esc(NB.q) +
        '" placeholder="Ask the guest, e.g. 01712 345678" autocomplete="off"' +
        ' hx-get="' +
        esc(cfg.guestsUrl) +
        '"' +
        ' hx-trigger="input changed delay:280ms"' +
        ' hx-target="#nbSug"' +
        ' hx-swap="innerHTML"' +
        ' hx-include="this"></div>' +
        '<span class="small muted">Returning guests appear as you type. A name works too.</span>' +
        '<div id="nbQErr" class="nb-q-err-wrap" aria-live="polite">' +
        (NB.qErr
          ? '<p class="small attn nb-q-err">' + esc(NB.qErr) + "</p>"
          : "") +
        "</div></div>" +
        '<div id="nbSug" class="sug"></div>';
    }
    h += "</section>";
    return h;
  }

  function renderStep4() {
    const on = nbV3();
    const roomOk = nbV2();
    const guestOk = guestReady();
    let h = '<section class="step" id="st4">';
    h += "<h3><span class=\"stepn\">4</span>Rate &amp; payment</h3>";
    if (!on) {
      h += '<div class="inert">';
      if (!roomOk) {
        const t = typeById(NB.typeId);
        if (t && (t.sold_out || !t.fits)) {
          h +=
            '<p class="small attn">This room type is not available for these dates or adults. Choose another on step 2.</p>';
        } else {
          h +=
            '<p class="muted small">Choose a room type on step 2 first.</p>';
        }
      } else if (!guestOk) {
        h +=
          '<p class="muted small">Add the guest on step 3: pick someone from search or finish name and mobile (11 digits).</p>';
      } else {
        h +=
          '<p class="muted small">Complete the steps above to set rate and payment.</p>';
      }
      h += "</div></section>";
      return h;
    }
    if (NB.rate == null || !NB.rateTouched) NB.rate = baseRate();
    if (!NB.sourceTouched) NB.source = defaultSource();
    if (!NB.payTouched) NB.pay = defaultPay();
    if (!NB.payAmtTouched) NB.payAmt = NB.rate * nbN();
    const below = NB.rate < baseRate();
    const co = nbCompanyName();
    const rateField = cfg.canRate
      ? '<input id="nbRate" class="inp num-inp" type="number" min="0" step="100" value="' +
        NB.rate +
        '">'
      : '<div class="inp ro">' + money(NB.rate) + "</div>";
    h += '<div class="nb-group"><div class="row2">';
    h +=
      '<div class="field"><label for="nbRate">Rate per night</label>' +
      rateField +
      '<span class="small muted">Published: ' +
      money(baseRate()) +
      "</span></div>";
    h +=
      '<div class="field"><label>Total</label><div class="inp ro strong" id="nbTotal">' +
      money(NB.rate * nbN()) +
      "</div><span class=\"small muted\">" +
      esc(plural(nbN(), "night")) +
      "</span></div></div>";
    if (below && cfg.canRate) {
      h +=
        '<div class="field gated"><label for="nbReason">Reason for rate override <span class="attn">(required)</span></label>' +
        '<input id="nbReason" class="inp" value="' +
        esc(NB.rateReason) +
        '" placeholder="e.g. Corporate rate agreed"></div>';
    }
    h += "</div>";
    h += '<div class="nb-group"><div class="field"><span class="flabel">Payment</span>';
    h += '<div class="nb-pay-seg" role="radiogroup">';
    h +=
      '<button type="button" role="radio" class="' +
      (NB.pay === "arrival" ? "on" : "") +
      '" data-nb-pay="arrival">On arrival</button>';
    h +=
      '<button type="button" role="radio" class="' +
      (NB.pay === "now" ? "on" : "") +
      '" data-nb-pay="now">Collect now</button>';
    h += "</div>";
    if (!NB.payTouched) {
      h += '<span class="small muted">';
      if (co) {
        h +=
          esc(co) + " pays the room, so nothing is collected now.";
      } else if (NB.ci === cfg.today) {
        h += "Collect now because the guest is checking in today.";
      } else {
        h += "Paid when the guest arrives.";
      }
      h += "</span>";
    }
    h += "</div>";
    if (NB.pay === "now" && co) {
      h +=
        '<p class="small attn">' +
        esc(co) +
        " pays this guest's room. Take money only as a deposit for extras.</p>";
    }
    if (NB.pay === "now") {
      h +=
        '<div class="row2"><div class="field"><label for="nbPayAmt">Amount</label>' +
        '<div class="cur-inp"><span aria-hidden="true">৳</span>' +
        '<input id="nbPayAmt" class="inp num-inp" type="number" min="0" step="100" value="' +
        esc(NB.payAmt) +
        '"></div></div>' +
        payMethodFieldHtml() +
        "</div>";
    }
    h += "</div>";
    h += '<div class="nb-group"><div class="field"><span class="flabel">Booking source</span>';
    h += '<div class="nb-source-seg" role="radiogroup">';
    cfg.sources.forEach(function (pair) {
      const val = pair[0];
      const label = pair[1];
      h +=
        '<button type="button" role="radio" class="' +
        (NB.source === val ? "on" : "") +
        '" data-nb-source="' +
        esc(val) +
        '">' +
        esc(label) +
        "</button>";
    });
    h += "</div>";
    h +=
      '<span class="small muted">' +
      (NB.sourceTouched
        ? "Required on every booking."
        : "Set to " +
          esc(sourceLabel(NB.source)) +
          " because " +
          esc(sourceWhy()) +
          ". Change it if that's wrong.") +
      "</span></div></div>";
    h += "</section>";
    return h;
  }

  function renderFoot() {
    syncNgFromDom();
    primeStep4State();
    unlockStep4Dom();
    applyStepLocks();
    const gOk = nbV3();
    const ok = nbV4();
    const has = nbV1() && NB.typeId;
    const rate = gOk ? +NB.rate || baseRate() : baseRate();
    const total = has ? rate * nbN() : 0;
    const t = typeById(NB.typeId);
    const roomLabel =
      NB.roomId && t
        ? t.rooms.find(function (r) {
            return String(r.id) === String(NB.roomId);
          })
        : null;
    const roomNo = roomLabel
      ? "Room " + roomLabel.number
      : t
        ? t.name
        : "";
    let head = !nbV1()
      ? "Check the dates"
      : !nbV2()
        ? "Choose a room type"
        : !gOk
          ? "Add the guest"
          : NB.guestPick
            ? NB.guestPick.name
            : NB.ng
              ? NB.ng.name.trim()
              : "";
    const stay =
      nbV1() && t
        ? shortDate(NB.ci) + " → " + shortDate(NB.co) + " · " + plural(nbN(), "night")
        : "";
    const co = nbCompanyName();
    const amt = +NB.payAmt || 0;
    const collect = gOk && NB.pay === "now";
    let payPl = !gOk
      ? "Total"
      : collect
        ? amt > 0 && amt < total
          ? "Collect now"
          : "Collect now"
        : co
          ? esc(co) + " pays"
          : "Pay on arrival";
    let payLater = "";
    if (gOk && collect && amt > 0 && amt < total) {
      payLater =
        '<span class="nb-sum-later"><span class="nb-sum-dot"> · </span>' +
        money(total - amt) +
        " later</span>";
    }
    let need = "";
    if (has && !gOk && NB.ng) {
      if (NB.ng.name.trim().length <= 1) {
        need = "Enter the guest's name.";
      } else if (!phoneOk(NB.ng.phone)) {
        need = digits(NB.ng.phone)
          ? phoneHint(NB.ng.phone)
          : "Enter a valid mobile number.";
      }
    } else if (gOk && has) {
      const nightRate = +NB.rate;
      if (!(nightRate > 0)) need = "Enter the rate per night.";
      else if (nightRate < baseRate() && NB.rateReason.trim().length <= 2)
        need = "Give a reason for the lower rate.";
      else if (NB.pay === "now" && !(amt > 0))
        need = "Enter the amount to collect.";
      else if (!ok && !need) need = "Complete rate and payment (step 4).";
    }

    footEl.innerHTML =
      (NB.err ? '<p class="err">' + esc(NB.err) + "</p>" : "") +
      '<div class="nb-sum"><div class="nb-sum-l">' +
      '<div class="nb-sum-h ' +
      (gOk ? "gname" : "next") +
      '">' +
      esc(head) +
      "</div>" +
      (roomNo || stay
        ? '<div class="nb-sum-d">' +
          esc(roomNo) +
          (roomNo && stay ? " · " : "") +
          esc(stay) +
          "</div>"
        : "") +
      '</div><div class="nb-sum-r"><div class="nb-sum-pl">' +
      payPl +
      payLater +
      '</div><b class="nb-sum-t">' +
      money(collect ? amt : total) +
      "</b></div></div>" +
      (need ? '<p class="small attn nb-need">' + esc(need) + "</p>" : "") +
      '<div class="foot-act"><span class="sp"></span>' +
      (NB.ci === cfg.today
        ? '<button type="button" class="btn big" data-nb-confirm ' +
          (ok && !NB.submitting ? "" : "disabled") +
          ">Book only</button>" +
          '<button type="button" class="btn primary big" data-nb-confirm data-ci="1" ' +
          (ok && !NB.submitting ? "" : "disabled") +
          ">Book and check in</button>"
        : '<button type="button" class="btn primary big" data-nb-confirm ' +
          (ok && !NB.submitting ? "" : "disabled") +
          ">Confirm booking</button>") +
      "</div>";
    footEl.querySelectorAll("[data-nb-confirm]").forEach(function (btn) {
      btn.addEventListener("click", submitBooking);
    });
  }

  function unlockStep4Dom() {
    if (!nbV3()) return;
    if (step4Interactive()) return;
    mountStep("st4", renderStep4());
    bindStepHandlers();
  }

  function onNewGuestInput() {
    syncNgFromDom();
    if (nbV3()) refreshBooking(["4"]);
    else renderFoot();
  }

  function renderAll() {
    bodyEl.innerHTML =
      renderStep1() + renderStep2() + renderStep3() + renderStep4();
    applyStepLocks();
    bindStepHandlers();
    guestStepReady = nbV3();
    renderFoot();
  }

  function bindStepHandlers() {
    const ci = document.getElementById("nbCi");
    const co = document.getElementById("nbCo");
    const ad = document.getElementById("nbAd");
    const ch = document.getElementById("nbCh");
    if (ci) {
      ci.onchange = function () {
        NB.ci = ci.value;
        if (NB.co <= NB.ci) {
          NB.co = addDays(NB.ci, 1);
          if (co) co.value = NB.co;
        }
        NB.err = "";
        revalidateAfterStayChange();
      };
    }
    if (co) {
      co.onchange = function () {
        NB.co = co.value;
        NB.err = "";
        revalidateAfterStayChange();
      };
    }
    if (ad) {
      ad.onchange = function () {
        NB.adults = +ad.value;
        if (NB.typeId) {
          const t = typeById(NB.typeId);
          if (!t || !t.fits) {
            NB.typeId = null;
            NB.roomId = "";
            NB.rateTouched = false;
            NB.rate = null;
          }
        }
        revalidateAfterStayChange();
      };
    }
    if (ch) {
      ch.onchange = function () {
        NB.children = +ch.value;
      };
    }

    bodyEl.querySelectorAll("[data-nb-type]").forEach(function (btn) {
      btn.onclick = function () {
        if (btn.disabled) return;
        NB.typeId = btn.getAttribute("data-nb-type");
        NB.roomId = "";
        NB.rateTouched = false;
        NB.rate = null;
        refreshBooking(["2", "3", "4"]);
        const guestSearch =
          !NB.guestId && !NB.guestPick && !NB.ng && document.getElementById("nbQ");
        if (guestSearch) {
          setTimeout(function () {
            guestSearch.focus();
          }, 20);
        }
      };
    });

    const roomSel = document.getElementById("nbRoom");
    if (roomSel) {
      roomSel.onchange = function () {
        NB.roomId = roomSel.value;
        renderFoot();
      };
    }

    const q = document.getElementById("nbQ");
    if (q) {
      q.oninput = function () {
        NB.q = q.value;
        NB.qErr = "";
        guestResults = [];
        guestMatchMore = 0;
        const errBox = document.getElementById("nbQErr");
        if (errBox) errBox.innerHTML = "";
      };
      q.onkeydown = function (e) {
        if (e.key === "Enter") {
          e.preventDefault();
          nbQEnter();
        }
      };
    }

    bindGuestSugHandlers();

    const nbQ = document.getElementById("nbQ");
    if (nbQ && window.htmx) {
      window.htmx.process(nbQ);
      if (guestQueryReady((NB.q || "").trim())) {
        window.htmx.trigger(nbQ, "load");
      }
    }

    bodyEl.querySelectorAll("[data-nb-guest-clear]").forEach(function (btn) {
      btn.addEventListener("click", clearGuest);
    });

    const ngPhone = document.getElementById("ngPhone");
    const ngName = document.getElementById("ngName");
    const ngEmail = document.getElementById("ngEmail");
    if (NB.ng) {
      if (ngPhone) {
        ngPhone.oninput = function () {
          NB.ng.phone = ngPhone.value;
          renderStep3Fields();
          onNewGuestInput();
        };
      }
      if (ngName) {
        ngName.oninput = function () {
          NB.ng.name = ngName.value;
          onNewGuestInput();
        };
      }
      if (ngEmail) ngEmail.oninput = function () { NB.ng.email = ngEmail.value; };
      bindNewGuestIdHandlers();
      if (ngPhone) {
        ngPhone.onkeydown = function (e) {
          if (e.key !== "Enter") return;
          e.preventDefault();
          if (phoneOk(NB.ng.phone) && ngName) ngName.focus();
          else renderStep3Fields();
        };
      }
      if (ngName) {
        ngName.onkeydown = function (e) {
          if (e.key !== "Enter") return;
          e.preventDefault();
          if (NB.ng.name.trim().length > 1 && ngEmail) ngEmail.focus();
          else {
            const note = document.getElementById("ngNameNote");
            if (note) {
              note.innerHTML =
                '<span class="small attn">Enter the guest\'s name.</span>';
            }
          }
        };
      }
      if (ngEmail) {
        ngEmail.onkeydown = function (e) {
          if (e.key !== "Enter") return;
          e.preventDefault();
          const idBtn = bodyEl.querySelector("[data-nb-id-type].on");
          if (idBtn) idBtn.focus();
        };
      }
    }

    const rate = document.getElementById("nbRate");
    if (rate) {
      rate.oninput = function () {
        NB.rate = +rate.value;
        NB.rateTouched = true;
        if (!NB.payAmtTouched) NB.payAmt = NB.rate * nbN();
        const total = document.getElementById("nbTotal");
        if (total) total.textContent = money(NB.rate * nbN());
        refreshBooking(["4"]);
      };
    }
    const reason = document.getElementById("nbReason");
    if (reason) {
      reason.oninput = function () {
        NB.rateReason = reason.value;
        renderFoot();
      };
    }

    bodyEl.querySelectorAll("[data-nb-source]").forEach(function (btn) {
      btn.onclick = function () {
        NB.source = btn.getAttribute("data-nb-source");
        NB.sourceTouched = true;
        refreshBooking(["4"]);
      };
    });

    bodyEl.querySelectorAll("[data-nb-pay]").forEach(function (btn) {
      btn.onclick = function () {
        NB.pay = btn.getAttribute("data-nb-pay");
        NB.payTouched = true;
        refreshBooking(["4"]);
      };
    });

    bodyEl.querySelectorAll("[data-nb-pay-method]").forEach(function (btn) {
      btn.onclick = function () {
        NB.payMethod = btn.getAttribute("data-nb-pay-method");
        refreshBooking(["4"]);
      };
    });

    const payAmt = document.getElementById("nbPayAmt");
    if (payAmt) {
      payAmt.oninput = function () {
        NB.payAmt = payAmt.value;
        NB.payAmtTouched = true;
        renderFoot();
      };
    }
    const payTxn = document.getElementById("nbPayTxn");
    if (payTxn) {
      payTxn.oninput = function () {
        NB.payTxn = digits(payTxn.value).slice(0, 4);
        if (payTxn.value !== NB.payTxn) payTxn.value = NB.payTxn;
      };
    }
  }

  function bindGuestSugHandlers() {
    bodyEl.querySelectorAll("[data-nb-pick]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const id = +btn.getAttribute("data-nb-pick");
        const g =
          guestPickById[id] ||
          guestResults.find(function (x) {
            return x.id === id;
          });
        if (g) pickGuest(g);
      });
    });

    const newGuestBtn = bodyEl.querySelector("[data-nb-new-guest]");
    if (newGuestBtn) {
      newGuestBtn.addEventListener("click", function () {
        const raw = nbQValue();
        startNewGuest(raw, isPhoneQ(raw));
      });
    }
  }

  function renderStep3Fields() {
    const note = document.getElementById("ngPhoneNote");
    if (!note || !NB.ng) return;
    if (phoneOk(NB.ng.phone)) note.innerHTML = "";
    else if (digits(NB.ng.phone))
      note.innerHTML =
        '<span class="small attn">' + esc(phoneHint(NB.ng.phone)) + "</span>";
  }

  function pickGuest(g) {
    dropNgDocs();
    guestPickById[g.id] = g;
    NB.guestId = g.id;
    NB.guestPick = g;
    NB.ng = null;
    if (!NB.sourceTouched) NB.source = defaultSource();
    guestStepReady = true;
    refreshBooking(["3", "4"]);
  }

  function startNewGuest(q, isPhone) {
    NB.guestId = null;
    NB.guestPick = null;
    NB.ng = {
      name: isPhone ? "" : q.trim(),
      phone: isPhone ? q : "",
      email: "",
      idType: "NID",
      doc: null,
      docBack: null,
    };
    guestStepReady = false;
    refreshBooking(["3", "4"]);
    const f = document.getElementById(isPhone ? "ngName" : "ngPhone");
    if (f) f.focus();
    if (nbV3()) onNewGuestInput();
  }

  function clearGuest() {
    dropNgDocs();
    NB.guestId = null;
    NB.guestPick = null;
    NB.ng = null;
    NB.q = "";
    guestResults = [];
    guestMatchMore = 0;
    guestStepReady = false;
    refreshBooking(["3", "4"]);
    const q = document.getElementById("nbQ");
    if (q) q.focus();
  }

  function submitBooking(ev) {
    primeStep4State();
    unlockStep4Dom();
    syncStep4FromDom();
    if (!nbV4() || NB.submitting) return;
    const checkInNow =
      ev && ev.currentTarget && ev.currentTarget.dataset.ci === "1";
    if (
      NB.pay === "now" &&
      NB.payMethod === "bKash" &&
      digits(NB.payTxn).length !== 4
    ) {
      NB.err = "Enter the last 4 digits of the bKash transaction ID.";
      renderFoot();
      const txn = document.getElementById("nbPayTxn");
      if (txn) txn.focus();
      return;
    }
    NB.submitting = true;
    NB.err = "";
    renderFoot();
    const t = typeById(NB.typeId);
    const payload = {
      check_in: NB.ci,
      check_out: NB.co,
      adults: NB.adults,
      children: NB.children,
      room_type_id: NB.typeId,
      room_id: NB.roomId || null,
      guest_id: NB.guestId,
      guest_name: NB.ng ? NB.ng.name : "",
      guest_phone: NB.ng ? NB.ng.phone : "",
      guest_email: NB.ng ? NB.ng.email : "",
      guest_id_type: NB.ng ? NB.ng.idType : "NID",
      nightly_rate: NB.rate,
      rate_reason: NB.rateReason,
      source: NB.source,
      pay_timing: NB.pay,
      pay_amount: NB.pay === "now" ? +NB.payAmt || 0 : null,
      pay_method: NB.payMethod,
      pay_txn: NB.payTxn,
      check_in_now: checkInNow,
    };
    const hasIdFiles =
      NB.ng && ((NB.ng.doc && NB.ng.doc.file) || (NB.ng.docBack && NB.ng.docBack.file));
    let fetchOpts;
    if (hasIdFiles) {
      const fd = new FormData();
      fd.append("data", JSON.stringify(payload));
      if (NB.ng.doc && NB.ng.doc.file) {
        fd.append("guest_id_front", NB.ng.doc.file);
      }
      if (NB.ng.docBack && NB.ng.docBack.file) {
        fd.append("guest_id_back", NB.ng.docBack.file);
      }
      fetchOpts = {
        method: "POST",
        credentials: "same-origin",
        headers: { "X-CSRFToken": getCookie("csrftoken") },
        body: fd,
      };
    } else {
      fetchOpts = {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getCookie("csrftoken"),
        },
        body: JSON.stringify(payload),
      };
    }
    fetch(cfg.createUrl, fetchOpts)
      .then(function (r) {
        return r.json().then(function (data) {
          return { ok: r.ok, data: data };
        });
      })
      .then(function (res) {
        NB.submitting = false;
        if (!res.ok) {
          NB.err = res.data.error || "Could not create booking.";
          renderFoot();
          return;
        }
        sessionStorage.setItem(
          "booking_created",
          res.data.message || res.data.code || "1"
        );
        window.location.reload();
      })
      .catch(function () {
        NB.submitting = false;
        NB.err = "Network error. Try again.";
        renderFoot();
      });
  }

  const created = sessionStorage.getItem("booking_created");
  if (created) {
    sessionStorage.removeItem("booking_created");
    if (window.BedluToast) {
      window.BedluToast.show("Booking " + created + " created.", "ok");
    }
  }

  document.body.addEventListener("htmx:afterSwap", function (e) {
    const target = e.detail.target;
    if (!target || target.id !== "nbSug") return;
    syncGuestResultsFromDom();
    bindGuestSugHandlers();
    if (target.firstChild) {
      target.scrollIntoView({ block: "nearest" });
    }
  });
})();