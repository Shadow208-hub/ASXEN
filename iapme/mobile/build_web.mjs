// Prépare mobile/www : l'interface web (../static) embarquée dans l'application, configurée pour parler à votre serveur IAPME.
//   IAPME_API_BASE=https://app.votre-domaine.com node build_web.mjs     (production : HTTPS obligatoire)
//   node build_web.mjs --dev [--api http://10.0.2.2:8000]                (développement : émulateur Android → serveur de la machine)
//   node build_web.mjs --check                                           (contrôle de cohérence de www, sans rien écrire)
import { build } from "esbuild";
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ici = dirname(fileURLToPath(import.meta.url));
const STATIC = resolve(ici, "../static"), WWW = resolve(ici, "www");
const args = process.argv.slice(2);
const dev = args.includes("--dev"), verifier = args.includes("--check");
const option = (nom) => { const i = args.indexOf(nom); return i >= 0 ? args[i + 1] : undefined; };
const echec = (m) => { console.error(`✗ ${m}`); process.exit(1); };

/** Adresse du serveur : HTTPS obligatoire en production (jeton de session et données de l'entreprise), sans chemin ni paramètre. */
function adresseServeur() {
  const brute = option("--api") || process.env.IAPME_API_BASE || (dev ? "http://10.0.2.2:8000" : "");
  if (!brute) echec("Adresse du serveur manquante : IAPME_API_BASE=https://votre-serveur node build_web.mjs (ou --dev pour un essai local).");
  let u;
  try { u = new URL(brute); } catch { echec(`Adresse invalide : ${brute}`); }
  if (u.pathname !== "/" || u.search || u.hash || u.username) echec("L'adresse du serveur ne doit contenir ni chemin, ni paramètre, ni identifiant (ex. https://app.exemple.com).");
  if (u.protocol !== "https:" && !(dev && u.protocol === "http:")) echec("L'adresse du serveur doit être en HTTPS (le mode --dev accepte http pour les essais locaux).");
  return u.origin;
}

/** Politique de sécurité du contenu de l'application : mêmes règles que le serveur, plus la seule adresse du serveur IAPME pour les appels d'API. */
const csp = (api) => ["default-src 'self'", "img-src 'self' data: blob:", "style-src 'self' 'unsafe-inline'", "script-src 'self'", `connect-src 'self' ${api}`, "base-uri 'self'", "form-action 'self'", "object-src 'none'"].join("; ");

function transformerIndex(html, api) {
  let h = html
    .replace(/<link rel="manifest"[^>]*>\n?/, "")                                    // pas de PWA dans la coque native
    .replace(/<link rel="preload" href="\/static\/fonts[^>]*>\n?/, "");
  h = h.replace('<meta charset="utf-8">\n', `<meta charset="utf-8">\n<meta http-equiv="Content-Security-Policy" content="${csp(api)}">\n`);
  h = h.replace('<script type="module" src="/static/js/main.js"></script>', '<script src="/config.js"></script>\n<script src="/static/js/pont-natif.js"></script>\n<script type="module" src="/static/js/main.js"></script>');
  if (!h.includes("Content-Security-Policy") || !h.includes("/config.js") || !h.includes("pont-natif.js")) echec("index.html : structure inattendue, transformation incomplète.");
  return h;
}

function listerFichiers(dossier, base = dossier) {
  return readdirSync(dossier).flatMap((n) => { const p = join(dossier, n); return statSync(p).isDirectory() ? listerFichiers(p, base) : [p.slice(base.length + 1)]; });
}

function controle() {
  if (!existsSync(join(WWW, "index.html"))) echec("www/index.html absent : lancez d'abord `npm run build:web`.");
  const index = readFileSync(join(WWW, "index.html"), "utf8");
  const manque = [...index.matchAll(/(?:src|href)="(\/[^"]+)"/g)].map((m) => m[1]).filter((u) => !existsSync(join(WWW, u)));
  if (manque.length) echec(`Fichiers référencés par index.html mais absents : ${manque.join(", ")}`);
  const cfg = readFileSync(join(WWW, "config.js"), "utf8");
  const api = /"apiBase":\s*"([^"]+)"/.exec(cfg)?.[1];
  if (!api) echec("config.js : apiBase absent.");
  if (!index.includes(`connect-src 'self' ${api}`)) echec("La politique CSP n'autorise pas l'adresse du serveur de config.js.");
  const imports = new Set();
  for (const f of listerFichiers(join(WWW, "static/js")).filter((x) => x.endsWith(".js") && !x.startsWith("vendor") && !x.startsWith("pont-natif"))) {
    for (const m of readFileSync(join(WWW, "static/js", f), "utf8").matchAll(/from "(\.[^"]+)"|import\("(\.[^"]+)"\)/g)) {
      const cible = resolve(join(WWW, "static/js", dirname(f)), m[1] || m[2]);
      if (!existsSync(cible)) imports.add(`${f} → ${m[1] || m[2]}`);
    }
  }
  if (imports.size) echec(`Imports introuvables : ${[...imports].join(" ; ")}`);
  console.log(`✓ www cohérent : ${listerFichiers(WWW).length} fichiers, serveur ${api}`);
}

if (verifier) { controle(); process.exit(0); }

/** capacitor.config.json suit le mode : en développement, l'origine Android devient http://localhost (sinon le WebView https refuserait d'appeler un serveur http : contenu mixte). */
function ajusterConfigCapacitor() {
  const f = join(ici, "capacitor.config.json"), c = JSON.parse(readFileSync(f, "utf8"));
  if (dev) c.server = { ...c.server, androidScheme: "http" }; else delete c.server;
  writeFileSync(f, `${JSON.stringify(c, null, 2)}\n`);
}

const api = adresseServeur();
ajusterConfigCapacitor();
rmSync(WWW, { recursive: true, force: true });
mkdirSync(join(WWW, "static"), { recursive: true });
// Contenu embarqué : tout `static` sauf ce qui n'a de sens que pour le site web (service worker, manifeste PWA, page de retour de paiement servie par le serveur).
const EXCLUS = new Set(["sw.js", "manifest.webmanifest", "retour-app.html", "index.html"]);
for (const n of readdirSync(STATIC)) if (!EXCLUS.has(n)) cpSync(join(STATIC, n), join(WWW, "static", n), { recursive: true });
rmSync(join(WWW, "static/js/retour-app.js"), { force: true });
writeFileSync(join(WWW, "index.html"), transformerIndex(readFileSync(join(STATIC, "index.html"), "utf8"), api));
writeFileSync(join(WWW, "config.js"), `// Généré par build_web.mjs — ne pas modifier.\nwindow.IAPME_CONFIG = ${JSON.stringify({ apiBase: api, dev })};\n`);
await build({ entryPoints: [join(ici, "pont.js")], outfile: join(WWW, "static/js/pont-natif.js"), bundle: true, format: "iife", target: ["es2020"], minify: true, legalComments: "none", logLevel: "warning" });
controle();
console.log(`  Serveur : ${api}${dev ? "  (mode développement : http autorisé)" : ""}`);
