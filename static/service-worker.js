const CACHE_VERSION = "investors-moguls-v7";
const STATIC_CACHE = `${CACHE_VERSION}-static`;
const OFFLINE_URL = "/static/offline.html";
const STATIC_URLS = [
  "/style.css?v=3",
  "/script.js?v=3",
  "/chatbot.js?v=3",
  "/service-worker.js",
  "/static/manifest.webmanifest",
  "/static/icons/icon-192.png",
  "/static/icons/icon-512.png",
  "/static/icons/icon-maskable-512.png",
  "/static/icons/logo.svg",
  OFFLINE_URL,
];
const STATIC_PATHS = new Set(
  STATIC_URLS.map((assetUrl) => new URL(assetUrl, self.location.origin).pathname),
);

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(STATIC_CACHE)
      .then((cache) => cache.addAll(STATIC_URLS))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter(
              (key) =>
                key.startsWith("investors-moguls-") && key !== STATIC_CACHE,
            )
            .map((key) => caches.delete(key)),
        ),
      )
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return;

  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request, { cache: "no-store" }).catch(async () => {
        const cache = await caches.open(STATIC_CACHE);
        const offline = await cache.match(OFFLINE_URL);
        return (
          offline ||
          new Response("You are offline. Reconnect to see latest balances.", {
            headers: { "Content-Type": "text/plain; charset=utf-8" },
            status: 503,
          })
        );
      }),
    );
    return;
  }

  if (
    url.pathname.startsWith("/admin") ||
    url.pathname === "/login" ||
    url.pathname.startsWith("/login/") ||
    url.pathname === "/api" ||
    url.pathname.startsWith("/api/") ||
    url.pathname.startsWith("/members")
  ) {
    return;
  }

  if (!STATIC_PATHS.has(url.pathname)) return;
  event.respondWith(
    caches.open(STATIC_CACHE).then((cache) =>
      cache.match(request).then(
        (cached) =>
          cached ||
          fetch(request).then(async (response) => {
            if (response.ok) {
              await cache.put(request, response.clone());
            }
            return response;
          }),
      ),
    ),
  );
});
