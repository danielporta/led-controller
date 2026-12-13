// Minimal service worker: cache the UI for offline use, never cache the API.
const CACHE = "led-v12";
const ASSETS = [
  "./", "index.html", "style.css", "app.js", "manifest.webmanifest",
  "icon.svg", "favicon-32.png", "apple-touch-icon.png",
  "icon-192.png", "icon-512.png", "icon-maskable-192.png", "icon-maskable-512.png",
];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(ASSETS)));
  self.skipWaiting();
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) =>
    Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))));
  self.clients.claim();
});

// Network first, cache only as a fallback, so updates arrive immediately.
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.pathname.includes("/api/")) return;
  e.respondWith(
    fetch(e.request)
      .then((res) => {
        const copy = res.clone();
        caches.open(CACHE).then((c) => c.put(e.request, copy));
        return res;
      })
      .catch(() => caches.match(e.request)),
  );
});
