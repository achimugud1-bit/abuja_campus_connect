/* Abuja Campus Connect — Campus Brain (AI study assistant) chat UI */
const $ = (id) => document.getElementById(id);
const box = $("aiMessages");
const CARD_ICON = { note: "📝", group: "👥", event: "📅", internship: "💼", page: "🏆" };
const DEFAULT_CHIPS = [
  { label: "Summarise a note", message: "Summarise a note" },
  { label: "Plan my exam in 7 days", message: "Make a study plan for my exam in 7 days" },
  { label: "Internships for my skills", message: "Which internships match my skills?" },
  { label: "Find a Python study group", message: "Find a study group for Python" },
  { label: "What is SIWES?", message: "What is SIWES?" },
  { label: "How do I earn XP?", message: "How do I earn XP?" },
];
let busy = false;

/* Small, safe markdown: escape first, then **bold**, *italic*, `code`, bullet lists, numbered lists */
function md(text) {
  const lines = esc(text).split("\n");
  let html = "", list = null;
  const inline = (s) => s
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*(?!\s)(.+?)\*/g, "$1<em>$2</em>")
    .replace(/`(.+?)`/g, "<code>$1</code>");
  const close = () => { if (list) { html += `</${list}>`; list = null; } };
  for (const raw of lines) {
    const line = raw.trimEnd();
    let m;
    if ((m = line.match(/^\s*[-•]\s+(.*)/))) { if (list !== "ul") { close(); html += "<ul>"; list = "ul"; } html += `<li>${inline(m[1])}</li>`; }
    else if ((m = line.match(/^\s*\d+[.)]\s+(.*)/))) { if (list !== "ol") { close(); html += "<ol>"; list = "ol"; } html += `<li>${inline(m[1])}</li>`; }
    else if (!line.trim()) { close(); }
    else { close(); html += `<p>${inline(line)}</p>`; }
  }
  close();
  return html;
}

function scrollDown() { box.scrollTop = box.scrollHeight; }

function userBubble(text) {
  $("aiWelcome")?.remove();
  box.insertAdjacentHTML("beforeend", `<div class="ai-msg user"><div class="ai-bubble">${esc(text)}</div></div>`);
  scrollDown();
}

function botBubble(m) {
  $("aiWelcome")?.remove();
  const el = document.createElement("div");
  el.className = "ai-msg bot";
  let extra = "";
  if (m.plan && m.plan.length) {
    extra += `<div class="plan-table">${m.plan.map((d) => `
      <div class="plan-day"><div class="plan-day-head"><b>Day ${d.day}</b><span>${esc(d.phase)}</span></div>
      <ul>${d.tasks.map((t) => `<li><label><input type="checkbox" /> <span>${esc(t)}</span></label></li>`).join("")}</ul></div>`).join("")}</div>`;
  }
  if (m.flashcards && m.flashcards.length) {
    extra += `<div class="flash-deck">${m.flashcards.map((c, i) => `
      <div class="flash" data-i="${i}">
        <span class="flash-n">${i + 1}/${m.flashcards.length}</span>
        <p class="flash-q">${esc(c.question)}</p>
        <p class="flash-a" hidden>${esc(c.answer)}</p>
        <button type="button" class="link-btn flash-btn">Reveal answer</button>
      </div>`).join("")}</div>`;
  }
  if (m.cards && m.cards.length) {
    extra += `<div class="ai-cards">${m.cards.map((c) => `
      <a class="ai-card" href="${esc(c.link)}">
        <span class="ai-card-ic">${CARD_ICON[c.type] || "•"}</span>
        <span class="ai-card-body"><strong>${esc(c.title)}</strong><small>${esc(c.subtitle || "")}</small></span>
        ${c.badge ? `<span class="ai-card-badge">${esc(c.badge)}</span>` : ""}
      </a>`).join("")}</div>`;
  }
  el.innerHTML = `<div class="ai-avatar"></div>
    <div class="ai-bubble">${md(m.reply || m.content || "")}${extra}
      ${m.engine ? `<span class="ai-meta">${esc(m.engine)}</span>` : ""}
    </div>`;
  el.querySelectorAll(".flash-btn").forEach((b) => b.addEventListener("click", () => {
    const a = b.parentElement.querySelector(".flash-a");
    a.hidden = !a.hidden;
    b.parentElement.classList.toggle("flipped", !a.hidden);
    b.textContent = a.hidden ? "Reveal answer" : "Hide answer";
  }));
  box.appendChild(el);
  scrollDown();
}

