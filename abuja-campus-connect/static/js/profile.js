function safeWebLink(value) { try { return ["https:", "http:"].includes(new URL(value).protocol); } catch { return false; } }
/* Abuja Campus Connect — public profile page */
function esc(s) { const d = document.createElement("div"); d.textContent = s || ""; return d.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;'); }

async function loadProfile() {
  const box = document.getElementById("profileContent");
  const r = await fetch("/api/users/" + PROFILE_ID);
  const d = await r.json();
  if (!d.ok) { box.innerHTML = `<div class="empty"><strong>Profile not found</strong><p>${esc(d.error || "This user does not exist.")}</p></div>`; return; }
  const p = d.profile;
  const initials = esc((p.name || "S").charAt(0).toUpperCase());
  const avatar = p.avatar
    ? `<img src="/static/uploads/${esc(p.avatar)}" alt="Profile photo" />`
    : initials;
  const links = [];
  if (safeWebLink(p.github)) links.push(`<a href="${esc(p.github)}" target="_blank" rel="noopener">GitHub</a>`);
  if (safeWebLink(p.linkedin)) links.push(`<a href="${esc(p.linkedin)}" target="_blank" rel="noopener">LinkedIn</a>`);
  if (p.is_self) links.push(`<a href="/settings">Edit profile</a>`);
  if (!p.is_self && LOGGED_IN) links.unshift(`<a class="msg-link" href="/messages?to=${p.id}">Send message</a>`);
  if (!p.is_self && !LOGGED_IN) links.unshift(`<a class="msg-link" href="/login">Sign in to message</a>`);

  box.innerHTML = `
  <div class="profile-card">
    <div class="profile-head">
      <div class="profile-avatar">${avatar}</div>
      <div>
        <h1>${esc(p.name)}</h1>
        <p class="uni">${esc(p.university)}${p.course ? " · " + esc(p.course) : ""}${p.year ? " · " + esc(p.year) : ""}</p>
      </div>
    </div>
    ${p.bio ? `<p class="profile-bio">${esc(p.bio)}</p>` : `<p class="profile-bio muted">This student has not added a bio yet.</p>`}
    <div class="profile-meta">
      ${p.skills ? `<div class="pm"><span>Skills</span><strong>${esc(p.skills)}</strong></div>` : ""}
      <div class="pm"><span>University</span><strong>${esc(p.university)}</strong></div>
      ${p.course ? `<div class="pm"><span>Course</span><strong>${esc(p.course)}</strong></div>` : ""}
      ${p.year ? `<div class="pm"><span>Year</span><strong>${esc(p.year)}</strong></div>` : ""}
    </div>
    ${links.length ? `<div class="profile-links">${links.join("")}</div>` : ""}
    <div class="profile-stats">
      <div class="dstat"><strong>${p.events_count}</strong><span>Events</span></div>
      <div class="dstat"><strong>${p.groups_count}</strong><span>Groups created</span></div>
      <div class="dstat"><strong>${p.notes_count}</strong><span>Notes shared</span></div>
      <div class="dstat"><strong>${p.joined_groups}</strong><span>Groups joined</span></div>
      <div class="dstat"><strong>${p.rsvp_events}</strong><span>Events attending</span></div>
    </div>
  </div>`;
}
loadProfile();
