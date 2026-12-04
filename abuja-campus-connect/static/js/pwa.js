/* Abuja Campus Connect — installable app (PWA) helpers
   - registers the service worker
   - shows "Install app" buttons ([data-install]) when the browser allows installing
   - iOS Safari has no install prompt, so we show a short "Share → Add to Home Screen" hint
   - updates the unread count on the installed app's icon (Badging API) */
(function () {
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => { /* e.g. inside a sandboxed preview */ });
    });
  }

  const standalone = window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
  const isIOS = /iphone|ipad|ipod/i.test(navigator.userAgent) && !window.MSStream;
  let deferred = null;

  function buttons() { return document.querySelectorAll("[data-install]"); }
  function show(on) { buttons().forEach((b) => { b.hidden = !on; }); }

  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    deferred = e;
    if (!standalone) show(true);
  });
  window.addEventListener("appinstalled", () => {
    deferred = null; show(false);
    if (typeof showToast === "function") showToast("Abuja Campus Connect is installed. Find it on your home screen.");
  });

  document.addEventListener("DOMContentLoaded", () => {
    if (standalone) { show(false); document.documentElement.classList.add("is-standalone"); return; }
    if (isIOS) show(true);
    buttons().forEach((b) => b.addEventListener("click", async () => {
      if (deferred) {
        deferred.prompt();
        const choice = await deferred.userChoice;
        deferred = null;
        if (choice.outcome === "accepted") show(false);
      } else if (isIOS) {
        alert("To install on iPhone: tap the Share button, then “Add to Home Screen”.");
      }
    }));
  });

  /* Unread badge on the app icon (Chrome/Edge desktop + Android, Safari 17+) */
  window.setAppBadgeCount = function (n) {
    try {
      if (!("setAppBadge" in navigator)) return;
      if (n > 0) navigator.setAppBadge(n); else navigator.clearAppBadge();
    } catch (e) { /* unsupported */ }
  };
})();
