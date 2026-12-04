// Static assets cached; private pages and tickets network-only.
const VERSION = "acc-v4.1.0";
const STATIC_CACHE = `${VERSION}-static`;
const PRECACHE = [
  "/offline",
  "/static/css/style.css",
  "/static/js/common.js",
  "/static/js/pwa.js",
  "/static/icons/icon-192.png",
  "/static/icons/icon-512.png",
  "/manifest.webmanifest",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(STATIC_CACHE).then((c) => c.addAll(PRECACHE)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith("acc-") && !k.startsWith(VERSION)).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

const NEVER_CACHE = ["/api/", "/pay/", "/payments/", "/static/uploads/", "/sw.js"];

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (NEVER_CACHE.some((p) => url.pathname.startsWith(p))) return;

  // Personalized HTML and ticket QR codes must not survive a session in Cache Storage.
  if (req.mode === "navigate" || (req.headers.get("accept") || "").includes("text/html")) {
    event.respondWith(fetch(req).catch(() => caches.match("/offline").then(hit => hit || Response.error())));
    return;
  }
  if (/^\/tickets\/[^/]+\/qr\.svg$/.test(url.pathname)) return;

  // Static assets: stale-while-revalidate
  if (url.pathname.startsWith("/static/") || url.pathname === "/manifest.webmanifest") {
    event.respondWith(
      caches.open(STATIC_CACHE).then((cache) =>
        cache.match(req).then((hit) => {
          const network = fetch(req).then((res) => { if (res.ok) cache.put(req, res.clone()); return res; }).catch(() => hit);
          return hit || network.then(response => response || Response.error());
        })
      )
    );
  }
});

/* Clicking a notification (if the page shows one) focuses or opens the app */
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = (event.notification.data && event.notification.data.url) || "/dashboard";
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((wins) => {
      for (const w of wins) { if ("focus" in w) { w.navigate(target); return w.focus(); } }
      return self.clients.openWindow(target);
    })
  );
});
