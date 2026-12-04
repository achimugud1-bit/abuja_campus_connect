/* Abuja Campus Connect — shared helpers for signed-in pages
   (toast, escaping, avatars, time-ago, notification bell, unread badges) */

function showToast(msg) {
  const t = document.getElementById("toast");
  if (!t) return;
  t.textContent = msg; t.classList.add("show");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => t.classList.remove("show"), 3200);
}
async function logout() {
  try {
    const response = await fetch("/api/logout", { method: "POST" });
    if (!response.ok) throw new Error("Sign out failed");
  } catch { showToast("Could not sign out. Check your connection and try again."); return; }
  /* Shared devices: wipe cached private pages (tickets, dashboard) from the offline cache */
  try { if (window.caches) { const keys = await caches.keys(); await Promise.all(keys.filter((k) => k.includes("-pages")).map((k) => caches.delete(k))); } } catch (e) {}
  if (window.setAppBadgeCount) window.setAppBadgeCount(0);
  location.href = "/";
}
function esc(s) { const d = document.createElement("div"); d.textContent = s == null ? "" : String(s); return d.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;'); }
function avatarHTML(avatar, name) {
  if (avatar) return `<img src="/static/uploads/${esc(avatar)}" alt="" />`;
  return esc((name || "S").trim().charAt(0).toUpperCase());
}
function timeAgo(iso) {
  if (!iso) return "";
  const secs = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (secs < 60) return "just now";
  const mins = Math.floor(secs / 60); if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60); if (hrs < 24) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24); if (days < 7) return `${days}d ago`;
  return new Date(iso).toLocaleDateString("en-NG", { day: "numeric", month: "short" });
}

/* ---------- Unread badges (polling) ---------- */
function setBadge(el, n) {
  if (!el) return;
  el.textContent = n > 99 ? "99+" : n;
  el.hidden = !n;
}
async function refreshBadges() {
  try {
    const r = await fetch("/api/badges");
    if (!r.ok) return;
    const d = await r.json();
    setBadge(document.getElementById("bellBadge"), d.notifications);
    setBadge(document.getElementById("navMsgBadge"), d.messages);
    document.title = document.title.replace(/^\(\d+\+?\)\s*/, "");
    const total = d.notifications + d.messages;
    if (total) document.title = `(${total > 99 ? "99+" : total}) ${document.title}`;
    if (window.setAppBadgeCount) window.setAppBadgeCount(total);
  } catch { /* offline — try again next tick */ }
}

/* ---------- Notification panel ---------- */
const NOTIF_ICONS = { like: "♥", comment: "💬", rsvp: "✓", join: "+", application: "💼", moderation: "⚑", ticket: "🎟" };

async function loadNotifications() {
  const list = document.getElementById("notifList");
  if (!list) return;
  const r = await fetch("/api/notifications");
  const d = await r.json();
  const items = d.notifications || [];
  list.innerHTML = items.length ? items.map((n) => `
    <a class="notif-item ${n.is_read ? "" : "unread"}" href="${esc(n.link || "#")}" data-id="${n.id}">
      <span class="notif-icon kind-${esc(n.kind)}">${NOTIF_ICONS[n.kind] || "•"}</span>
      <span class="notif-body"><span class="notif-msg">${esc(n.message)}</span><span class="notif-time">${timeAgo(n.created_at)}</span></span>
    </a>`).join("") : `<p class="notif-empty">You're all caught up. Likes, comments, RSVPs, ticket sales, new members and internship updates show up here.</p>`;
  list.querySelectorAll(".notif-item").forEach((a) => {
    a.addEventListener("click", () => {
      navigator.sendBeacon && navigator.sendBeacon("/api/notifications/read",
        new Blob([JSON.stringify({ id: Number(a.dataset.id) })], { type: "application/json" }));
    });
  });
}

