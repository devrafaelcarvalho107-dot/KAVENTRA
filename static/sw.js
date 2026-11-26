/* Service worker do KAVENTRA: rede primeiro, cache como reserva. A API nunca é guardada em cache. */
const CACHE = "kaventra-v6-17";
const ESSENCIAIS = [
  "/", "/index.html", "/app.js", "/manifest.json", "/icons/icon-192.png", "/icons/icon-512.png",
  // v6.15: CSS pré-compilado (sem Tailwind em tempo de execução) e módulos da aplicação
  "/static/styles.css", "/static/js/api.js", "/static/js/registos.js", "/static/js/frota.js",
  "/static/js/fiscal.js", "/static/js/importacao.js",
  // Bibliotecas locais: a PWA arranca 100 % offline, sem CDNs
  "/static/vendor/alpine.min.js", "/static/vendor/chart.umd.min.js", "/static/vendor/jsQR.js",
];
// Ficheiros da própria aplicação: vão sempre à rede (sem passar pela cache HTTP do browser) e só
// recorrem à cache do service worker se estiver offline. Assim uma versão nova chega logo ao telemóvel.
const REDE_PRIMEIRO = new Set(["/", "/index.html", "/app.js", "/static/styles.css",
  "/static/js/api.js", "/static/js/registos.js", "/static/js/frota.js", "/static/js/fiscal.js",
  "/static/js/importacao.js"]);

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
  const mesmaOrigem = url.origin === self.location.origin;
  if (mesmaOrigem && url.pathname.startsWith("/api/")) return; // dados sempre do servidor

  // index.html e app.js: rede primeiro, ignorando a cache HTTP; offline usa a cópia guardada
  const aoPedir = mesmaOrigem && (REDE_PRIMEIRO.has(url.pathname) || pedido.mode === "navigate")
    ? new Request(pedido, { cache: "no-store" })
    : pedido;

  ev.respondWith(
    fetch(aoPedir)
      .then((resp) => {
        if (resp && (resp.ok || resp.type === "opaque")) {
          const copia = resp.clone();
          caches.open(CACHE).then((c) => c.put(pedido, copia));
        }
        return resp;
      })
      .catch(() => caches.match(pedido, { ignoreSearch: true }).then((r) => r || caches.match("/index.html")))
  );
});
