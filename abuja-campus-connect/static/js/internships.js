/* Abuja Campus Connect — Internship Board
   Browse (list + detail with skill match) · Apply (cover note, CV) · My applications tracker
   · Posted by me (applicant pipeline with stage changes) */

const $ = (id) => document.getElementById(id);
const STAGES = ["Applied", "Reviewing", "Interview", "Offer", "Rejected"];
const MODE_ICON = { "On-site": "📍", Hybrid: "🔀", Remote: "🌐" };
let jobs = [];
let selectedId = null;
let applyingId = null;

function stageClass(s) { return "stage-" + String(s || "").toLowerCase(); }
function deadlineText(j) {
  if (j.days_left == null) return "";
  if (j.days_left < 0) return "Closed";
  if (j.days_left === 0) return "Closes today";
  if (j.days_left === 1) return "1 day left";
  return `${j.days_left} days left`;
}
function matchRing(m, size = "") {
  if (!m) return "";
  const p = m.percent || 0;
  const tone = p >= 70 ? "high" : p >= 40 ? "mid" : "low";
  return `<span class="match-ring ${tone} ${size}" style="--p:${p}"><span>${p}%</span></span>`;
}
function companyMark(name) {
  const initials = String(name || "?").split(/\s+/).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
  return `<span class="co-mark">${esc(initials)}</span>`;
}

/* ---------- Tabs ---------- */
function switchTab(tab) {
  document.querySelectorAll("#jobTabs .tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  ["browse", "applications", "posted"].forEach((t) => { $("tab-" + t).hidden = t !== tab; });
  const url = new URL(location.href);
  url.searchParams.set("tab", tab);
  if (tab !== "browse") url.searchParams.delete("id");
  history.replaceState(null, "", url);
  if (tab === "applications") loadApplications();
  if (tab === "posted") loadPostings();
}
document.querySelectorAll("#jobTabs .tab").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.tab)));

/* ---------- Browse ---------- */
async function loadJobs() {
  const p = new URLSearchParams({
    q: $("jobSearch").value.trim(), mode: $("jobMode").value, type: $("jobType").value, sort: $("jobSort").value,
  });
  const r = await fetch("/api/internships?" + p);
  const d = await r.json();
  jobs = d.internships || [];
  renderList();
  if (selectedId && jobs.some((j) => j.id === selectedId)) renderDetail(jobs.find((j) => j.id === selectedId));
  else if (window.innerWidth > 1000 && jobs.length) selectJob(jobs[0].id, false);
  else if (!jobs.length) $("jobDetail").innerHTML = `<div class="chat-empty"><strong>No roles found</strong><p>Try a different search or clear the filters.</p></div>`;
}

function renderList() {
  const list = $("jobList");
  if (!jobs.length) {
    list.innerHTML = `<div class="empty"><strong>No matching roles</strong><p>Clear filters, or be the first to post a role from your company or department.</p></div>`;
    return;
  }
  list.innerHTML = jobs.map((j) => `
    <button type="button" class="job-card ${j.id === selectedId ? "active" : ""} ${j.featured ? "featured" : ""}" data-id="${j.id}">
      ${companyMark(j.company)}
      <span class="job-card-body">
        <span class="job-card-top">
          <strong>${esc(j.title)}</strong>
          ${j.featured ? `<span class="feat-pill">Featured</span>` : ""}
        </span>
        <span class="job-co">${esc(j.company)} · ${esc(j.location)}</span>
        <span class="job-chips">
          <span class="chip">${MODE_ICON[j.mode] || ""} ${esc(j.mode)}</span>
          <span class="chip">${esc(j.type)}</span>
          ${j.stipend ? `<span class="chip money">${esc(j.stipend)}</span>` : ""}
        </span>
        <span class="job-foot">
          <span class="${j.days_left != null && j.days_left <= 7 ? "urgent" : ""}">${deadlineText(j)}</span>
          ${j.my_status ? `<span class="stage ${stageClass(j.my_status)}">${esc(j.my_status)}</span>` : ""}
          ${j.is_mine ? `<span class="stage stage-mine">Your posting</span>` : ""}
        </span>
      </span>
      ${matchRing(j.match, "sm")}
    </button>`).join("");
  list.querySelectorAll(".job-card").forEach((c) => c.addEventListener("click", () => selectJob(Number(c.dataset.id), true)));
}

