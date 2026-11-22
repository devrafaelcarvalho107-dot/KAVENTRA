/* Service worker do KAVENTRA: rede primeiro, cache como reserva. A API nunca é guardada em cache. */
const CACHE = "kaventra-v5-0";
const ESSENCIAIS = [
  "/", "/index.html", "/app.js", "/manifest.json", "/icons/icon-192.png", "/icons/icon-512.png",
  // Bibliotecas locais: a PWA arranca 100 % offline, sem CDNs
  "/static/vendor/tailwindcss.js", "/static/vendor/alpine.min.js", "/static/vendor/chart.umd.min.js", "/static/vendor/jsQR.js",
];

self.addEventListener("install", (ev) => {
  ev.waitUntil(caches.open(CACHE).then((c) => c.addAll(ESSENCIAIS)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (ev) => {
  ev.waitUntil(
    caches.keys()
      .then((chaves) => Promise.all(chaves.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (ev) => {
  const pedido = ev.request;
  if (pedido.method !== "GET") return;
  const url = new URL(pedido.url);
  if (url.origin === self.location.origin && url.pathname.startsWith("/api/")) return; // dados sempre do servidor

  ev.respondWith(
    fetch(pedido)
      .then((resp) => {
        if (resp && (resp.ok || resp.type === "opaque")) {
          const copia = resp.clone();
          caches.open(CACHE).then((c) => c.put(pedido, copia));
        }
        return resp;
      })
      .catch(() => caches.match(pedido).then((r) => r || caches.match("/index.html")))
  );
});
