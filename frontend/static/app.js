// Mendly front-end: small progressive enhancements, no framework.
// All server calls send the CSRF token from <body data-csrf="...">.

const csrf = document.body.dataset.csrf;

// --- Toast: short confirmation message in the corner --------------------
let toastTimer;
function toast(message, kind = "ok") {
  const el = document.getElementById("toast");
  el.textContent = message;               // textContent, never innerHTML: no XSS
  el.className = `toast glass show ${kind}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 2600);
}

async function postJSON(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
    body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}

// --- Chart bars: width comes from data-pct (CSP forbids inline style attributes)
requestAnimationFrame(() => {
  document.querySelectorAll(".bar-fill[data-pct]").forEach((bar) => {
    const pct = Number(bar.dataset.pct);
    bar.style.width = pct > 0 ? `${Math.max(pct, 3)}%` : "0";
  });
});

// --- Donut chart: ring segments come from the legend's counts and dot colours
document.querySelectorAll("[data-donut]").forEach((ring) => {
  const items = [...document.querySelectorAll(`#${ring.dataset.donut} li[data-n]`)];
  const total = items.reduce((sum, li) => sum + Number(li.dataset.n), 0);
  if (!total) return;                       // empty state keeps the neutral CSS ring
  let acc = 0;
  const stops = items.map((li) => {
    const color = getComputedStyle(li.querySelector(".dot")).backgroundColor;
    const from = (acc / total) * 100;
    acc += Number(li.dataset.n);
    return `${color} ${from}% ${(acc / total) * 100}%`;
  });
  ring.style.background = `conic-gradient(${stops.join(", ")})`;
});

// --- Staff dropdowns: status / urgency / assignee save instantly ---------
document.querySelectorAll("select[data-field]").forEach((select) => {
  let previous = select.value;
  select.addEventListener("change", async () => {
    const id = select.closest("[data-id]").dataset.id;
    select.disabled = true;
    try {
      const data = await postJSON(`/api/reports/${id}`, { field: select.dataset.field, value: select.value });
      previous = select.value;
      toast(data.message);
      if (select.dataset.field === "urgency") {
        // recolour the select and the row stripe to the new level
        const lvl = data.level.toLowerCase();
        select.className = select.className.replace(/lvl-(critical|high|medium|low)(?!-)/g, "").trim() + ` lvl-${lvl}`;
        const row = select.closest("tr");
        if (row) row.className = `row-${lvl}`;
      }
    } catch (err) {
      select.value = previous;  // undo on failure
      toast(err.message, "error");
    } finally {
      select.disabled = false;
    }
  });
});

// --- New report form: "already reported here?" + "affects me too" -------
const building = document.getElementById("building");
if (building) {
  const panel = document.getElementById("similar");
  const list = document.getElementById("similar-list");

  const form = document.getElementById("report-form");
  const hint = document.getElementById("similar-hint");

  async function loadSimilar() {
    if (!building.value) { list.replaceChildren(); panel.hidden = true; return; }
    // Send what the student has typed so the server can rank open reports by meaning
    const text = `${form.elements.title.value}. ${form.elements.description.value}`.trim();
    const params = new URLSearchParams({ building_id: building.value, text: text.length > 2 ? text : "" });
    const res = await fetch(`/api/similar?${params}`);
    const { items = [], ranked = false } = await res.json().catch(() => ({}));
    list.replaceChildren();
    panel.hidden = items.length === 0;
    hint.textContent = ranked
      ? "These open reports in this building look similar to what you've described."
      : "Open issues in this building. Keep typing and we'll match them to your description.";

    for (const item of items) {
      // Build elements with textContent so report titles are never parsed as HTML
      const li = document.createElement("li");
      li.className = "neu-in";
      const text = document.createElement("div");
      const title = document.createElement("div");
      title.className = "s-title";
      title.textContent = item.title;
      const meta = document.createElement("div");
      meta.className = "s-meta";
      meta.textContent = `${item.category} · ${item.room} · ${item.metoo_count} affected too`;
      text.append(title, meta);
      if (item.similarity !== undefined) {
        const match = document.createElement("span");
        match.className = `match mono ${item.match === "same" ? "same" : ""}`;
        match.textContent = `${Math.round(item.similarity * 100)}% ${item.match === "same" ? "likely the same" : "similar"}`;
        text.append(match);
      }

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn btn-ghost";
      btn.textContent = item.mine ? "✓ Added" : "Affects me too";
      btn.disabled = Boolean(item.mine);
      btn.addEventListener("click", async () => {
        btn.disabled = true;
        try {
          const data = await postJSON(`/api/reports/${item.id}/metoo`, {});
          btn.textContent = "✓ Added";
          meta.textContent = `${item.category} · ${item.room} · ${data.metoo_count} affected too`;
          toast(data.message);
        } catch (err) {
          btn.disabled = false;
          toast(err.message, "error");
        }
      });
      li.append(text, btn);
      list.append(li);
    }
  }
  // Re-check while typing, but wait until the student pauses for 600 ms
  let typingTimer;
  const debounced = () => { clearTimeout(typingTimer); typingTimer = setTimeout(loadSimilar, 600); };
  building.addEventListener("change", loadSimilar);
  form.elements.title.addEventListener("input", debounced);
  form.elements.description.addEventListener("input", debounced);
  loadSimilar();
}