function selectJob(id, scroll) {
  selectedId = id;
  const j = jobs.find((x) => x.id === id);
  if (!j) return;
  document.querySelectorAll(".job-card").forEach((c) => c.classList.toggle("active", Number(c.dataset.id) === id));
  const url = new URL(location.href); url.searchParams.set("id", id); history.replaceState(null, "", url);
  renderDetail(j);
  if (scroll && window.innerWidth <= 1000) $("jobDetail").scrollIntoView({ behavior: "smooth", block: "start" });
}

function renderDetail(j) {
  const m = j.match;
  let action;
  if (j.is_mine) action = `<button class="btn btn-secondary" type="button" data-goto-posted>Manage applicants (${j.applicant_count})</button>`;
  else if (j.my_status) action = `<div class="applied-box"><span class="stage ${stageClass(j.my_status)}">${esc(j.my_status)}</span> You applied for this role. Track it in <a href="#" data-goto-apps>My applications</a>.</div>`;
  else if (!j.is_open) action = `<button class="btn btn-secondary" type="button" disabled>Applications closed</button>`;
  else action = `<button class="btn btn-primary" type="button" data-apply="${j.id}">Apply now</button>`;

  const skills = j.skills_list.map((s) => {
    const has = m && m.matched.some((x) => x.toLowerCase() === s.toLowerCase());
    return `<span class="skill ${m ? (has ? "have" : "need") : ""}">${has ? "✓ " : ""}${esc(s)}</span>`;
  }).join("");

  $("jobDetail").innerHTML = `
    <div class="jd-head">
      ${companyMark(j.company)}
      <div class="jd-title">
        <h2>${esc(j.title)}</h2>
        <p>${esc(j.company)} · ${esc(j.location)}</p>
      </div>
    </div>
    <div class="jd-facts">
      <div><span>Work mode</span><strong>${MODE_ICON[j.mode] || ""} ${esc(j.mode)}</strong></div>
      <div><span>Type</span><strong>${esc(j.type)}</strong></div>
      <div><span>Stipend</span><strong>${esc(j.stipend || "Not stated")}</strong></div>
      <div><span>Deadline</span><strong class="${j.days_left != null && j.days_left <= 7 ? "urgent" : ""}">${deadlineText(j) || esc(j.deadline)}</strong></div>
    </div>
    ${m ? `
    <div class="match-box">
      ${matchRing(m)}
      <div>
        <strong>${m.percent >= 70 ? "Strong match" : m.percent >= 40 ? "Partial match" : m.total ? "Stretch role" : "Open to all skills"}</strong>
        <p>${m.total ? `You have ${m.matched.length} of ${m.total} listed skills.` : "No specific skills listed."}
        ${m.missing.length ? ` To grow: <em>${m.missing.map(esc).join(", ")}</em>.` : ""}
        ${!HAS_SKILLS ? ` <a href="/settings">Add your skills</a> to get a real match score.` : ""}</p>
      </div>
    </div>` : ""}
    <div class="jd-action">${action}</div>
    <h4>About the role</h4>
    <p class="jd-text">${esc(j.description)}</p>
    ${j.requirements_list.length ? `<h4>Requirements</h4><ul class="jd-list">${j.requirements_list.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>` : ""}
    ${skills ? `<h4>Skills</h4><div class="skill-row">${skills}</div>` : ""}
    <div class="jd-foot">
      <span>Posted by <a href="/profile/${j.user_id}">${esc(j.poster_name)}</a> · ${j.applicant_count} applicant${j.applicant_count === 1 ? "" : "s"}</span>
      <span class="jd-foot-actions">
        <button type="button" class="link-btn" data-copy>Copy link</button>
        ${!j.is_mine ? `<button type="button" class="link-btn danger" data-report>Report</button>` : ""}
      </span>
    </div>`;

  const det = $("jobDetail");
  det.querySelector("[data-apply]")?.addEventListener("click", () => openApply(j));
  det.querySelector("[data-goto-apps]")?.addEventListener("click", (e) => { e.preventDefault(); switchTab("applications"); });
  det.querySelector("[data-goto-posted]")?.addEventListener("click", () => switchTab("posted"));
  det.querySelector("[data-copy]")?.addEventListener("click", async () => {
    const link = `${location.origin}/internships?id=${j.id}`;
    try { await navigator.clipboard.writeText(link); showToast("Link copied."); } catch { prompt("Copy this link:", link); }
  });
  det.querySelector("[data-report]")?.addEventListener("click", () => openReport("internship", j.id));
}

let searchT;
$("jobSearch").addEventListener("input", () => { clearTimeout(searchT); searchT = setTimeout(loadJobs, 250); });
["jobMode", "jobType", "jobSort"].forEach((id) => $(id).addEventListener("change", loadJobs));

/* ---------- Modals ---------- */
document.querySelectorAll("dialog [data-close]").forEach((b) => b.addEventListener("click", () => b.closest("dialog").close()));
document.querySelectorAll("dialog").forEach((dlg) => dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); }));