(function initBell() {
  const btn = document.getElementById("bellBtn");
  const panel = document.getElementById("notifPanel");
  if (!btn || !panel) return;
  btn.addEventListener("click", (e) => {
    e.stopPropagation();
    const open = panel.hidden;
    panel.hidden = !open;
    btn.setAttribute("aria-expanded", String(open));
    if (open) loadNotifications();
  });
  document.addEventListener("click", (e) => {
    if (!panel.hidden && !panel.contains(e.target)) { panel.hidden = true; btn.setAttribute("aria-expanded", "false"); }
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") panel.hidden = true; });
  document.getElementById("markAllRead").addEventListener("click", async () => {
    await fetch("/api/notifications/read", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    loadNotifications(); refreshBadges();
  });
})();

refreshBadges();
setInterval(refreshBadges, 15000);

/* ---------- Phase 3: XP toasts + shared Report dialog ---------- */
function toastXP(msg, xp) {
  showToast(xp ? `${msg}  ·  +${xp} XP` : msg);
  refreshLevel();
}
/* Keep the sidebar XP bar live after any action (XP can go up or down) */
async function refreshLevel() {
  const box = document.querySelector(".side-xp");
  if (!box) return;
  try {
    const d = await (await fetch("/api/me")).json();
    const L = d.level; if (!L) return;
    box.querySelector(".side-xp-top span").textContent = `Lv ${L.level} · ${L.name}`;
    box.querySelector(".side-xp-top strong").textContent = `${L.xp} XP`;
    box.querySelector(".xp-bar span").style.width = L.progress + "%";
    box.querySelector("small").textContent = L.next_name ? `${L.to_next} XP to ${L.next_name}` : "Max level reached 🏆";
    const dl = document.getElementById("dashLevel");
    if (dl) { dl.querySelector("[data-l=name]").textContent = `Level ${L.level} · ${L.name}`; dl.querySelector("[data-l=xp]").textContent = L.xp; dl.querySelector(".xp-bar span").style.width = L.progress + "%"; dl.querySelector("[data-l=next]").textContent = L.next_name ? `${L.to_next} XP to ${L.next_name}` : "Max level 🏆"; }
  } catch (e) { /* offline: ignore */ }
}

const REPORT_REASONS = [
  ["Spam", "Spam or advertising"], ["Misleading", "Misleading, fake or a scam"],
  ["Inappropriate", "Inappropriate or offensive"], ["Harassment", "Harassment or bullying"], ["Other", "Something else"],
];
function openReport(itemType, itemId) {
  let dlg = document.getElementById("reportModal");
  if (!dlg) {
    dlg = document.createElement("dialog");
    dlg.className = "modal"; dlg.id = "reportModal";
    dlg.innerHTML = `
      <form method="dialog" class="modal-card" id="reportForm">
        <div class="modal-head"><div><h3>Report this post</h3><p class="form-sub">Moderators review every report. The author won't see who reported it.</p></div>
          <button type="button" class="modal-x" data-close aria-label="Close">×</button></div>
        <div class="reason-list">${REPORT_REASONS.map(([v, l], i) => `
          <label class="reason"><input type="radio" name="reason" value="${v}" ${i === 0 ? "checked" : ""} /><span>${l}</span></label>`).join("")}</div>
        <div class="field"><label for="reportDetails">Details <span class="opt">optional</span></label>
          <textarea id="reportDetails" rows="3" maxlength="500" placeholder="Anything that helps the moderators"></textarea></div>
        <p class="auth-note" id="reportNote"></p>
        <div class="modal-actions"><button type="button" class="btn btn-secondary" data-close>Cancel</button>
          <button type="submit" class="btn btn-primary">Send report</button></div>
      </form>`;
    document.body.appendChild(dlg);
    dlg.querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", () => dlg.close()));
    dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });
    dlg.querySelector("form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const reason = dlg.querySelector("input[name=reason]:checked").value;
      const r = await fetch("/api/reports", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ item_type: dlg.dataset.type, item_id: Number(dlg.dataset.id), reason, details: document.getElementById("reportDetails").value }),
      });
      const d = await r.json();
      if (!d.ok) { const n = document.getElementById("reportNote"); n.textContent = d.error; n.className = "auth-note err"; return; }
      dlg.close(); showToast(d.message);
    });
  }
  dlg.dataset.type = itemType; dlg.dataset.id = itemId;
  dlg.querySelector("form").reset();
  document.getElementById("reportNote").textContent = "";
  dlg.showModal();
}
