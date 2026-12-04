/* Abuja Campus Connect — Leaderboard, Campus Cup, badges and XP rules */
const $ = (id) => document.getElementById(id);
let period = "week";
const PERIOD_LABEL = { week: "This week", month: "Last 30 days", all: "All time" };
const UNI_SHORT = {
  "University of Abuja": "UniAbuja", "Baze University": "Baze", "Nile University of Nigeria": "Nile",
  "Veritas University": "Veritas", "FCT College of Education": "FCT CoE", "Al-Hikmah University": "Al-Hikmah",
};

async function loadMe() {
  const d = await (await fetch("/api/gamification/me")).json();
  const L = d.level;
  $("lvlBadge").textContent = L.level;
  $("lvlName").textContent = `Level ${L.level} · ${L.name}`;
  $("xpTotal").textContent = `${L.xp.toLocaleString()} XP`;
  requestAnimationFrame(() => { $("xpBar").style.width = L.progress + "%"; });
  $("xpNext").textContent = L.next_name ? `${L.to_next} XP to reach ${L.next_name}` : "You've reached the top level. Legend status! 🏆";
  $("rankAll").textContent = "#" + d.rank.rank;
  $("rankWeek").textContent = d.rank_week.xp ? "#" + d.rank_week.rank : "–";
  const earned = d.badges.filter((b) => b.earned).length;
  $("badgeCount").textContent = `${earned}/${d.badges.length}`;

  $("badgeGrid").innerHTML = d.badges.map((b) => `
    <div class="badge-tile ${b.earned ? "earned" : ""}" title="${esc(b.description)}">
      <span class="badge-icon">${b.icon}</span>
      <strong>${esc(b.name)}</strong>
      <span>${esc(b.description)}</span>
      ${b.earned ? `<em class="badge-done">Earned</em>` : `<div class="mini-bar"><span style="width:${Math.round((b.current / b.target) * 100)}%"></span></div><em>${b.current} / ${b.target}</em>`}
    </div>`).join("");

  $("xpHistory").innerHTML = d.history.length ? d.history.map((h) => `
    <li><span>${esc(h.label)}<small>${timeAgo(h.created_at)}</small></span><strong>+${h.points}</strong></li>`).join("")
    : `<li class="muted">No XP yet. Post, comment or RSVP to start earning.</li>`;

  $("rulesGrid").innerHTML = d.rules.map((r) => `
    <div class="rule"><strong>+${r.points}</strong><span>${esc(r.label)}${r.daily_cap ? `<small>max ${r.daily_cap}/day</small>` : ""}</span></div>`).join("");
  $("levelsRow").innerHTML = d.levels.map(([at, name], i) => `
    <div class="lvl-step ${L.level > i ? "reached" : ""}"><span>${i + 1}</span><strong>${esc(name)}</strong><small>${at} XP</small></div>`).join("");
}

function initials(name) { return esc((name || "S").trim().charAt(0).toUpperCase()); }
function av(u, cls = "") {
  return `<a class="lb-av ${cls}" href="/profile/${u.id}">${u.avatar ? `<img src="/static/uploads/${esc(u.avatar)}" alt="" />` : initials(u.name)}</a>`;
}

async function loadBoard() {
  const p = new URLSearchParams({ period, university: $("uniFilter").value });
  const d = await (await fetch("/api/leaderboard?" + p)).json();
  const leaders = d.leaders.filter((l) => l.xp > 0);
  const top = leaders.slice(0, 3);
  const order = [1, 0, 2]; // 2nd, 1st, 3rd on the podium
  $("podium").innerHTML = top.length ? order.filter((i) => top[i]).map((i) => {
    const u = top[i];
    return `<div class="pod pod-${i + 1} ${u.id === ME_ID ? "me" : ""}">
      ${av(u)}
      <strong>${esc(u.name.split(" ")[0])}</strong>
      <span>${esc(UNI_SHORT[u.university] || u.university)}</span>
      <div class="pod-block"><b>${i + 1}</b><em>${u.xp} XP</em></div>
    </div>`;
  }).join("") : `<div class="empty" style="width:100%"><strong>No XP earned ${period === "all" ? "yet" : PERIOD_LABEL[period].toLowerCase()}</strong><p>Be the first: share a note or host an event.</p></div>`;

  const rest = leaders.slice(3);
  const meIn = leaders.some((l) => l.id === ME_ID);
  $("lbList").innerHTML = rest.map((u) => `
    <li class="${u.id === ME_ID ? "me" : ""}">
      <span class="lb-rank">${u.rank}</span>${av(u, "sm")}
      <span class="lb-who"><a href="/profile/${u.id}">${esc(u.name)}</a><small>${esc(u.university)} · Lv ${u.level.level} ${esc(u.level.name)}</small></span>
      <strong>${u.xp} XP</strong>
    </li>`).join("") + (!meIn && d.me ? `<li class="me sep"><span class="lb-rank">${d.me.xp ? d.me.rank : "–"}</span><span class="lb-who"><a href="/profile/${ME_ID}">You</a><small>${d.me.xp ? "Keep going to break into the top 20" : "Earn XP to join the board"}</small></span><strong>${d.me.xp} XP</strong></li>` : "");

  const cup = d.campus_cup;
  const max = Math.max(1, ...cup.map((c) => c.xp));
  $("cupPeriod").textContent = PERIOD_LABEL[period];
  $("cupList").innerHTML = cup.length ? cup.map((c, i) => `
    <div class="cup-row ${i === 0 && c.xp ? "leader" : ""}">
      <div class="cup-top"><span><b>${i + 1}</b> ${esc(UNI_SHORT[c.university] || c.university)}</span><strong>${c.xp} XP</strong></div>
      <div class="cup-bar"><span style="width:${Math.max(2, Math.round((c.xp / max) * 100))}%"></span></div>
      <small>${c.members} member${c.members === 1 ? "" : "s"} · ${esc(c.university)}</small>
    </div>`).join("") : `<p class="muted">No campuses yet.</p>`;
}

document.querySelectorAll("#periodTabs .tab").forEach((b) => b.addEventListener("click", () => {
  document.querySelectorAll("#periodTabs .tab").forEach((x) => x.classList.toggle("active", x === b));
  period = b.dataset.period;
  loadBoard();
}));
$("uniFilter").addEventListener("change", loadBoard);

loadMe();
loadBoard();
