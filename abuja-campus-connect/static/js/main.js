/* Abuja Campus Connect — landing page */
function showToast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg; t.classList.add("show");
  setTimeout(() => t.classList.remove("show"), 3200);
}
async function logout() {
  try {
    const response = await fetch("/api/logout", { method: "POST" });
    if (!response.ok) throw new Error("Sign out failed");
  } catch { showToast("Could not sign out. Check your connection and try again."); return; }
  try { if (window.caches) await Promise.all((await caches.keys()).filter(k => k.startsWith("acc-") && k.endsWith("-pages")).map(k => caches.delete(k))); } catch {}
  location.href = "/";
}
async function loadStats() {
  try {
    const r = await fetch("/api/stats"); if (!r.ok) throw new Error("Stats unavailable"); const d = await r.json();
    document.getElementById("stStudents").textContent = d.students;
    document.getElementById("stEvents").textContent = d.events;
    document.getElementById("stGroups").textContent = d.groups;
    document.getElementById("stNotes").textContent = d.notes;
  } catch (e) { for (const id of ["stStudents", "stEvents", "stGroups", "stNotes"]) { const el = document.getElementById(id); if (el) el.textContent = "—"; } }
}
if (document.getElementById("stStudents")) loadStats();