// --- Staff chatbot (Ask Mendly): RAG answers from /api/staff/chat --------
// Everything is added with textContent / DOM nodes, never innerHTML, so report text
// and AI answers can't inject HTML. The chat is kept in sessionStorage so a reload
// doesn't lose it (best effort: private windows may block storage).
const chat = document.querySelector("[data-chat]");
if (chat) {
  const log = document.getElementById("chat-log");
  const form = document.getElementById("chat-form");
  const input = document.getElementById("chat-input");
  const send = document.getElementById("chat-send");
  const suggest = document.getElementById("chat-suggest");
  const KEY = "mendly-staff-chat";
  let history = [];
  try { history = JSON.parse(sessionStorage.getItem(KEY) || "[]"); } catch { history = []; }
  const save = () => { try { sessionStorage.setItem(KEY, JSON.stringify(history.slice(-20))); } catch { /* ignore */ } };

  // "#12" in an answer becomes a link to report 12
  function linkify(el, text) {
    text.split(/(#\d+)/).forEach((part) => {
      if (/^#\d+$/.test(part)) {
        const a = document.createElement("a");
        a.href = `/reports/${part.slice(1)}`;
        a.textContent = part;
        el.append(a);
      } else {
        el.append(document.createTextNode(part));
      }
    });
  }

  function addMessage(role, text, extra = {}) {
    const msg = document.createElement("div");
    msg.className = `msg ${role === "user" ? "me" : "bot"}${extra.error ? " error" : ""}`;
    const p = document.createElement("p");
    p.className = "msg-text";
    if (role === "user") p.textContent = text; else linkify(p, text);
    msg.append(p);

    if (extra.sources && extra.sources.length) {
      const label = { report: "Open report", fix: "Past fix", guide: "Guide" };
      const list = document.createElement("ul");
      list.className = "msg-sources";
      extra.sources.forEach((s) => {
        const li = document.createElement("li");
        const a = document.createElement("a");
        a.href = s.url;
        const kind = document.createElement("span");
        kind.className = `src-kind src-${s.kind}`;
        kind.textContent = label[s.kind] || s.kind;
        const title = document.createElement("strong");
        title.textContent = s.id ? `#${s.id} ${s.title}` : s.title;
        const meta = document.createElement("small");
        meta.textContent = [s.meta, `${Math.round(s.score * 100)}% match`].filter(Boolean).join(" · ");
        a.append(kind, title, meta);
        if (s.note) {
          const note = document.createElement("em");
          note.textContent = s.note;
          a.append(note);
        }
        li.append(a);
        list.append(li);
      });
      msg.append(list);
    }
    log.append(msg);
    log.scrollTop = log.scrollHeight;
    return msg;
  }

  history.forEach((t) => addMessage(t.role, t.text, { sources: t.sources }));
  if (history.length) suggest.hidden = true;

  async function ask(question) {
    question = question.trim();
    if (question.length < 2 || send.disabled) return;
    suggest.hidden = true;
    addMessage("user", question);
    input.value = "";
    send.disabled = true;
    const thinking = addMessage("assistant", "Looking through reports, past fixes and guides…");
    thinking.classList.add("thinking");
    try {
      const prior = history.map(({ role, text }) => ({ role, text }));
      const data = await postJSON("/api/staff/chat", { message: question, history: prior });
      thinking.remove();
      let text = data.answer;
      if (!text) {
        text = data.sources.length
          ? `The AI answer isn't available right now (${data.ai_error || "no answer"}). These are the closest matches:`
          : `The AI answer isn't available right now (${data.ai_error || "no answer"}), and nothing in Mendly matched that question.`;
      }
      addMessage("assistant", text, { sources: data.sources, error: !data.answer });
      history.push({ role: "user", text: question }, { role: "assistant", text, sources: data.sources });
      save();
    } catch (err) {
      thinking.remove();
      addMessage("assistant", err.message, { error: true });
    } finally {
      send.disabled = false;
      input.focus();
    }
  }

  form.addEventListener("submit", (e) => { e.preventDefault(); ask(input.value); });
  input.addEventListener("keydown", (e) => {          // Enter sends, Shift+Enter adds a line
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(input.value); }
  });
  suggest.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-ask]");
    if (btn) ask(btn.dataset.ask);
  });
  document.getElementById("chat-clear").addEventListener("click", () => {
    history = [];
    save();
    log.querySelectorAll(".msg:not(:first-child)").forEach((m) => m.remove());
    suggest.hidden = false;
    input.focus();
  });
}