function openApply(j) {
  applyingId = j.id;
  $("applyTitle").textContent = `Apply: ${j.title}`;
  $("applySub").textContent = `${j.company} · ${j.location} · ${j.type}`;
  $("applyNote").textContent = ""; $("applyNote").className = "auth-note";
  $("applyModal").showModal();
  $("aCover").focus();
}
$("aCover").addEventListener("input", () => { $("aCount").textContent = $("aCover").value.length; });
$("aCv").addEventListener("change", (e) => {
  const lbl = e.target.parentElement, span = lbl.querySelector("span"), f = e.target.files[0];
  span.textContent = f ? f.name : span.dataset.default;
  lbl.classList.toggle("chosen", !!f);
});
$("applyForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const note = $("applyNote");
  const cover = $("aCover").value.trim();
  if (cover.length < 40) { note.textContent = "Your cover note needs at least 40 characters."; note.className = "auth-note err"; return; }
  const fd = new FormData();
  fd.append("cover_letter", cover);
  fd.append("portfolio", $("aPortfolio").value.trim());
  if ($("aCv").files[0]) fd.append("cv", $("aCv").files[0]);
  $("applySubmit").disabled = true;
  const r = await fetch(`/api/internships/${applyingId}/apply`, { method: "POST", body: fd });
  const d = await r.json();
  $("applySubmit").disabled = false;
  if (!d.ok) { note.textContent = d.error; note.className = "auth-note err"; return; }
  $("applyModal").close();
  $("applyForm").reset(); $("aCount").textContent = "0";
  const lbl = $("aCv").parentElement; lbl.classList.remove("chosen"); lbl.querySelector("span").textContent = "Attach your CV";
  toastXP(d.message, d.xp);
  loadJobs(); refreshAppCount();
});

$("openPost").addEventListener("click", () => {
  $("postNote").textContent = ""; $("postNote").className = "auth-note";
  $("postModal").showModal();
});
$("postForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const body = {
    company: $("pCompany").value, title: $("pTitle").value, location: $("pLocation").value,
    stipend: $("pStipend").value, mode: $("pMode").value, type: $("pType").value,
    deadline: $("pDeadline").value, skills: $("pSkills").value,
    description: $("pDesc").value, requirements: $("pReqs").value,
  };
  const r = await fetch("/api/internships", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const d = await r.json();
  if (!d.ok) { $("postNote").textContent = d.error; $("postNote").className = "auth-note err"; return; }
  $("postModal").close(); $("postForm").reset();
  toastXP(d.message, d.xp);
  selectedId = d.id;
  switchTab("browse"); loadJobs();
});

