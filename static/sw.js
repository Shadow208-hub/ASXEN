// Service worker : l'application (HTML/CSS/JS/polices) reste utilisable hors ligne ; l'API n'est jamais mise en cache.
const VERSION = "iapme-v4-2026-11-23";
const COQUE = ["/", "/static/css/app.css", "/static/js/main.js", "/static/js/core.js", "/static/js/i18n.js", "/static/js/i18n/fr.js", "/static/js/offline.js", "/static/js/mdp.js", "/static/js/telephone.js", "/static/js/native.js", "/static/js/verrou.js", "/static/js/mdp_ui.js",
  "/static/js/views/auth.js", "/static/js/views/accueil.js", "/static/js/views/caisse.js", "/static/js/views/ventes.js", "/static/js/views/stock.js", "/static/js/views/clients.js",
  "/static/js/views/depenses.js", "/static/js/views/reglages.js", "/static/js/views/importer.js", "/static/js/views/commandes.js", "/static/js/views/sites.js", "/static/js/views/agriculture.js", "/static/js/views/palette.js", "/static/js/views/assistant.js", "/static/js/views/securite.js", "/static/js/views/paiement.js", "/static/js/vendor/qrcode.mjs",
  "/static/fonts/bricolage.woff2", "/static/fonts/bricolage-ext.woff2", "/static/icons/icon.svg", "/manifest.webmanifest"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => Promise.allSettled(COQUE.map((u) => c.add(u)))).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== VERSION).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});

const reseauPuisCache = async (req, delai = 4000) => {
  const cache = await caches.open(VERSION);
  try {
    const ctl = new AbortController(), h = setTimeout(() => ctl.abort(), delai);
    const rep = await fetch(req, { signal: ctl.signal });
    clearTimeout(h);
    if (rep.ok) cache.put(req, rep.clone());
    return rep;
  } catch {
    return (await cache.match(req)) || (req.mode === "navigate" ? await cache.match("/") : undefined) || Response.error();
  }
};
const cachePuisReseau = async (req) => {
  const cache = await caches.open(VERSION), hit = await cache.match(req);
  if (hit) return hit;
  const rep = await fetch(req);
  if (rep.ok) cache.put(req, rep.clone());
  return rep;
};

self.addEventListener("fetch", (e) => {
  const req = e.request, url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== location.origin) return;
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/p/") || url.pathname === "/sw.js" || url.pathname.startsWith("/docs") || url.pathname.startsWith("/health")) return;
  if (req.mode === "navigate") return e.respondWith(reseauPuisCache(new Request("/"), 3000).then((r) => r));
  if (/\.(woff2?|png|svg|ico)$/.test(url.pathname)) return e.respondWith(cachePuisReseau(req));
  if (url.pathname.startsWith("/static/") || url.pathname === "/manifest.webmanifest") return e.respondWith(reseauPuisCache(req));
});
