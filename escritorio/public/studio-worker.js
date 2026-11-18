// El caché solo contiene la página pública para cuando el servidor no responde.
const fallbackCache = "morgenstern-offline-v1";
const offlinePage = new URL("./offline.html", self.registration.scope).href;
self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(fallbackCache).then((cache) => cache.add(offlinePage)));
});
self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(
    keys.filter((key) => key.startsWith("morgenstern-offline-") && key !== fallbackCache)
        .map((key) => caches.delete(key))
  )));
});
self.addEventListener("fetch", (event) => {
  if (event.request.mode !== "navigate" || event.request.method !== "GET") return;
  const target = new URL(event.request.url);
  if (target.origin !== self.location.origin || target.pathname.startsWith("/api/")) return;
  event.respondWith(fetch(event.request).catch(async () =>
    (await caches.match(offlinePage)) || Response.error()
  ));
});