/* ---------- My applications ---------- */
function stageTrack(status) {
  const flow = ["Applied", "Reviewing", "Interview", "Offer"];
  const rejected = status === "Rejected";
  const idx = flow.indexOf(status);
  return `<div class="stage-track ${rejected ? "rejected" : ""}">${flow.map((s, i) => `
    <span class="st-step ${!rejected && i <= idx ? "done" : ""} ${s === status ? "current" : ""}"><i></i>${s}</span>`).join("")}
    ${rejected ? `<span class="st-step current rej"><i></i>Not selected</span>` : ""}</div>`;
}

async function refreshAppCount() {
  const d = await (await fetch("/api/applications/mine")).json();
  const n = (d.applications || []).length;
  $("appCount").textContent = n ? n : "";
  return d;
}

async function loadApplications() {
  const d = await refreshAppCount();
  const apps = d.applications || [];
  $("appList").innerHTML = apps.length ? apps.map((a) => `
    <article class="item app-item">
      <div class="app-head">
        ${companyMark(a.company)}
        <div class="app-title">
          <h4><a href="/internships?id=${a.internship_id}">${esc(a.title)}</a></h4>
          <p class="muted">${esc(a.company)} · ${esc(a.location)} · ${esc(a.type)}</p>
        </div>
        <span class="stage ${stageClass(a.status)}">${esc(a.status)}</span>
      </div>
      ${stageTrack(a.status)}
      <div class="item-foot">
        <span class="author">Applied ${timeAgo(a.created_at)}${a.updated_at && a.updated_at !== a.created_at ? ` · updated ${timeAgo(a.updated_at)}` : ""}${a.cv_name ? ` · CV: ${esc(a.cv_name)}` : ""}</span>
        ${["Applied", "Reviewing"].includes(a.status) ? `<button class="del-btn" type="button" data-withdraw="${a.internship_id}">Withdraw</button>` : ""}
      </div>
    </article>`).join("")
    : `<div class="empty"><strong>No applications yet</strong><p>Browse roles and apply. Your progress from Applied to Offer shows up here.</p></div>`;
  document.querySelectorAll("[data-withdraw]").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm("Withdraw this application?")) return;
    const r = await fetch(`/api/internships/${b.dataset.withdraw}/apply`, { method: "DELETE" });
    const dd = await r.json();
    showToast(dd.message || dd.error);
    loadApplications(); loadJobs();
  }));
}

