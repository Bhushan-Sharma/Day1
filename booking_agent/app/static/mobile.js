/* Mobile chat client for the booking agent.
 *
 * The agent's reply text is always shown. On top of it, the UI turns the REAL tool
 * results of each turn into tappable components:
 *   availability results       -> time-slot / session chips
 *   prepare_* success           -> booking summary card with Confirm / Change / Cancel
 *   create_* success            -> confirmation card with the backend booking id
 *   slot gone / seats sold out  -> chips with the fresh alternatives
 * Tapping a chip or button just sends a normal chat message, so the agent (and its
 * server-side confirmation guard) stays in charge of every step.
 *
 * The host app can fix the runtime environment with ?env=clinic | flourish | auto.
 */
(() => {
  "use strict";

  const ENVS = {
    clinic: {
      title: "Clinic", subtitle: "Clinic appointments", initials: "C",
      greeting: "Hi! I can book a clinic appointment for you. What do you need?",
      starters: ["I want to book an appointment", "Show me available doctors tomorrow", "Book an appointment with Dr. Smith"],
    },
    flourish: {
      title: "Flourish", subtitle: "Classes & workshops", initials: "F",
      greeting: "Hi! I can book Flourish classes and workshops for you. What are you interested in?",
      starters: ["I want to book a class", "Show me available classes this weekend", "Book two seats for the cooking class"],
    },
    auto: {
      title: "Booking Assistant", subtitle: "Clinic & Flourish", initials: "B",
      greeting: "Hi! I can book clinic appointments and Flourish classes. How can I help?",
      starters: ["I want to book an appointment", "Book a cooking class", "Check my booking status"],
    },
  };

  const $ = (id) => document.getElementById(id);
  const app = $("app"), log = $("log"), input = $("input"), send = $("send");
  const params = new URLSearchParams(location.search);
  const lockedEnv = ENVS[params.get("env")] ? params.get("env") : null;

  const state = { sessionId: null, envType: null, active: null, busy: false, bookings: [], lastText: "" };

  // ------------------------------------------------------------------ formatting helpers
  const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  function parseLocal(iso) { // "2026-12-12T11:30" -> parts, no timezone shifting
    const [d, t = "00:00"] = String(iso).split("T");
    const [y, m, day] = d.split("-").map(Number);
    const [hh, mm] = t.split(":").map(Number);
    return { date: new Date(y, m - 1, day), hh, mm, key: d };
  }
  const fmtDay = (iso) => { const { date } = parseLocal(iso); return `${DAYS[date.getDay()]} ${date.getDate()} ${MONTHS[date.getMonth()]}`; };
  const fmtTime = (iso) => {
    const { hh, mm } = parseLocal(iso);
    return `${((hh + 11) % 12) + 1}:${String(mm).padStart(2, "0")} ${hh < 12 ? "AM" : "PM"}`;
  };
  const money = (n, cur) => `${cur === "USD" ? "$" : ""}${Number(n).toFixed(2)}${cur && cur !== "USD" ? " " + cur : ""}`;
  const shortDoctor = (name) => name.replace(/^Dr\.\s+\S+\s+/, "Dr. ");
  const titleCase = (s) => s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());

  function el(tag, attrs = {}, ...children) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === "class") node.className = v;
      else if (k === "text") node.textContent = v;
      else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
      else if (v !== undefined && v !== null && v !== false) node.setAttribute(k, v);
    }
    for (const c of children.flat()) if (c != null) node.append(c);
    return node;
  }

  // Minimal, safe markdown: escape first, then **bold** and "- " / "1. " lists.
  function renderText(text) {
    const esc = (s) => s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
    const inline = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    let html = "", list = null;
    for (const raw of String(text).split("\n")) {
      const line = raw.trim();
      const item = line.match(/^(?:[-*•]|\d+[.)])\s+(.*)$/);
      if (item) { list = list || []; list.push(`<li>${inline(item[1])}</li>`); continue; }
      if (list) { html += `<ul>${list.join("")}</ul>`; list = null; }
      if (line) html += `<p>${inline(line)}</p>`;
    }
    if (list) html += `<ul>${list.join("")}</ul>`;
    const div = el("div", { class: "bubble" });
    div.innerHTML = html || "<p>…</p>";
    return div;
  }

  const scrollDown = () => requestAnimationFrame(() => { log.scrollTop = log.scrollHeight; });

  function addRow(role, ...content) {
    const row = el("div", { class: `row ${role}` }, ...content);
    log.append(row);
    scrollDown();
    return row;
  }

  // Interactive elements are only live on the latest agent turn.
  function retireInteractive() {
    log.querySelectorAll(".live button").forEach((b) => (b.disabled = true));
    log.querySelectorAll(".live").forEach((n) => n.classList.remove("live"));
    log.querySelectorAll(".starters").forEach((n) => n.remove());
  }

  // ------------------------------------------------------------------ components
  function chips(items, { label, cls = "" } = {}) {
    const wrap = el("div", { class: `chip-group` },
      label ? el("div", { class: "chip-label", text: label }) : null,
      el("div", { class: "chips" }, items.map((it) =>
        el("button", { class: `chip ${it.sub ? "tall" : ""} ${cls}`, type: "button", onclick: () => submit(it.send) },
          it.text, it.sub ? el("small", { text: it.sub }) : null))));
    return wrap;
  }

  function slotChips(slots) {
    const providers = new Set(slots.map((s) => s.provider_id));
    const byDay = new Map();
    for (const s of slots.slice(0, 12)) {
      const day = fmtDay(s.start);
      if (!byDay.has(day)) byDay.set(day, []);
      byDay.get(day).push({
        text: fmtTime(s.start),
        sub: providers.size > 1 ? shortDoctor(s.provider_name) : null,
        send: `I'd like the ${fmtTime(s.start)} slot on ${fmtDay(s.start)} with ${s.provider_name}.`,
      });
    }
    return el("div", { class: "live" }, [...byDay].map(([day, items]) => chips(items, { label: day })));
  }

  function sessionChips(sessions) {
    const multi = new Set(sessions.map((s) => s.class_id)).size > 1;
    return el("div", { class: "live" }, chips(sessions.slice(0, 8).map((s) => ({
      text: `${fmtDay(s.start)} · ${fmtTime(s.start)}`,
      sub: `${multi ? s.class_name + " · " : ""}${s.seats_left} seats left · ${money(s.price_per_seat, s.currency)}`,
      send: `The ${s.class_name} session on ${fmtDay(s.start)} at ${fmtTime(s.start)}, please.`,
    }))));
  }

  function classChips(classes) {
    return el("div", { class: "live" }, chips(classes.slice(0, 8).map((c) => ({
      text: c.name, sub: `${money(c.price_per_seat, c.currency)} / seat · ${c.duration_minutes} min`,
      send: `${c.name}, please.`,
    }))));
  }

  function kvList(pairs) {
    return el("dl", { class: "kv" }, pairs.filter(([, v]) => v !== undefined && v !== null && v !== "" && v !== "-")
      .map(([k, v]) => el("div", {}, el("dt", { text: k }), el("dd", { text: String(v) }))));
  }

  function summaryCard(summary) {
    const pairs = Object.entries(summary).filter(([k]) => k !== "business").map(([k, v]) => [titleCase(k), v]);
    const card = el("div", { class: "card live" },
      el("div", { class: "card-head" },
        el("div", {}, el("div", { class: "card-kicker", text: "Please review" }),
          el("div", { class: "card-title", text: summary.business || "Booking summary" })),
        el("span", { class: "pill", text: "Not booked yet" })),
      kvList(pairs),
      el("div", { class: "card-actions" },
        el("button", { class: "btn primary", type: "button", onclick: () => submit("Yes, please confirm.") }, "Confirm booking"),
        el("button", { class: "btn", type: "button", onclick: () => { input.value = "I'd like to change "; autosize(); input.focus(); } }, "Change"),
        el("button", { class: "btn", type: "button", onclick: () => submit("Cancel this booking, please.") }, "Cancel")));
    return card;
  }

  function bookingPairs(b) {
    if (b.business === "clinic" || b.appointment_type_name) {
      return [
        ["Appointment", b.appointment_type_name], ["Doctor", b.provider_name],
        ["Date", fmtDay(b.start)], ["Time", fmtTime(b.start)], ["Patient", b.patient_name],
      ];
    }
    return [
      ["Class", b.class_name], ["Date", fmtDay(b.start)], ["Time", fmtTime(b.start)],
      ["Seats", b.seats], ["Total", money(b.total_price, b.currency)], ["Location", b.location],
    ];
  }

  function bookingCard(b, { kicker = "Booking confirmed" } = {}) {
    return el("div", { class: "card" },
      el("div", { class: "card-head" },
        el("div", { class: "success-icon", "aria-hidden": "true" },
          (() => { const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"); s.setAttribute("viewBox", "0 0 24 24");
            s.innerHTML = '<path d="M9 16.2 4.8 12l-1.4 1.4L9 19 21 7l-1.4-1.4z"/>'; return s; })()),
        el("div", {}, el("div", { class: "card-kicker", text: kicker }),
          el("div", { class: "card-title", text: b.class_name || b.appointment_type_name || "Booking" })),
        el("span", { class: "pill ok", text: b.status || "confirmed" })),
      el("div", { class: "booking-id" }, b.id, el("small", { text: "Reference" })),
      kvList(bookingPairs(b)));
  }

  // Build rich components for one agent turn from its tool calls (most decisive first).
  function componentsFor(calls, snapshot, replyText) {
    const latest = (pred) => [...calls].reverse().find(pred);

    const created = latest((c) => /^create_/.test(c.name) && c.ok);
    if (created) return [bookingCard({ business: snapshot.active_environment, ...created.result.data },
      { kicker: created.result.duplicate_request ? "Already booked" : "Booking confirmed" })];

    const prepared = latest((c) => /^prepare_/.test(c.name) && c.ok);
    if (prepared && snapshot.pending_booking) return [summaryCard(prepared.result.data.summary)];

    const failed = latest((c) => !c.ok && (c.result.alternative_slots || c.result.alternative_sessions));
    if (failed) {
      if (failed.result.alternative_slots?.length) return [slotChips(failed.result.alternative_slots)];
      if (failed.result.alternative_sessions?.length) return [sessionChips(failed.result.alternative_sessions)];
    }

    const avail = latest((c) => c.name === "get_clinic_availability" && c.ok);
    if (avail && avail.result.data.slots.length) return [slotChips(avail.result.data.slots)];

    const sessions = latest((c) => c.name === "get_class_availability" && c.ok);
    if (sessions && sessions.result.data.sessions.length) return [sessionChips(sessions.result.data.sessions)];

    const classes = latest((c) => c.name === "get_available_classes" && c.ok);
    if (classes && Array.isArray(classes.result.data) && classes.result.data.length > 1) return [classChips(classes.result.data)];

    // Shared portal, business still unknown and the agent asked a question -> offer both.
    if (snapshot.environment_type === "auto" && !snapshot.active_environment && /\?\s*$/.test(replyText)) {
      return [el("div", { class: "live" }, chips([
        { text: "Clinic appointment", send: "A clinic appointment." },
        { text: "Flourish class", send: "A Flourish class." },
      ]))];
    }
    return [];
  }

  // ------------------------------------------------------------------ header / theme
  function applyTheme() {
    const key = state.active || state.envType;
    const meta = ENVS[state.envType];
    app.dataset.env = key;
    $("avatar").textContent = ENVS[key]?.initials || meta.initials;
    $("title").textContent = state.active ? ENVS[state.active].title : meta.title;
    $("subtitle").lastChild.textContent = state.active ? ENVS[state.active].subtitle : meta.subtitle;
    const color = getComputedStyle(app).getPropertyValue("--accent").trim();
    document.querySelector('meta[name="theme-color"]').setAttribute("content", color || "#4f5bd5");
  }

  function updateFromSnapshot(snapshot) {
    const changed = snapshot.active_environment !== state.active;
    state.active = snapshot.active_environment;
    state.bookings = snapshot.bookings || [];
    const badge = $("badge");
    badge.textContent = state.bookings.length;
    badge.hidden = state.bookings.length === 0;
    if (changed) applyTheme();
  }

  // ------------------------------------------------------------------ networking
  async function api(path, body) {
    const res = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || `Server error (${res.status})`);
    return data;
  }

  async function startSession(envType) {
    state.envType = envType;
    state.active = null;
    log.replaceChildren();
    $("picker").hidden = true;
    $("chat").hidden = false;
    $("back").setAttribute("aria-label", lockedEnv ? "New conversation" : "Start over");
    applyTheme();
    try {
      const snapshot = await api("/api/sessions", { environment_type: envType, client_ui: "rich" });
      state.sessionId = snapshot.session_id;
      updateFromSnapshot(snapshot);
      addRow("agent", renderText(ENVS[envType].greeting));
      const starters = chips(ENVS[envType].starters.map((s) => ({ text: s, send: s })));
      starters.classList.add("starters");
      log.append(starters);
    } catch (err) {
      addRow("agent notice", renderText("I couldn't connect to the booking service. Please check your connection."),
        el("div", { class: "chips" }, el("button", { class: "chip", type: "button", onclick: () => startSession(envType) }, "Try again")));
    }
    input.focus({ preventScroll: true });
  }

  async function submit(text) {
    text = String(text || "").trim();
    if (!text || state.busy || !state.sessionId) return;
    state.busy = true;
    state.lastText = text;
    retireInteractive();
    addRow("user", el("div", { class: "bubble", text }));
    input.value = ""; autosize(); updateSend();
    const typing = addRow("agent typing", el("div", { class: "bubble", "aria-label": "Assistant is typing" }, el("i"), el("i"), el("i")));
    try {
      const data = await api("/api/chat", { session_id: state.sessionId, message: text });
      typing.remove();
      updateFromSnapshot(data.state);
      addRow("agent", renderText(data.reply), ...componentsFor(data.tool_calls || [], data.state, data.reply || ""));
    } catch (err) {
      typing.remove();
      addRow("agent notice", renderText("Sorry, I couldn't reach the server. Nothing has been booked."),
        el("div", { class: "chips live" }, el("button", { class: "chip", type: "button", onclick: () => submit(state.lastText) }, "Retry")));
    } finally {
      state.busy = false;
      updateSend();
    }
  }

  // ------------------------------------------------------------------ composer
  function autosize() { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, 120) + "px"; }
  function updateSend() { send.disabled = state.busy || !input.value.trim(); }
  input.addEventListener("input", () => { autosize(); updateSend(); });
  input.addEventListener("keydown", (e) => {
    // Enter sends on hardware keyboards; on touch keyboards the "send" key does the same.
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); submit(input.value); }
  });
  $("composer").addEventListener("submit", (e) => { e.preventDefault(); submit(input.value); });

  // ------------------------------------------------------------------ bookings sheet
  function openSheet() {
    const body = $("sheet-body");
    body.replaceChildren(...(state.bookings.length
      ? [...state.bookings].reverse().map((b) => bookingCard(b, { kicker: b.business === "clinic" ? "Clinic" : "Flourish" }))
      : [el("div", { class: "empty", text: "No bookings yet in this conversation." })]));
    $("sheet").hidden = false; $("sheet-backdrop").hidden = false;
    $("sheet-close").focus();
  }
  function closeSheet() { $("sheet").hidden = true; $("sheet-backdrop").hidden = true; $("bookings-btn").focus(); }
  $("bookings-btn").addEventListener("click", openSheet);
  $("sheet-close").addEventListener("click", closeSheet);
  $("sheet-backdrop").addEventListener("click", closeSheet);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("sheet").hidden) closeSheet(); });

  // ------------------------------------------------------------------ navigation
  document.querySelectorAll(".env-card").forEach((b) => b.addEventListener("click", () => startSession(b.dataset.env)));
  $("back").addEventListener("click", () => {
    if (lockedEnv) return startSession(lockedEnv);
    state.sessionId = null;
    $("chat").hidden = true; $("picker").hidden = false;
    delete app.dataset.env;
  });

  if (lockedEnv) startSession(lockedEnv);
})();
