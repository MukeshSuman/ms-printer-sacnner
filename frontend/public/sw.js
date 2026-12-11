// App shell only. API calls, uploads and scans are NEVER cached.
const CACHE = "printhub-shell-v1";
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));
// A file shared from another app (Android share sheet). It is parked here and the app uploads it
// with its normal login, so the server needs no unauthenticated upload route. Nothing is printed.
async function receiveShare(request) {
  const file = (await request.formData()).get("file");
  if (file && file.size) {
    const cache = await caches.open("printhub-share");
    await cache.put("/__shared", new Response(file, { headers: { "Content-Type": file.type, "X-Name": encodeURIComponent(file.name || "shared") } }));
  }
  return Response.redirect("/?shared=1#print", 303);
}
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method === "POST" && url.origin === location.origin && url.pathname === "/share-target") {
    e.respondWith(receiveShare(e.request));
    return;
  }
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  if (!(url.pathname === "/" || url.pathname.startsWith("/assets/") || url.pathname.startsWith("/icon-"))) return;
  e.respondWith(
    fetch(e.request).then((r) => { if (r.ok) { const copy = r.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); } return r; })
      .catch(() => caches.match(e.request)),
  );
});
