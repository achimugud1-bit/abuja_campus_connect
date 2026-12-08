/* Abuja Campus Connect — dashboard (Phase 2)
   CRUD · RSVP/Join · Likes · Comments · Filters · Covers · Attachments · Saved · Share · Trending
   Shared helpers (showToast, esc, avatarHTML, timeAgo, logout) live in common.js */
const ME = { id: null };
let allEvents = [], allGroups = [], allNotes = [];
const openComments = new Set();

const ICONS = {
  cal: '<svg fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M6.75 3v2.25M17.25 3v2.25M3 18.75V7.5a2.25 2.25 0 012.25-2.25h13.5A2.25 2.25 0 0121 7.5v11.25m-18 0A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75m-18 0v-7.5A2.25 2.25 0 015.25 9h13.5A2.25 2.25 0 0121 11.25v7.5"/></svg>',
  pin: '<svg fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M15 10.5a3 3 0 11-6 0 3 3 0 016 0z"/><path stroke-linecap="round" stroke-linejoin="round" d="M19.5 10.5c0 7.142-7.5 11.25-7.5 11.25S4.5 17.642 4.5 10.5a7.5 7.5 0 1115 0z"/></svg>',
  file: '<svg fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M19.5 14.25v-2.625a3.375 3.375 0 00-3.375-3.375h-1.5A1.125 1.125 0 0113.5 7.125v-1.5a3.375 3.375 0 00-3.375-3.375H8.25m.75 12l3 3m0 0l3-3m-3 3v-6m-1.5-9H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 00-9-9z"/></svg>',
  save: '<svg fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M17.593 3.322c1.1.128 1.907 1.077 1.907 2.185V21L12 17.25 4.5 21V5.507c0-1.108.806-2.057 1.907-2.185a48.507 48.507 0 0111.186 0z"/></svg>',
  share: '<svg fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M7.217 10.907a2.25 2.25 0 100 2.186m0-2.186c.18.324.283.696.283 1.093s-.103.77-.283 1.093m0-2.186l9.566-5.314m-9.566 7.5l9.566 5.314m0 0a2.25 2.25 0 103.935 2.186 2.25 2.25 0 00-3.935-2.186zm0-12.814a2.25 2.25 0 103.933-2.185 2.25 2.25 0 00-3.933 2.185z"/></svg>',
};

/* ---------------- data ---------------- */
let feedRequest = 0;
async function loadAll() {
  const version = ++feedRequest;
  const status = document.getElementById("feedStatus");
  const cat = document.getElementById("categoryFilter").value;
  const q = document.getElementById("searchInput").value;
  const qs = `?category=${encodeURIComponent(cat)}&q=${encodeURIComponent(q)}`;
  status.textContent = "Loading campus feed…";
  try {
    const responses = await Promise.all([
      fetch("/api/me"), fetch("/api/stats"),
      fetch("/api/events" + qs), fetch("/api/groups" + qs), fetch("/api/notes" + qs),
    ]);
    if (responses.some((response) => !response.ok)) throw new Error("Feed unavailable");
    const [me, stats, events, groups, notes] = await Promise.all(responses.map(response => response.json()));
    if (version !== feedRequest) return;
    ME.id = me.user?.id ?? null;
    document.getElementById("dStudents").textContent = stats.students;
    document.getElementById("dEvents").textContent = stats.events;
    document.getElementById("dGroups").textContent = stats.groups;
    document.getElementById("dNotes").textContent = stats.notes;
    allEvents = events.events || [];
    allGroups = groups.groups || [];
    allNotes = notes.notes || [];
    render();
    status.textContent = "";
    loadTrending();
    if (activeTab() === "saved") loadSaved();
  } catch {
    if (version === feedRequest) {
      status.textContent = "The feed could not load. Change the search or category to try again.";
    }
  }
}
const activeTab = () => (document.querySelector(".tab.active") || {}).dataset?.tab || "events";

