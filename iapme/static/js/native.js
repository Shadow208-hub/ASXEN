// Pont avec la coque native Capacitor (Android / iOS). Sur le web, rien de ceci n'est actif : chaque fonction retombe sur le comportement du navigateur.
// `globalThis.IAPME_NATIVE` est fourni par la coque (mobile/pont.js, compilé en www/js/pont-natif.js) : plugins officiels Capacitor, stockage sécurisé, biométrie.
// `globalThis.IAPME_CONFIG` (www/config.js) porte l'adresse du serveur IAPME auquel l'application se connecte.

export const estApp = () => !!globalThis.Capacitor?.isNativePlatform?.();
export const plateforme = () => (estApp() ? globalThis.Capacitor.getPlatform?.() || "app" : "web");
const N = () => (estApp() ? globalThis.IAPME_NATIVE || null : null);

/** Adresse du serveur : en application, celle de config.js ; sur le web, le site qui a servi la page. */
export const urlApi = () => String(globalThis.IAPME_CONFIG?.apiBase || "").replace(/\/+$/, "") || location.origin;

/* ------------------------------------------------------------------ jeton de session (Keychain iOS / Keystore Android) */
const CLE_JETON = "token", CLE_LOCAL = "iapme.token";
const lsLire = () => { try { const v = localStorage.getItem(CLE_LOCAL); return v === null ? null : JSON.parse(v); } catch { return null; } };
const lsEcrire = (v) => { try { v === null ? localStorage.removeItem(CLE_LOCAL) : localStorage.setItem(CLE_LOCAL, JSON.stringify(v)); } catch { /* stockage indisponible */ } };
let file = Promise.resolve();                                  // les écritures partent dans l'ordre : le dernier jeton écrit est le bon
const enfiler = (f) => (file = file.then(f, f));

/** Lit le jeton : stockage sécurisé en application (avec reprise d'un ancien jeton resté en stockage web), localStorage sur le web. */
export async function lireJeton() {
  const ss = N()?.SecureStorage;
  if (!ss) return lsLire();
  try {
    if (!localStorage.getItem("iapme.installe")) {                // première ouverture après (ré)installation : le Keychain iOS survit à la désinstallation, pas le stockage web
      await ss.remove(CLE_JETON).catch(() => {});
      localStorage.setItem("iapme.installe", "1");
    }
    const v = await ss.get(CLE_JETON);
    if (v) return String(v);
    const ancien = lsLire();
    if (ancien) { await ss.set(CLE_JETON, ancien); lsEcrire(null); return ancien; }
  } catch (e) { console.warn("Stockage sécurisé indisponible", e); }
  return null;
}
export function ecrireJeton(jeton) {
  const ss = N()?.SecureStorage;
  if (!ss) return lsEcrire(jeton);
  return enfiler(async () => { try { await ss.set(CLE_JETON, jeton); lsEcrire(null); } catch (e) { console.warn("Écriture du jeton impossible", e); lsEcrire(jeton); } });
}
export function effacerJeton() {
  lsEcrire(null);
  const ss = N()?.SecureStorage;
  return ss ? enfiler(async () => { try { await ss.remove(CLE_JETON); } catch { /* déjà absent */ } }) : Promise.resolve();
}

/* ------------------------------------------------------------------ navigateur du système, fichiers */
/** Ouvre une adresse hors de l'application (page de paiement, lien WhatsApp) : navigateur du système en application, nouvel onglet sur le web. */
export async function ouvrirExterne(url) {
  const b = N()?.Browser;
  if (b) { try { await b.open({ url }); return; } catch (e) { console.warn("Ouverture du navigateur impossible", e); } }
  window.open(url, "_blank", "noopener");
}
export const fermerNavigateur = () => { try { return Promise.resolve(N()?.Browser?.close?.()).catch(() => {}); } catch { return Promise.resolve(); } };