function renderChips(chips) {
  const list = chips && chips.length ? chips : DEFAULT_CHIPS;
  $("aiChips").innerHTML = list.map((c, i) => `<button type="button" class="ai-chip" data-i="${i}">${esc(c.label)}</button>`).join("");
  $("aiChips").querySelectorAll(".ai-chip").forEach((b) => b.addEventListener("click", () => {
    const c = list[Number(b.dataset.i)];
    ask(c.message, c.mode, c.note_id);
  }));
}

async function ask(message, mode, noteId) {
  message = (message || "").trim();
  if (!message || busy) return;
  busy = true; $("aiSend").disabled = true;
  userBubble(message);
  box.insertAdjacentHTML("beforeend", `<div class="ai-msg bot" id="typing"><div class="ai-avatar"></div><div class="ai-bubble typing"><i></i><i></i><i></i></div></div>`);
  scrollDown();
  try {
    const body = { message };
    if (mode) body.mode = mode;
    if (noteId) body.note_id = Number(noteId);
    const r = await fetch("/api/assistant", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const d = await r.json();
    $("typing")?.remove();
    if (!d.ok) { botBubble({ reply: "⚠️ " + d.error }); }
    else { botBubble(d); renderChips(d.chips); }
  } catch {
    $("typing")?.remove();
    botBubble({ reply: "⚠️ Couldn't reach the server. Check your connection and try again." });
  }
  busy = false; $("aiSend").disabled = false;
  $("aiText").focus();
}

$("aiForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const t = $("aiText").value;
  $("aiText").value = ""; autoGrow();
  ask(t);
});
function autoGrow() { const t = $("aiText"); t.style.height = "auto"; t.style.height = Math.min(t.scrollHeight, 160) + "px"; }
$("aiText").addEventListener("input", autoGrow);
$("aiText").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("aiForm").requestSubmit(); }
});

/* Study tools */
async function loadNotes() {
  const d = await (await fetch("/api/notes")).json();
  const notes = d.notes || [];
  $("notePick").innerHTML = notes.length
    ? notes.map((n) => `<option value="${n.id}">${esc(n.title)}${n.subject ? " · " + esc(n.subject) : ""}</option>`).join("")
    : `<option value="">No notes yet</option>`;
}
function pickedNote() {
  const s = $("notePick");
  if (!s.value) { showToast("Share a note on the dashboard first."); return null; }
  return { id: s.value, title: s.options[s.selectedIndex].text.split(" · ")[0] };
}
$("doSummary").addEventListener("click", () => { const n = pickedNote(); if (n) ask(`Summarise “${n.title}”`, "summarize", n.id); });
$("doCards").addEventListener("click", () => { const n = pickedNote(); if (n) ask(`Flashcards for “${n.title}”`, "flashcards", n.id); });
$("doPlan").addEventListener("click", () => {
  const course = $("planCourse").value.trim();
  if (!course) { $("planCourse").focus(); showToast("Type the course first, e.g. CSC 201."); return; }
  ask(`Make a study plan for ${course} exam in ${$("planDays").value} days`);
});

$("clearChat").addEventListener("click", async () => {
  if (!confirm("Clear your chat history with Campus Brain?")) return;
  await fetch("/api/assistant/history", { method: "DELETE" });
  location.reload();
});

/* History */
(async function init() {
  renderChips();
  loadNotes();
  const d = await (await fetch("/api/assistant/history")).json();
  (d.messages || []).forEach((m) => (m.role === "user" ? userBubble(m.content) : botBubble({ ...m, reply: m.content })));
  scrollDown();
})();