/* ---------------- shared card pieces ---------------- */
function commonActions(type, item) {
  return `
    <button class="action-btn ${item.liked ? "liked" : ""}" onclick="toggleLike('${type}',${item.id})">${item.liked ? "Liked" : "Like"} · ${item.like_count}</button>
    <button class="action-btn" onclick="toggleComments('${type}',${item.id})">Comments · ${item.comment_count}</button>
    <button class="action-btn icon ${item.is_bookmarked ? "saved" : ""}" onclick="toggleSave('${type}',${item.id})" title="${item.is_bookmarked ? "Remove from saved" : "Save for later"}">${ICONS.save}${item.is_bookmarked ? "Saved" : "Save"}</button>
    <button class="action-btn icon" onclick="openShare(event,'${type}',${item.id})" title="Share">${ICONS.share}Share</button>`;
}
function footer(label, item, kind) {
  return `<div class="item-foot"><span class="author">${label} <a class="author-link" href="/profile/${item.user_id}">${esc(item.author)}</a> · ${timeAgo(item.created_at)}</span>
    ${item.user_id === ME.id ? `<button class="del-btn" onclick="delItem('${kind}',${item.id})">Delete</button>`
      : `<button class="report-btn" type="button" onclick="openReport('${REPORT_TYPE[kind] || kind}',${item.id})" title="Report to moderators">Report</button>`}</div>`;
}
function commentsHTML(type, id) {
  const key = type + "-" + id;
  if (!openComments.has(key)) return "";
  return `<div class="comments-box">
    <div id="clist-${key}"><p class="muted" style="font-size:13px">Loading comments...</p></div>
    <form class="comment-form" onsubmit="return postComment(event,'${type}',${id})">
      <input id="cinput-${key}" placeholder="Write a comment..." maxlength="500" required />
      <button type="submit">Post</button>
    </form>
  </div>`;
}
const emptyState = (title, text) => `<div class="empty"><strong>${title}</strong><p>${text}</p></div>`;

/* ---------------- tickets (Phase 4) ---------------- */
const fmtNaira = (n) => "₦" + Number(n || 0).toLocaleString("en-NG");
function priceBadge(e) {
  if (!e.price) return `<span class="price-badge free">Free</span>`;
  const left = e.capacity ? Math.max(0, e.capacity - e.tickets_sold) : null;
  const seats = e.sold_out ? " · Sold out" : left !== null && left <= 20 ? ` · ${left} left` : "";
  return `<span class="price-badge ${e.sold_out ? "out" : ""}">${fmtNaira(e.price)}${seats}</span>`;
}
function attendButton(e) {
  if (!e.price) return `<button class="action-btn ${e.is_rsvp ? "primary" : ""}" onclick="toggleRsvp(${e.id})">${e.is_rsvp ? "Attending ✓" : "RSVP"} · ${e.rsvp_count}</button>`;
  if (e.user_id === ME.id) return `<a class="action-btn primary" href="/tickets#sales">🎟 Sales · ${e.tickets_sold}${e.capacity ? "/" + e.capacity : ""}</a>`;
  if (e.my_ticket) return `<a class="action-btn primary" href="/tickets/${esc(e.my_ticket)}">🎟 View ticket</a>`;
  if (e.sold_out) return `<button class="action-btn" disabled>Sold out</button>`;
  return `<button class="action-btn buy" onclick="buyTicket(${e.id}, this)">🎟 Get ticket · ${fmtNaira(e.price)}</button>`;
}
async function buyTicket(id, btn) {
  btn.disabled = true; const label = btn.textContent; btn.textContent = "Starting checkout...";
  try {
    const d = await postJSON(`/api/events/${id}/checkout`, {});
    if (d.ok && d.url) { location.href = d.url; return; }
    showToast(d.error || "Couldn't start checkout.");
  } catch { showToast("Network error. Check your connection and try again."); }
  btn.disabled = false; btn.textContent = label;
}

