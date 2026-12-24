// The browser-only site, kept for use without a network. scripts/build-browser.mjs
// writes VERSION and FILES above this: every build's sw.js differs, and each
// version holds one complete copy of the site.
const PREFIX = "chordc-site-"; // the origin's caches may be shared with other sites
const CACHE = PREFIX + VERSION;
const URLS = new Set(FILES.map((file) => new URL(file, self.location.href).href));

self.addEventListener("install", (event) => {
  // "no-cache": ask the server, so that no file is left over from an older build.
  const requests = [...URLS].map((url) => new Request(url, { cache: "no-cache" }));
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(requests)));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      for (const name of await caches.keys()) {
        if (name.startsWith(PREFIX) && name !== CACHE) await caches.delete(name);
      }
      await self.clients.claim();
    })(),
  );
});

// Sent by the page once the user has agreed to reload.
self.addEventListener("message", (event) => {
  if (event.data === "skipWaiting") self.skipWaiting();
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  url.search = url.hash = "";
  // Only the site's own files; Google and everything else is left alone.
  if (event.request.method !== "GET" || !URLS.has(url.href)) return;
  event.respondWith(
    (async () => {
      const cache = await caches.open(CACHE);
      const hit = await cache.match(url.href, { ignoreVary: true });
      if (!hit) return fetch(event.request);
      // A host may have redirected (privacy.html to /privacy); a page must not get that flag.
      return hit.redirected ? new Response(hit.body, hit) : hit;
    })(),
  );
});
