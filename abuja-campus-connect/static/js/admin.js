/* Abuja Campus Connect — Admin dashboard
   Overview (KPIs + SVG charts) · Reports queue · Users (ban / roles) · Content moderation · Audit log */
const $ = (id) => document.getElementById(id);
const TYPE_LABEL = { event: "Event", group: "Study group", note: "Note", internship: "Internship", comment: "Comment" };
let reportStatus = "open";

async function api(url, opts = {}) {
  if (opts.json) { opts.headers = { "Content-Type": "application/json" }; opts.body = JSON.stringify(opts.json); delete opts.json; }
  const r = await fetch(url, opts);
  return r.json();
}
function fmtDate(iso) { return iso ? new Date(iso).toLocaleDateString("en-NG", { day: "numeric", month: "short", year: "numeric" }) : ""; }

/* ---------- Tabs ---------- */
document.querySelectorAll("#adminTabs .tab").forEach((b) => b.addEventListener("click", () => openTab(b.dataset.tab)));
function openTab(tab) {
  document.querySelectorAll("#adminTabs .tab").forEach((button) => {
    const active = button.dataset.tab === tab;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });
  ["overview", "reports", "users", "content", "traffic", "log"].forEach((t) => { $("tab-" + t).hidden = t !== tab; });
  history.replaceState(null, "", "/admin?tab=" + tab);
  ({ overview: loadOverview, reports: loadReports, users: loadUsers, content: loadContent, traffic: loadTraffic, log: loadLog })[tab]();
}

/* ---------- Overview ---------- */
const KPI_DEFS = [
  ["users", "Students", "new_users_7d", (v) => `+${v} this week`],
  ["posts", "Posts", "comments", (v) => `${v} comment${v === 1 ? "" : "s"}`],
  ["open_internships", "Open internships", "applications", (v) => `${v} application${v === 1 ? "" : "s"}`],
  ["open_reports", "Open reports", "banned", (v) => `${v} suspended`],
  ["messages", "Messages sent", null, null],
  ["ai_questions", "AI questions", null, null],
  ["xp_awarded", "XP awarded", null, null],
  ["revenue_naira", "Ticket revenue", "tickets_sold", (v) => `${v} ticket${v === 1 ? "" : "s"} sold`],
];

