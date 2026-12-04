/* Abuja Campus Connect — direct messaging (polling, no WebSockets needed) */
let activeId = null;
let lastMsgId = 0;
let threadTimer = null;
let searchMode = false;

const $ = (id) => document.getElementById(id);

function convoHTML(c) {
  const preview = c.last_message ? (c.last_from_me ? "You: " : "") + c.last_message : (c.university || "");
  return `
  <button type="button" class="convo ${c.id === activeId ? "active" : ""}" data-id="${c.id}">
    <span class="avatar-sm">${avatarHTML(c.avatar, c.name)}</span>
    <span class="convo-body">
      <span class="convo-top"><strong>${esc(c.name)}</strong>${c.last_at ? `<span class="convo-time">${timeAgo(c.last_at)}</span>` : ""}</span>
      <span class="convo-preview">${esc(preview)}</span>
    </span>
    ${c.unread ? `<span class="convo-unread">${c.unread}</span>` : ""}
  </button>`;
}

async function loadConversations() {
  if (searchMode) return;
  const r = await fetch("/api/conversations");
  const d = await r.json();
  const list = d.conversations || [];
  $("listLabel").textContent = "Conversations";
  $("convoList").innerHTML = list.length ? list.map(convoHTML).join("")
    : `<p class="notif-empty">No conversations yet. Search for a classmate above to say hello.</p>`;
  bindConvos();
}

async function searchPeople(q) {
  searchMode = !!q;
  if (!q) { loadConversations(); return; }
  const r = await fetch("/api/people?q=" + encodeURIComponent(q));
  const d = await r.json();
  $("listLabel").textContent = "Students";
  $("convoList").innerHTML = (d.people || []).length ? d.people.map((p) => convoHTML({ ...p, last_message: "" })).join("")
    : `<p class="notif-empty">No students match “${esc(q)}”.</p>`;
  bindConvos();
}

function bindConvos() {
  document.querySelectorAll(".convo").forEach((b) => b.addEventListener("click", () => openThread(Number(b.dataset.id))));
}

function bubble(m) {
  const mine = m.sender_id === ME_ID;
  const time = new Date(m.created_at).toLocaleTimeString("en-NG", { hour: "2-digit", minute: "2-digit" });
  return `<div class="bubble-row ${mine ? "mine" : ""}"><div class="bubble">${esc(m.content)}<span class="bubble-time">${time}${mine ? (m.is_read ? " · Seen" : " · Sent") : ""}</span></div></div>`;
}

async function openThread(id) {
  activeId = id; lastMsgId = 0;
  $("chatEmpty").hidden = true;
  $("chatThread").hidden = false;
  $("chatShell").classList.add("thread-open");
  $("chatMessages").innerHTML = `<p class="notif-empty">Loading messages...</p>`;
  document.querySelectorAll(".convo").forEach((b) => b.classList.toggle("active", Number(b.dataset.id) === id));
  history.replaceState(null, "", "/messages?to=" + id);
  await pollThread(true);
  clearInterval(threadTimer);
  threadTimer = setInterval(() => pollThread(false), 4000);
  $("chatInput").focus();
}

async function pollThread(initial) {
  if (!activeId) return;
  const id = activeId;
  // On first load fetch the whole thread; afterwards only new messages
  const r = await fetch(`/api/messages/${id}?after=${initial ? 0 : lastMsgId}`);
  const d = await r.json();
  if (id !== activeId) return;
  if (!d.ok) { showToast(d.error); return; }
  if (initial) {
    $("chatAvatar").innerHTML = avatarHTML(d.partner.avatar, d.partner.name);
    $("chatName").textContent = d.partner.name;
    $("chatName").href = "/profile/" + d.partner.id;
    $("chatUni").textContent = d.partner.university;
    $("chatMessages").innerHTML = d.messages.length ? "" : `<p class="notif-empty" id="noMsgs">No messages yet. Say hello to ${esc(d.partner.name.split(" ")[0])} 👋</p>`;
  }
  if (d.messages.length) {
    const box = $("chatMessages");
    const nearBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
    const empty = $("noMsgs"); if (empty) empty.remove();
    box.insertAdjacentHTML("beforeend", d.messages.map(bubble).join(""));
    lastMsgId = d.messages[d.messages.length - 1].id;
    if (initial || nearBottom) box.scrollTop = box.scrollHeight;
    if (!initial) { loadConversations(); refreshBadges(); }
  }
  if (initial) { loadConversations(); refreshBadges(); }
}

$("chatForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = $("chatInput");
  const content = input.value.trim();
  if (!content || !activeId) return;
  input.value = "";
  const r = await fetch(`/api/messages/${activeId}`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ content }),
  });
  const d = await r.json();
  if (!d.ok) { showToast(d.error); input.value = content; return; }
  await pollThread(false);
  $("chatMessages").scrollTop = $("chatMessages").scrollHeight;
});

$("chatBack").addEventListener("click", () => {
  $("chatShell").classList.remove("thread-open");
});

let sTimer;
$("peopleSearch").addEventListener("input", (e) => {
  clearTimeout(sTimer);
  sTimer = setTimeout(() => searchPeople(e.target.value.trim()), 250);
});

loadConversations();
setInterval(loadConversations, 12000);
if (START_WITH) openThread(START_WITH);
