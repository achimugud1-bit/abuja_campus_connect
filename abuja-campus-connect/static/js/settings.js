/* Abuja Campus Connect — settings (profile, avatar, password) */
function showToast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg; t.classList.add("show");
  setTimeout(() => t.classList.remove("show"), 3200);
}
function setNote(id, ok, msg) {
  const n = document.getElementById(id);
  n.className = "auth-note " + (ok ? "ok" : "err");
  n.textContent = msg;
}

document.getElementById("profileForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const r = await fetch("/api/profile", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      name: document.getElementById("sName").value,
      bio: document.getElementById("sBio").value,
      course: document.getElementById("sCourse").value,
      year: document.getElementById("sYear").value,
      skills: document.getElementById("sSkills").value,
      github: document.getElementById("sGithub").value,
      linkedin: document.getElementById("sLinkedin").value,
    }),
  });
  const d = await r.json();
  setNote("profileNote", d.ok, d.message || d.error);
  if (d.ok) showToast(d.message);
});

document.getElementById("avatarForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fileInput = document.getElementById("avatarInput");
  if (!fileInput.files.length) { setNote("avatarNote", false, "Please choose an image first."); return; }
  const fd = new FormData();
  fd.append("avatar", fileInput.files[0]);
  const r = await fetch("/api/avatar", { method: "POST", body: fd });
  const d = await r.json();
  setNote("avatarNote", d.ok, d.message || d.error);
  if (d.ok) { showToast(d.message); setTimeout(() => location.reload(), 800); }
});

document.getElementById("passwordForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const r = await fetch("/api/password/change", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      current: document.getElementById("pwCurrent").value,
      new: document.getElementById("pwNew").value,
    }),
  });
  const d = await r.json();
  setNote("pwNote", d.ok, d.message || d.error);
  if (d.ok) { e.target.reset(); showToast(d.message); }
});