/* ---------- Posted by me ---------- */
async function loadPostings() {
  const d = await (await fetch("/api/internships/mine")).json();
  const posts = d.postings || [];
  $("postedList").innerHTML = posts.length ? posts.map((p) => `
    <article class="item posting" data-id="${p.id}">
      <div class="app-head">
        ${companyMark(p.company)}
        <div class="app-title">
          <h4>${esc(p.title)}</h4>
          <p class="muted">${esc(p.company)} · ${esc(p.location)} · ${deadlineText(p) || esc(p.deadline)}</p>
        </div>
        <span class="stage ${p.is_open ? "stage-offer" : "stage-rejected"}">${p.is_open ? "Open" : "Closed"}</span>
      </div>
      <div class="pipeline-mini">${STAGES.map((s) => `<div class="${stageClass(s)}"><strong>${p.stage_counts[s] || 0}</strong><span>${s}</span></div>`).join("")}</div>
      <div class="item-foot">
        <span class="author">${p.applicant_count} applicant${p.applicant_count === 1 ? "" : "s"}</span>
        <span class="row-actions">
          <button class="btn btn-secondary btn-sm" type="button" data-applicants="${p.id}">View applicants</button>
          <button class="btn btn-secondary btn-sm" type="button" data-toggle="${p.id}" data-status="${p.status === "open" ? "closed" : "open"}">${p.status === "open" ? "Close applications" : "Reopen"}</button>
          <button class="del-btn" type="button" data-del="${p.id}">Delete</button>
        </span>
      </div>
      <div class="applicants" id="applicants-${p.id}" hidden></div>
    </article>`).join("")
    : `<div class="empty"><strong>You haven't posted a role</strong><p>Running a startup, lab or student project in Abuja? Post an internship and review applicants here.</p></div>`;

  document.querySelectorAll("[data-applicants]").forEach((b) => b.addEventListener("click", () => toggleApplicants(Number(b.dataset.applicants))));
  document.querySelectorAll("[data-toggle]").forEach((b) => b.addEventListener("click", async () => {
    const r = await fetch(`/api/internships/${b.dataset.toggle}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: b.dataset.status }) });
    const dd = await r.json(); showToast(dd.message || dd.error); loadPostings(); loadJobs();
  }));
  document.querySelectorAll("[data-del]").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm("Delete this posting and all its applications?")) return;
    const r = await fetch(`/api/internships/${b.dataset.del}`, { method: "DELETE" });
    const dd = await r.json(); showToast(dd.message || dd.error); loadPostings(); loadJobs();
  }));
}

async function toggleApplicants(iid, forceOpen) {
  const box = $("applicants-" + iid);
  if (!box) return;
  if (!box.hidden && !forceOpen) { box.hidden = true; return; }
  box.hidden = false;
  box.innerHTML = `<p class="muted">Loading applicants...</p>`;
  const d = await (await fetch(`/api/internships/${iid}/applicants`)).json();
  const list = d.applicants || [];
  box.innerHTML = list.length ? list.map((a) => `
    <div class="applicant">
      <div class="applicant-head">
        <a class="avatar-sm" href="/profile/${a.user_id}">${avatarHTML(a.avatar, a.name)}</a>
        <div class="applicant-who">
          <strong><a href="/profile/${a.user_id}">${esc(a.name)}</a> <span class="lvl-chip">Lv ${a.level.level}</span></strong>
          <span>${esc(a.university)}${a.course ? " · " + esc(a.course) : ""}${a.year ? " · " + esc(a.year) : ""}</span>
        </div>
        ${matchRing(a.match, "sm")}
      </div>
      <p class="applicant-cover">${esc(a.cover_letter)}</p>
      <div class="applicant-foot">
        <span class="applicant-links">
          ${a.portfolio ? `<a href="${esc(a.portfolio)}" target="_blank" rel="noopener">Portfolio ↗</a>` : ""}
          ${a.has_cv ? `<a href="/api/applications/${a.id}/cv">Download CV</a>` : ""}
          <a href="/messages?to=${a.user_id}">Message</a>
        </span>
        <select class="filter-select stage-select" data-app="${a.id}" data-iid="${iid}" aria-label="Application stage">
          ${STAGES.map((s) => `<option ${s === a.status ? "selected" : ""}>${s}</option>`).join("")}
        </select>
      </div>
    </div>`).join("")
    : `<p class="muted applicants-empty">No applicants yet. Share the link to the role on your class WhatsApp groups.</p>`;
  box.querySelectorAll(".stage-select").forEach((s) => s.addEventListener("change", async () => {
    const r = await fetch(`/api/applications/${s.dataset.app}/status`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: s.value }) });
    const dd = await r.json();
    showToast(dd.message || dd.error);
    await loadPostings();
    toggleApplicants(Number(s.dataset.iid), true);
  }));
}

/* ---------- Init ---------- */
(function init() {
  const params = new URLSearchParams(location.search);
  if (params.get("id")) selectedId = Number(params.get("id"));
  if (!HAS_SKILLS) $("jobSort").value = "newest";
  loadJobs().then(() => {
    // Deep link to a closed or filtered-out role: fetch it directly
    if (selectedId && !jobs.some((j) => j.id === selectedId)) {
      fetch(`/api/internships/${selectedId}`).then((r) => r.json()).then((d) => {
        if (d.ok) { jobs.unshift(d.internship); renderList(); renderDetail(d.internship); }
      });
    }
  });
  refreshAppCount();
  const tab = params.get("tab");
  if (tab && ["applications", "posted"].includes(tab)) switchTab(tab);
})();
