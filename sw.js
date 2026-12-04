// Minimal service worker: makes the page installable. It caches NOTHING, so no case data
// or document text is ever stored by the browser cache.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));
self.addEventListener("fetch", () => {});