/* ---------------- render feeds ---------------- */
function render() {
  document.getElementById("eventsFeed").innerHTML = allEvents.length ? allEvents.map((e) => `
    <article class="item ${e.cover ? "has-cover" : ""}">
      ${e.cover ? `<img class="item-cover" src="/static/uploads/${esc(e.cover)}" alt="" loading="lazy" />` : ""}
      <div class="item-inner">
        <div class="tag-row"><span class="tag">${esc(e.category || "Event")}</span>${priceBadge(e)}</div>
        <h4>${esc(e.title)}</h4>
        <div class="meta"><span>${ICONS.cal} ${esc(e.date)}</span><span>${ICONS.pin} ${esc(e.location)}</span></div>
        <p>${esc(e.description)}</p>
        ${footer("Organised by", e, "events")}
        <div class="item-actions">
          ${attendButton(e)}
          ${commonActions("event", e)}
        </div>
        ${commentsHTML("event", e.id)}
      </div>
    </article>`).join("") : emptyState("No events found", "Try a different filter, or publish the first event.");

  document.getElementById("groupsFeed").innerHTML = allGroups.length ? allGroups.map((g) => `
    <article class="item">
      <span class="tag">${esc(g.category || "Study group")}</span>
      <h4>${esc(g.subject)}</h4>
      <p style="margin-top:6px">${esc(g.description)}</p>
      ${footer("Created by", g, "groups")}
      <div class="item-actions">
        <button class="action-btn ${g.is_member ? "joined" : "primary"}" onclick="toggleJoin(${g.id})">${g.is_member ? "Joined ✓" : "Join group"} · ${g.member_count}</button>
        ${commonActions("group", g)}
      </div>
      ${commentsHTML("group", g.id)}
    </article>`).join("") : emptyState("No study groups found", "Try a different filter, or start a new group.");

  document.getElementById("notesFeed").innerHTML = allNotes.length ? allNotes.map((n) => `
    <article class="item">
      <span class="tag">${esc(n.category || n.subject)}</span>
      <h4>${esc(n.title)}</h4>
      <div class="meta"><span>${esc(n.subject)}</span></div>
      <p>${esc(n.content)}</p>
      ${n.attachment ? `<a class="file-chip" href="/api/notes/${n.id}/download">${ICONS.file}<span>${esc(n.attachment_name)}</span><em>Download</em></a>` : ""}
      ${footer("Shared by", n, "notes")}
      <div class="item-actions">${commonActions("note", n)}</div>
      ${commentsHTML("note", n.id)}
    </article>`).join("") : emptyState("No notes found", "Try a different filter, or share the first note.");

  openComments.forEach((key) => {
    const [type, id] = key.split("-");
    loadComments(type, parseInt(id));
  });
}

/* ---------------- trending & suggestions ---------------- */
const TYPE_LABEL = { event: "Event", group: "Group", note: "Note" };
async function loadTrending() {
  const r = await fetch("/api/trending");
  const d = await r.json();
  const t = d.trending || [], s = d.suggested || [];
  document.getElementById("trendList").innerHTML = t.length ? t.map((x, i) => `
    <li><span class="rank">${i + 1}</span><a href="${x.link}" class="trend-link">${esc(x.title)}</a>
      <span class="trend-meta">${TYPE_LABEL[x.item_type]} · ${x.likes} ♥ · ${x.comments} 💬</span></li>`).join("")
    : `<li class="muted">Nothing trending yet.</li>`;
  document.getElementById("suggestList").innerHTML = s.length ? s.map((x) => `
    <li><div><a href="/share/${x.item_type}/${x.item_id}" class="trend-link">${esc(x.title)}</a>
      <span class="trend-meta">${TYPE_LABEL[x.item_type]} · ${esc(x.reason)}</span></div>
      <button class="action-btn primary sm" onclick="${x.item_type === "group" ? `toggleJoin(${x.item_id}, true)` : `toggleRsvp(${x.item_id}, true)`}">${x.item_type === "group" ? "Join" : "RSVP"}</button></li>`).join("")
    : `<li class="muted">You're in everything already. Nice!</li>`;
}