const enBase64 = (blob) => new Promise((ok, ko) => { const r = new FileReader(); r.onerror = () => ko(r.error); r.onload = () => ok(String(r.result).split(",")[1] || ""); r.readAsDataURL(blob); });
const nomSur = (nom) => `iapme-${String(nom || "fichier").replace(/[^\w.\- ]+/g, "_").replace(/^\.+/, "").slice(0, 80)}`;

/** Remet un fichier (PDF de facture, export) à l'utilisateur : feuille de partage du téléphone (ouvrir, WhatsApp, e-mail, enregistrer…). Renvoie false sur le web. */
export async function livrerFichier(blob, nom, titre) {
  const n = N();
  if (!n?.Filesystem || !n?.Share) return false;
  const f = await n.Filesystem.writeFile({ path: nomSur(nom), data: await enBase64(blob), directory: "CACHE", recursive: true });
  await n.Share.share({ title: titre || nom, url: f.uri, dialogTitle: titre || nom });
  return true;
}
/** Supprime les fichiers temporaires laissés par les partages précédents (factures : données de l'entreprise). */
export async function nettoyerCache() {
  const fs = N()?.Filesystem;
  if (!fs) return;
  try {
    const { files } = await fs.readdir({ path: "", directory: "CACHE" });
    await Promise.all(files.filter((f) => (f.name || f).startsWith?.("iapme-")).map((f) => fs.deleteFile({ path: f.name || f, directory: "CACHE" }).catch(() => {})));
  } catch { /* dossier absent ou illisible : sans conséquence */ }
}

/* ------------------------------------------------------------------ événements de l'application */
/** Écoute un événement natif (`appUrlOpen`, `backButton`, `appStateChange`). Renvoie la fonction qui arrête l'écoute. */
export async function ecouter(evenement, rappel) {
  const a = N()?.App;
  if (!a) return () => {};
  const h = await a.addListener(evenement, rappel);
  return () => h.remove();
}
export const quitter = () => { try { N()?.App?.exitApp?.(); } catch { /* pas de sortie possible */ } };
export async function lienDeLancement() { try { return (await N()?.App?.getLaunchUrl?.())?.url || null; } catch { return null; } }

/** « iapme://paiement?etat=ok&ref=IAPME… » → { etat, ref } ; tout autre lien est ignoré. Les valeurs sont validées strictement (le lien vient d'une page web, donc d'une source non fiable). */
export function analyserLien(url) {
  const m = /^iapme:\/\/paiement\/?\?([^#]*)/i.exec(String(url || ""));
  if (!m) return null;
  const p = new URLSearchParams(m[1]);
  const etat = ["ok", "attente", "echec", "annule"].includes(p.get("etat")) ? p.get("etat") : "attente";
  const ref = /^[A-Za-z0-9]{6,40}$/.test(p.get("ref") || "") ? p.get("ref") : null;
  return { etat, ref };
}

/* ------------------------------------------------------------------ habillage natif */
export async function initHabillage(sombre) {
  document.documentElement.dataset.app = plateforme();
  const n = N();
  if (!n) return;
  try { await n.SystemBars?.setStyle({ style: sombre ? "DARK" : "LIGHT" }); } catch { /* non pris en charge */ }      // LIGHT = icônes sombres sur fond clair
  try { await n.SplashScreen?.hide(); } catch { /* déjà masqué */ }
}

/* ------------------------------------------------------------------ biométrie (empreinte, visage, code du téléphone) */
export async function biometrieDisponible() {
  const b = N()?.BiometricAuth;
  if (!b) return false;
  try { const r = await b.checkBiometry(); return !!(r.isAvailable || r.deviceIsSecure); } catch { return false; }
}
export async function authentifier(raison, { annuler = "Annuler" } = {}) {
  const b = N()?.BiometricAuth;
  if (!b) return false;
  try { await b.authenticate({ reason: raison, cancelTitle: annuler, allowDeviceCredential: true, iosFallbackTitle: "", androidTitle: raison }); return true; } catch { return false; }
}
