// Vérifie statiquement que chaque nom importé est bien exporté par le module visé (les modules touchent le DOM : on ne peut pas les importer sous Node).
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
const racine = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "static", "js");
const fichiers = [];
(function parcourir(d) { for (const f of fs.readdirSync(d, { withFileTypes: true })) { const p = path.join(d, f.name); if (f.isDirectory()) parcourir(p); else if (p.endsWith(".js")) fichiers.push(p); } })(racine);
const exportsDe = (f) => {
  const s = fs.readFileSync(f, "utf8"), noms = new Set();
  for (const m of s.matchAll(/^export\s+(?:async\s+)?(?:const|let|var|function\*?|class)\s+([A-Za-z_$][\w$]*)/gm)) noms.add(m[1]);
  for (const m of s.matchAll(/^export\s*\{([^}]*)\}/gm)) for (const n of m[1].split(",")) { const x = n.trim().split(/\s+as\s+/).pop(); if (x) noms.add(x); }
  if (/^export\s+default\b/m.test(s)) noms.add("default");
  return noms;
};
const cache = new Map(), utilises = new Map();
let erreurs = 0;
for (const f of fichiers) {
  const s = fs.readFileSync(f, "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
  for (const m of s.matchAll(/^import\s+(?:(\w+)\s*,?\s*)?(?:\{([^}]*)\})?\s*from\s*["']([^"']+)["']/gm)) {
    const cible = path.resolve(path.dirname(f), m[3]);
    if (!fs.existsSync(cible)) { console.log(`INTROUVABLE ${path.relative(racine, f)} → ${m[3]}`); erreurs++; continue; }
    if (!cache.has(cible)) cache.set(cible, exportsDe(cible));
    const ex = cache.get(cible);
    if (m[1] && !ex.has("default")) { console.log(`PAS DE DEFAULT ${path.relative(racine, f)} ← ${m[3]}`); erreurs++; }
    for (const n of (m[2] || "").split(",")) { const nom = n.trim().split(/\s+as\s+/)[0]; if (nom && !ex.has(nom)) { console.log(`MANQUE ${path.relative(racine, f)} : « ${nom} » absent de ${m[3]}`); erreurs++; } }
  }
}
// noms utilisés mais non importés : détection grossière des identifiants fréquents
const courants = ["t", "tn", "html", "raw", "esc", "mount", "ico", "money", "num", "run", "toast", "api", "S", "actions", "formulaires", "saisies", "drawer", "modal", "confirmer", "vide", "squelettes", "seg", "$", "$$", "bus", "can", "peutGerer", "donnees", "nettoyer", "dateCourte", "dateLongue", "debounce", "arrondi", "nombreSaisi", "iso", "uid", "dec", "pct", "moneyCompact", "combo", "store", "UserError", "ApiError", "celluleStatut", "ouvrirPdf", "whatsapp", "joursRestants", "nomPays", "initiales", "telecharger", "ouvrirBlob", "getLang"];
for (const f of fichiers) {
  if (/core\.js$|i18n\.js$/.test(f)) continue;
  const s = fs.readFileSync(f, "utf8");
  const sans = s.replace(/\/\/.*$/gm, "").replace(/\/\*[\s\S]*?\*\//g, "");
  const importes = new Set();
  for (const m of sans.matchAll(/^import\s+(?:(\w+)\s*,?\s*)?(?:\{([^}]*)\})?\s*from/gm)) { if (m[1]) importes.add(m[1]); for (const n of (m[2] || "").split(",")) importes.add(n.trim().split(/\s+as\s+/).pop()); }
  const locaux = new Set([...sans.matchAll(/(?:const|let|var|function|class)\s+([A-Za-z_$][\w$]*)/g)].map((m) => m[1]));
  for (const m of sans.matchAll(/(?:const|let|var)\s*\{([^}]*)\}/g)) for (const n of m[1].split(",")) locaux.add(n.trim().split(/[:=\s]/).pop());
  for (const m of sans.matchAll(/(?:const|let)\s*\[([^\]]*)\]/g)) for (const n of m[1].split(",")) locaux.add(n.trim());
  for (const m of sans.matchAll(/\(([^()]*)\)\s*=>|(\w+)\s*=>/g)) for (const n of (m[1] || m[2] || "").split(",")) locaux.add(n.trim().replace(/[=\s].*$/, "").replace(/[{}[\]]/g, ""));
  for (const m of sans.matchAll(/function\s*\w*\s*\(([^)]*)\)/g)) for (const n of m[1].split(",")) locaux.add(n.trim().replace(/[=\s].*$/, "").replace(/[{}]/g, ""));
  for (const nom of courants) {
    const re = new RegExp(`(?<![\\w$.\\"'\`-])${nom.replace("$", "\\$")}\\s*\\(`, "g");
    if (re.test(sans) && !importes.has(nom) && !locaux.has(nom)) { console.log(`NON IMPORTÉ ${path.relative(racine, f)} : « ${nom}( » utilisé sans import`); erreurs++; }
  }
}
console.log(erreurs ? `${erreurs} problème(s)` : "Imports OK");