/* ---------------- saved ---------------- */
async function loadSaved() {
  const r = await fetch("/api/bookmarks");
  const d = await r.json();
  const list = d.bookmarks || [];
  document.getElementById("savedFeed").innerHTML = list.length ? list.map((b) => `
    <article class="item saved-item">
      <div>
        <span class="tag">${TYPE_LABEL[b.item_type]} · ${esc(b.category || "")}</span>
        <h4>${esc(b.title)}</h4>
        <div class="meta"><span>${esc(b.subtitle)}</span></div>
      </div>
      <div class="saved-actions">
        <a class="action-btn" href="${b.link}">Open</a>
        <button class="action-btn" onclick="toggleSave('${b.item_type}',${b.item_id})">Remove</button>
      </div>
    </article>`).join("") : emptyState("Nothing saved yet", "Tap “Save” on any event, group or note to keep it here.");
}

/* ---------------- comments ---------------- */
async function loadComments(type, id) {
  const el = document.getElementById(`clist-${type}-${id}`);
  if (!el) return;
  const r = await fetch(`/api/comments?item_type=${type}&item_id=${id}`);
  const d = await r.json();
  const list = d.comments || [];
  el.innerHTML = list.length ? list.map((c) => `
    <div class="comment">
      <div class="comment-avatar">${avatarHTML(c.author_avatar, c.author)}</div>
      <div class="comment-body">
        <div class="comment-meta"><a class="author-link" href="/profile/${c.user_id}">${esc(c.author)}</a> · ${timeAgo(c.created_at)}</div>
        <p>${esc(c.content)}</p>
      </div>
      ${c.user_id === ME.id ? `<button class="comment-del" onclick="delComment(${c.id})">Delete</button>` : ""}
    </div>`).join("") : `<p class="muted" style="font-size:13px">No comments yet. Be the first.</p>`;
}
function toggleComments(type, id) {
  const key = type + "-" + id;
  openComments.has(key) ? openComments.delete(key) : openComments.add(key);
  render();
}
async function postComment(e, type, id) {
  e.preventDefault();
  const input = document.getElementById(`cinput-${type}-${id}`);
  const d = await postJSON("/api/comments", { item_type: type, item_id: id, content: input.value });
  toastXP(d.message || d.error, d.xp);
  if (d.ok) loadAll();
  return false;
}
async function delComment(id) {
  if (!confirm("Delete this comment?")) return;
  const d = await (await fetch(`/api/comments/${id}`, { method: "DELETE" })).json();
  showToast(d.message || d.error);
  if (d.ok) loadAll();
}

const REPORT_TYPE = { events: "event", groups: "group", notes: "note" };

/* ---------------- toggles ---------------- */
async function toggleLike(type, id) {
  const d = await postJSON("/api/likes", { item_type: type, item_id: id });
  if (d.ok) loadAll(); else showToast(d.error);
}
async function toggleSave(type, id) {
  const d = await postJSON("/api/bookmarks", { item_type: type, item_id: id });
  showToast(d.message || d.error);
  if (d.ok) loadAll();
}
async function toggleRsvp(id, forceJoin) {
  const item = allEvents.find((e) => e.id === id);
  const method = !forceJoin && item && item.is_rsvp ? "DELETE" : "POST";
  const d = await (await fetch(`/api/events/${id}/rsvp`, { method })).json();
  toastXP(d.message || d.error, d.xp);
  if (d.ok) loadAll();
}
async function toggleJoin(id, forceJoin) {
  const item = allGroups.find((g) => g.id === id);
  const method = !forceJoin && item && item.is_member ? "DELETE" : "POST";
  const d = await (await fetch(`/api/groups/${id}/join`, { method })).json();
  toastXP(d.message || d.error, d.xp);
  if (d.ok) loadAll();
}
async function delItem(kind, id) {
  if (!confirm("Are you sure you want to delete this? This cannot be undone.")) return;
  const d = await (await fetch(`/api/${kind}/${id}`, { method: "DELETE" })).json();
  showToast(d.message || d.error);
  if (d.ok) { loadAll(); refreshLevel(); }
}
async function postJSON(url, body) {
  const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  return r.json();
}
async function uploadFile(url, field, file) {
  const fd = new FormData(); fd.append(field, file);
  const r = await fetch(url, { method: "POST", body: fd });
  try { return await r.json(); } catch { return { ok: false, error: "Upload failed." }; }
}

