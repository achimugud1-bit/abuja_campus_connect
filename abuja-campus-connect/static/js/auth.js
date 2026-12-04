/* Abuja Campus Connect — authentication */
function showToast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg; t.classList.add("show");
  setTimeout(() => t.classList.remove("show"), 3200);
}
function setNote(ok, msg) {
  const n = document.getElementById("note");
  n.className = "auth-note " + (ok ? "ok" : "err");
  n.textContent = msg;
}

/* Password visibility toggle (modern UX) */
document.querySelectorAll(".toggle-pw").forEach((btn) => {
  btn.addEventListener("click", () => {
    const input = document.getElementById(btn.dataset.target);
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    btn.textContent = show ? "Hide" : "Show";
    input.focus();
  });
});

/* After a successful sign-in, make sure the browser actually kept the session cookie before redirecting.
   Some browsers block cookies when the site is embedded in another page (e.g. a preview panel). */
/* ?next=/tickets/abc → return there after sign-in. Same-site paths only (blocks open redirects like //evil.com). */
function nextPath() {
  const n = new URLSearchParams(location.search).get("next") || "";
  return /^\/(?!\/)[\w\-\/.?=&%#]*$/.test(n) && !n.startsWith("/\\") ? n : "/dashboard";
}
async function goToDashboard() {
  try {
    const me = await fetch("/api/me", { cache: "no-store" });
    if (me.ok) { const to = nextPath(); setTimeout(() => (location.href = to), 500); return; }
  } catch (e) { /* fall through */ }
  const n = document.getElementById("note");
  n.className = "auth-note err";
  n.innerHTML = 'Signed in, but your browser blocked the login cookie in this embedded view. '
    + '<a href="' + location.origin + '/login" target="_blank" rel="noopener" style="color:var(--primary);font-weight:700;text-decoration:underline">Open the site in a new tab</a> and sign in there.';
}

const loginForm = document.getElementById("loginForm");
if (loginForm) {
  loginForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = loginForm.querySelector("button[type=submit]");
    btn.disabled = true; btn.textContent = "Signing in...";
    try {
      const res = await fetch("/api/login", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: document.getElementById("email").value, password: document.getElementById("password").value }),
      });
      const d = await res.json();
      if (d.ok) { setNote(true, d.message); showToast(d.message); await goToDashboard(); }
      else setNote(false, d.error);
    } catch { setNote(false, "Unable to connect. Please check your connection and try again."); }
    btn.disabled = false; btn.textContent = "Sign in";
  });
}

const regForm = document.getElementById("registerForm");
if (regForm) {
  regForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = regForm.querySelector("button[type=submit]");
    btn.disabled = true; btn.textContent = "Creating account...";
    try {
      const res = await fetch("/api/register", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: document.getElementById("name").value,
          email: document.getElementById("email").value,
          university: document.getElementById("university").value,
          password: document.getElementById("password").value,
        }),
      });
      const d = await res.json();
      if (d.ok) { setNote(true, d.message); showToast(d.message); await goToDashboard(); }
      else setNote(false, d.error);
    } catch { setNote(false, "Unable to connect. Please check your connection and try again."); }
    btn.disabled = false; btn.textContent = "Create account";
  });
}