function lineChart(activity, signups) {
  const W = 1000, H = 260, P = 30;
  const max = Math.max(4, ...activity.map((d) => d.count), ...signups.map((d) => d.count));
  const x = (i) => P + (i * (W - P * 2)) / (activity.length - 1);
  const y = (v) => H - P - (v / max) * (H - P * 2);
  const path = (arr) => arr.map((d, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(d.count).toFixed(1)}`).join(" ");
  const area = path(activity) + ` L${x(activity.length - 1)},${H - P} L${x(0)},${H - P} Z`;
  const grid = [0, 0.5, 1].map((f) => { const v = Math.round(max * f); return `<line x1="${P}" x2="${W - P}" y1="${y(v)}" y2="${y(v)}" class="grid"/><text x="${P - 6}" y="${y(v) + 4}" class="axis" text-anchor="end">${v}</text>`; }).join("");
  const labels = activity.map((d, i) => (i % 3 === 0 || i === activity.length - 1)
    ? `<text x="${x(i)}" y="${H - 6}" class="axis" text-anchor="middle">${new Date(d.date).toLocaleDateString("en-NG", { day: "numeric", month: "short" })}</text>` : "").join("");
  const dots = activity.map((d, i) => `<circle cx="${x(i)}" cy="${y(d.count)}" r="3.5" class="dot-a"><title>${d.date}: ${d.count} actions</title></circle>`).join("");
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Activity chart">
    <defs><linearGradient id="ga" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#10b981" stop-opacity=".28"/><stop offset="1" stop-color="#10b981" stop-opacity="0"/></linearGradient></defs>
    ${grid}<path d="${area}" fill="url(#ga)"/><path d="${path(activity)}" class="line-a"/><path d="${path(signups)}" class="line-s"/>${dots}${labels}</svg>`;
}
function hbars(rows) {
  const max = Math.max(1, ...rows.map((r) => r.count));
  return rows.length ? rows.map((r) => `
    <div class="hbar"><div class="hbar-top"><span>${esc(r.label)}</span><strong>${r.count}</strong></div>
    <div class="cup-bar"><span style="width:${Math.max(2, (r.count / max) * 100)}%"></span></div></div>`).join("") : `<p class="muted">No data yet.</p>`;
}

async function loadOverview() {
  const d = await api("/api/admin/overview");
  const k = d.kpis;
  $("reportCount").textContent = k.open_reports || "";
  $("kpis").innerHTML = KPI_DEFS.map(([key, label, subKey, fmt]) => `
    <div class="kpi ${key === "open_reports" && k[key] ? "alert" : ""}">
      <span>${label}</span><strong>${key === "revenue_naira" ? "₦" : ""}${Number(k[key] || 0).toLocaleString()}</strong>
      ${subKey ? `<small>${fmt(k[subKey])}</small>` : ""}
    </div>`).join("");
  $("activityChart").innerHTML = lineChart(d.activity, d.signups);
  $("mixChart").innerHTML = hbars(d.content_mix);
  $("uniChart").innerHTML = hbars(d.by_university);
  $("pipeChart").innerHTML = d.pipeline.map((p) => `<div class="stage-${p.label.toLowerCase()}"><strong>${p.count}</strong><span>${p.label}</span></div>`).join("");
  $("topList").innerHTML = d.top_contributors.length ? d.top_contributors.map((u) => `
    <li><span class="lb-rank">${u.rank}</span>
      <a class="lb-av sm" href="/profile/${u.id}">${avatarHTML(u.avatar, u.name)}</a>
      <span class="lb-who"><a href="/profile/${u.id}">${esc(u.name)}</a><small>${esc(u.university)} · Lv ${u.level.level} ${esc(u.level.name)}</small></span>
      <strong>${u.xp} XP</strong></li>`).join("") : `<li class="muted">No contributors yet.</li>`;
}

/* ---------- Traffic (Phase 4) ---------- */
function barChart(series) {
  const W = 1000, H = 260, P = 34, n = series.length;
  const max = Math.max(4, ...series.map((d) => d.views));
  const slot = (W - P * 2) / n, bw = Math.min(26, slot * 0.36);
  const y = (v) => H - P - (v / max) * (H - P * 2);
  const grid = [0, 0.5, 1].map((f) => { const v = Math.round(max * f); return `<line x1="${P}" x2="${W - P}" y1="${y(v)}" y2="${y(v)}" class="grid"/><text x="${P - 6}" y="${y(v) + 4}" class="axis" text-anchor="end">${v}</text>`; }).join("");
  const bars = series.map((d, i) => {
    const cx = P + slot * i + slot / 2;
    const day = new Date(d.date).toLocaleDateString("en-NG", { day: "numeric", month: "short" });
    return `<g><title>${day}: ${d.views} views · ${d.visitors} visitors</title>
      <rect x="${cx - bw - 1}" y="${y(d.views)}" width="${bw}" height="${H - P - y(d.views)}" rx="4" class="bar-v"/>
      <rect x="${cx + 1}" y="${y(d.visitors)}" width="${bw}" height="${H - P - y(d.visitors)}" rx="4" class="bar-u"/>
      ${i % 2 === 0 || i === n - 1 ? `<text x="${cx}" y="${H - 8}" class="axis" text-anchor="middle">${day}</text>` : ""}</g>`;
  }).join("");
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Page views per day">${grid}${bars}</svg>`;
}
function topRows(rows) {
  const max = Math.max(1, ...rows.map((r) => r.count));
  return rows.length ? rows.map((r) => `<div class="traffic-row"><i style="width:${(r.count / max) * 100}%"></i><span>${esc(r.label)}</span><strong>${r.count}</strong></div>`).join("")
    : `<p class="muted">No visits recorded yet.</p>`;
}
async function loadTraffic() {
  const d = await api("/api/admin/traffic");
  const t = d.totals;
  $("trafficKpis").innerHTML = [
    ["Views today", t.views_today], ["Views · 7 days", t.views_7d], ["Visitors · 7 days", t.visitors_7d], ["All-time views", t.all_time],
  ].map(([l, v]) => `<div class="kpi"><span>${l}</span><strong>${Number(v || 0).toLocaleString()}</strong></div>`).join("");
  $("trafficChart").innerHTML = barChart(d.series);
  $("topPages").innerHTML = topRows(d.pages);
  $("topRefs").innerHTML = topRows(d.referrers);
  $("deviceChart").innerHTML = hbars(d.devices);
}

/* ---------- Reports ---------- */
document.querySelectorAll("#reportTabs .tab").forEach((b) => b.addEventListener("click", () => {
  document.querySelectorAll("#reportTabs .tab").forEach((x) => x.classList.toggle("active", x === b));
  reportStatus = b.dataset.status; loadReports();
}));
async function loadReports() {
  const d = await api("/api/admin/reports?status=" + reportStatus);
  const list = d.reports || [];
  if (reportStatus === "open") $("reportCount").textContent = list.length || "";
  $("reportList").innerHTML = list.length ? list.map((r) => `
    <article class="item report-item">
      <div class="report-top">
        <span class="tag">${esc(TYPE_LABEL[r.item_type] || r.item_type)}</span>
        <span class="reason-pill">${esc(r.reason)}</span>
        <span class="muted small-t">${timeAgo(r.created_at)}</span>
      </div>
      <h4>${r.exists ? esc(r.title) : `<span class="muted">[deleted] ${esc(r.title || "")}</span>`}</h4>
      <p class="muted small-t">Reported by <a href="/profile/${r.reporter_id}">${esc(r.reporter)}</a>${r.author ? ` · posted by <a href="/profile/${r.author_id}">${esc(r.author)}</a>` : ""}</p>
      ${r.details ? `<p class="report-details">“${esc(r.details)}”</p>` : ""}
      ${reportStatus === "open" ? `<div class="item-foot"><span class="author">Report #${r.id}</span><span class="row-actions">
        <button class="btn btn-secondary btn-sm" type="button" data-rep="${r.id}" data-act="dismiss">Dismiss</button>
        ${r.exists ? `<button class="del-btn" type="button" data-rep="${r.id}" data-act="remove">Remove post</button>` : ""}
      </span></div>` : ""}
    </article>`).join("")
    : `<div class="empty"><strong>${reportStatus === "open" ? "Inbox zero 🎉" : "Nothing here"}</strong><p>${reportStatus === "open" ? "No open reports. The community is behaving." : "No reports with this status."}</p></div>`;
  document.querySelectorAll("[data-rep]").forEach((b) => b.addEventListener("click", async () => {
    if (b.dataset.act === "remove" && !confirm("Remove this post? The author will be notified.")) return;
    const res = await api(`/api/admin/reports/${b.dataset.rep}`, { method: "POST", json: { action: b.dataset.act } });
    showToast(res.message || res.error); loadReports();
  }));
}

/* ---------- Users ---------- */
let userT;
$("userSearch").addEventListener("input", () => { clearTimeout(userT); userT = setTimeout(loadUsers, 250); });
async function loadUsers() {
  const d = await api("/api/admin/users?q=" + encodeURIComponent($("userSearch").value.trim()));
  const users = d.users || [];
  $("userTable").innerHTML = `<thead><tr><th>Student</th><th>University</th><th>Level</th><th>Posts</th><th>Reports</th><th>Joined</th><th></th></tr></thead>
    <tbody>${users.map((u) => `
      <tr class="${u.is_banned ? "banned" : ""}">
        <td><div class="cell-user"><a class="avatar-sm" href="/profile/${u.id}">${avatarHTML(u.avatar, u.name)}</a>
          <span><a href="/profile/${u.id}"><strong>${esc(u.name)}</strong></a>
          ${u.role === "admin" ? `<span class="role-pill">Admin</span>` : ""}${u.is_banned ? `<span class="role-pill ban">Suspended</span>` : ""}
          <small>${esc(u.email)}</small></span></div></td>
        <td>${esc(u.university)}</td>
        <td>Lv ${u.level.level} · ${u.xp} XP</td>
        <td>${u.posts}</td>
        <td>${u.reports ? `<span class="reason-pill">${u.reports}</span>` : "0"}</td>
        <td>${fmtDate(u.created_at)}</td>
        <td class="cell-actions">${u.id === ME_ID ? `<span class="muted small-t">You</span>` : `
          <button class="link-btn ${u.is_banned ? "" : "danger"}" type="button" data-user="${u.id}" data-act="${u.is_banned ? "unban" : "ban"}">${u.is_banned ? "Restore" : "Suspend"}</button>
          <button class="link-btn" type="button" data-user="${u.id}" data-act="${u.role === "admin" ? "remove_admin" : "make_admin"}">${u.role === "admin" ? "Remove admin" : "Make admin"}</button>`}
        </td>
      </tr>`).join("") || `<tr><td colspan="7" class="muted">No users found.</td></tr>`}</tbody>`;
  document.querySelectorAll("[data-user]").forEach((b) => b.addEventListener("click", async () => {
    const act = b.dataset.act;
    const msg = { ban: "Suspend this account? They will be signed out and can't sign in.", make_admin: "Give this user full admin access?", remove_admin: "Remove admin access?" }[act];
    if (msg && !confirm(msg)) return;
    const res = await api(`/api/admin/users/${b.dataset.user}`, { method: "POST", json: { action: act } });
    showToast(res.message || res.error); loadUsers();
  }));
}

/* ---------- Content ---------- */
let contentT;
$("contentSearch").addEventListener("input", () => { clearTimeout(contentT); contentT = setTimeout(loadContent, 250); });
$("contentType").addEventListener("change", loadContent);
async function loadContent() {
  const p = new URLSearchParams({ q: $("contentSearch").value.trim() });
  if ($("contentType").value) p.set("type", $("contentType").value);
  const d = await api("/api/admin/content?" + p);
  const items = d.items || [];
  $("contentTable").innerHTML = `<thead><tr><th>Type</th><th>Title</th><th>Author</th><th>Reports</th><th>Created</th><th></th></tr></thead>
    <tbody>${items.map((i) => `
      <tr>
        <td><span class="tag tag-sm">${esc(TYPE_LABEL[i.t] || i.t)}</span></td>
        <td class="cell-title"><a href="${esc(i.link || "#")}" target="_blank" rel="noopener">${esc(i.title)}</a>${i.featured ? ` <span class="feat-pill">Featured</span>` : ""}</td>
        <td><a href="/profile/${i.author_id}">${esc(i.author)}</a></td>
        <td>${i.reports ? `<span class="reason-pill">${i.reports}</span>` : "0"}</td>
        <td>${fmtDate(i.created_at)}</td>
        <td class="cell-actions">
          ${i.t === "internship" ? `<button class="link-btn" type="button" data-feature="${i.id}">${i.featured ? "Unfeature" : "Feature"}</button>` : ""}
          <button class="link-btn danger" type="button" data-del-type="${i.t}" data-del-id="${i.id}">Remove</button>
        </td>
      </tr>`).join("") || `<tr><td colspan="6" class="muted">No content found.</td></tr>`}</tbody>`;
  document.querySelectorAll("[data-feature]").forEach((b) => b.addEventListener("click", async () => {
    const res = await api(`/api/admin/internships/${b.dataset.feature}/feature`, { method: "POST" });
    showToast(res.message || res.error); loadContent();
  }));
  document.querySelectorAll("[data-del-type]").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm("Remove this content? The author will be notified and any XP from it is revoked.")) return;
    const res = await api(`/api/admin/content/${b.dataset.delType}/${b.dataset.delId}`, { method: "DELETE" });
    showToast(res.message || res.error); loadContent();
  }));
}

/* ---------- Log ---------- */
async function loadLog() {
  const d = await api("/api/admin/log");
  const log = d.log || [];
  $("logList").innerHTML = log.length ? log.map((l) => `
    <li><span class="audit-dot"></span><div><strong>${esc(l.action)}</strong> · ${esc(l.target)}
      <small>by ${esc(l.admin)} · ${timeAgo(l.created_at)}</small></div></li>`).join("")
    : `<li class="muted">No admin actions yet.</li>`;
}

$("refreshAll").addEventListener("click", () => openTab(document.querySelector("#adminTabs .tab.active").dataset.tab));
const startTab = new URLSearchParams(location.search).get("tab");
openTab(["overview", "reports", "users", "content", "traffic", "log"].includes(startTab) ? startTab : "overview");
if (startTab !== "overview" && startTab) api("/api/admin/overview").then((d) => { $("reportCount").textContent = d.kpis.open_reports || ""; });