/* ---------------- share menu ---------------- */
function findItem(type, id) {
  return (type === "event" ? allEvents : type === "group" ? allGroups : allNotes).find((x) => x.id === id);
}
function openShare(ev, type, id) {
  ev.stopPropagation();
  const menu = document.getElementById("shareMenu");
  const item = findItem(type, id);
  const title = item ? (item.title || item.subject) : "Abuja Campus Connect";
  const url = `${location.origin}/share/${type}/${id}`;
  const text = `${title} — on Abuja Campus Connect`;
  menu.innerHTML = `
    <a target="_blank" rel="noopener" href="https://wa.me/?text=${encodeURIComponent(text + " " + url)}"><span class="sm-dot wa"></span>WhatsApp</a>
    <a target="_blank" rel="noopener" href="https://twitter.com/intent/tweet?text=${encodeURIComponent(text)}&url=${encodeURIComponent(url)}"><span class="sm-dot x"></span>X (Twitter)</a>
    <a target="_blank" rel="noopener" href="https://www.linkedin.com/sharing/share-offsite/?url=${encodeURIComponent(url)}"><span class="sm-dot li"></span>LinkedIn</a>
    ${type === "event" ? `<a href="/api/events/${id}/calendar.ics"><span class="sm-dot cal"></span>Add to calendar (.ics)</a>` : ""}
    <button type="button" id="copyLinkBtn"><span class="sm-dot link"></span>Copy link</button>
    <a href="${url}" target="_blank" rel="noopener"><span class="sm-dot open"></span>Open public page</a>`;
  const rect = ev.currentTarget.getBoundingClientRect();
  menu.hidden = false;
  const top = rect.bottom + 8 + window.scrollY;
  const left = Math.min(rect.left + window.scrollX, window.scrollX + document.documentElement.clientWidth - menu.offsetWidth - 12);
  menu.style.top = top + "px"; menu.style.left = Math.max(12, left) + "px";
  document.getElementById("copyLinkBtn").onclick = async () => {
    try { await navigator.clipboard.writeText(url); showToast("Link copied to clipboard."); }
    catch { prompt("Copy this link:", url); }
    menu.hidden = true;
  };
}
document.addEventListener("click", (e) => {
  const menu = document.getElementById("shareMenu");
  if (!menu.hidden && !menu.contains(e.target)) menu.hidden = true;
});

/* ---------------- forms ---------------- */
document.querySelectorAll(".file-pick input").forEach((inp) => {
  inp.addEventListener("change", () => {
    const label = inp.nextElementSibling;
    label.textContent = inp.files.length ? inp.files[0].name : label.dataset.default;
    inp.parentElement.classList.toggle("chosen", !!inp.files.length);
  });
});
function resetFilePicks(form) {
  form.querySelectorAll(".file-pick").forEach((fp) => {
    fp.classList.remove("chosen");
    const span = fp.querySelector("span"); span.textContent = span.dataset.default;
  });
}
async function withBusy(form, label, fn) {
  const btn = form.querySelector("button[type=submit], button:not([type])");
  const original = btn.textContent;
  btn.disabled = true; btn.textContent = label;
  try { await fn(); } finally { btn.disabled = false; btn.textContent = original; }
}

// live hint under the price field
function updatePriceHint() {
  const p = Number(document.getElementById("ePrice").value || 0);
  const c = Number(document.getElementById("eCapacity").value || 0);
  const h = document.getElementById("priceHint");
  if (!p) { h.textContent = "Leave price at 0 for a free event (one-tap RSVP). 0 seats = no limit."; h.classList.remove("warn"); return; }
  if (p < 100) { h.textContent = "Paid tickets start at ₦100."; h.classList.add("warn"); return; }
  h.classList.remove("warn");
  h.textContent = `Ticketed: students pay ${fmtNaira(p)} by card, transfer or USSD and get a QR ticket.` + (c ? ` Max revenue ${fmtNaira(p * c)}.` : "");
}
["ePrice", "eCapacity"].forEach((id) => document.getElementById(id).addEventListener("input", updatePriceHint));

// default the date picker to today, and block past dates
(() => {
  const d = document.getElementById("eDate");
  const today = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  d.min = today;
})();

document.getElementById("eventForm").addEventListener("submit", (e) => {
  e.preventDefault();
  withBusy(e.target, "Publishing...", async () => {
    const date = document.getElementById("eDate").value;
    const time = document.getElementById("eTime").value;
    const d = await postJSON("/api/events", {
      title: document.getElementById("eTitle").value,
      starts_at: time ? `${date}T${time}` : date,
      location: document.getElementById("eLocation").value,
      category: document.getElementById("eCategory").value,
      description: document.getElementById("eDesc").value,
      price: document.getElementById("ePrice").value || 0,
      capacity: document.getElementById("eCapacity").value || 0,
    });
    if (!d.ok) { showToast(d.error); return; }
    const cover = document.getElementById("eCover").files[0];
    if (cover) {
      const u = await uploadFile(`/api/events/${d.id}/cover`, "cover", cover);
      if (!u.ok) showToast("Event published, but cover failed: " + u.error); else toastXP(d.message, d.xp);
    } else toastXP(d.message, d.xp);
    e.target.reset(); document.getElementById("eTime").value = "10:00"; updatePriceHint(); resetFilePicks(e.target); loadAll();
  });
});
document.getElementById("groupForm").addEventListener("submit", (e) => {
  e.preventDefault();
  withBusy(e.target, "Creating...", async () => {
    const d = await postJSON("/api/groups", {
      subject: document.getElementById("gSubject").value,
      category: document.getElementById("gCategory").value,
      description: document.getElementById("gDesc").value,
    });
    toastXP(d.message || d.error, d.xp);
    if (d.ok) { e.target.reset(); loadAll(); }
  });
});
document.getElementById("noteForm").addEventListener("submit", (e) => {
  e.preventDefault();
  withBusy(e.target, "Publishing...", async () => {
    const d = await postJSON("/api/notes", {
      title: document.getElementById("nTitle").value,
      subject: document.getElementById("nSubject").value,
      category: document.getElementById("nCategory").value,
      content: document.getElementById("nContent").value,
    });
    if (!d.ok) { showToast(d.error); return; }
    const file = document.getElementById("nFile").files[0];
    if (file) {
      const u = await uploadFile(`/api/notes/${d.id}/attachment`, "file", file);
      if (!u.ok) showToast("Note published, but file failed: " + u.error); else toastXP("Note published with attachment.", (d.xp || 0) + (u.xp || 0));
    } else toastXP(d.message, d.xp);
    e.target.reset(); resetFilePicks(e.target); loadAll();
  });
});

/* ---------------- tabs, search, filter ---------------- */
document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((button) => {
      const active = button === tab;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    });
    const name = tab.dataset.tab;
    ["events", "groups", "notes", "saved"].forEach((n) => {
      document.getElementById(n + "Feed").style.display = n === name ? "flex" : "none";
    });
    if (name === "saved") loadSaved();
  });
});
let searchTimer;
document.getElementById("searchInput").addEventListener("input", () => {
  clearTimeout(searchTimer); searchTimer = setTimeout(loadAll, 350);
});
document.getElementById("categoryFilter").addEventListener("change", loadAll);
loadAll();
