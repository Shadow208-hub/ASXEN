// Noyau : gabarits HTML échappés, état, API, formats, composants d'interface.
import { t, tn, getLang } from "./i18n.js";
import { e164 } from "./telephone.js";
import { ecrireJeton, effacerJeton, estApp, livrerFichier, lireJeton, ouvrirExterne, urlApi } from "./native.js";
export { effacerJeton, estApp, lireJeton, ouvrirExterne };
export { t, tn };

/* ------------------------------------------------------------------ gabarits (tout est échappé sauf html`` / raw) */
class Raw { constructor(s) { this.s = s; } toString() { return this.s; } }
const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ESC[c]);
const flat = (v) => (v instanceof Raw ? v.s : Array.isArray(v) ? v.map(flat).join("") : v == null || v === false ? "" : esc(v));
export const html = (s, ...v) => new Raw(s.reduce((o, x, i) => o + x + (i < v.length ? flat(v[i]) : ""), ""));
export const raw = (s) => new Raw(String(s));
export const mount = (el, tpl) => { el.innerHTML = tpl instanceof Raw ? tpl.s : esc(tpl); return el; };
export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

/* ------------------------------------------------------------------ icônes */
const D = {
  home: "M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10", receipt: "M6 3h12v18l-3-2-3 2-3-2-3 2V3zM9 8h6M9 12h6",
  caisse: "M6 3h12a1 1 0 011 1v16a1 1 0 01-1 1H6a1 1 0 01-1-1V4a1 1 0 011-1zM8 7h8M8 12h.01M12 12h.01M16 12h.01M8 16h.01M12 16h.01M16 16h.01",
  box: "M21 8l-9-5-9 5v8l9 5 9-5V8zM3 8l9 5 9-5M12 13v8", users: "M16 20v-1a4 4 0 00-4-4H8a4 4 0 00-4 4v1M10 11a3.5 3.5 0 100-7 3.5 3.5 0 000 7zM20 20v-1a4 4 0 00-3-3.87M16 4.13a3.5 3.5 0 010 6.74",
  wallet: "M4 7h14a2 2 0 012 2v9a2 2 0 01-2 2H4a1 1 0 01-1-1V8a1 1 0 011-1zM4 7l11-3v3M16 13.5h.01",
  spark: "M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3zM19 16l.7 2 2 .7-2 .7-.7 2-.7-2-2-.7 2-.7.7-2z",
  sliders: "M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0M14 4v4M8 10v4M16 16v4", plus: "M12 5v14M5 12h14", minus: "M5 12h14", search: "M11 19a8 8 0 100-16 8 8 0 000 16zM21 21l-4.3-4.3",
  x: "M6 6l12 12M18 6L6 18", check: "M5 12.5l4.5 4.5L19 7.5", camera: "M4 8h3l2-3h6l2 3h3a1 1 0 011 1v10a1 1 0 01-1 1H4a1 1 0 01-1-1V9a1 1 0 011-1zM12 17a4 4 0 100-8 4 4 0 000 8z",
  upload: "M12 16V4M7 9l5-5 5 5M4 16v3a1 1 0 001 1h14a1 1 0 001-1v-3", send: "M4 12l16-8-6 16-3-7-7-1z",
  trash: "M4 7h16M10 11v6M14 11v6M6 7l1 12a1 1 0 001 1h8a1 1 0 001-1l1-12M9 7V4h6v3", edit: "M4 20h4L19 9l-4-4L4 16v4zM13.5 6.5l4 4",
  back: "M15 5l-7 7 7 7", down: "M6 9l6 6 6-6", download: "M12 4v12M7 11l5 5 5-5M4 20h16",
  link: "M10 14a4 4 0 005.7 0l3-3a4 4 0 00-5.7-5.7l-1 1M14 10a4 4 0 00-5.7 0l-3 3A4 4 0 0011 18.7l1-1",
  chat: "M4 5h16a1 1 0 011 1v10a1 1 0 01-1 1H10l-5 4v-4H4a1 1 0 01-1-1V6a1 1 0 011-1z", alert: "M12 4l9 16H3L12 4zM12 10v4M12 17h.01",
  wifioff: "M3 3l18 18M8.5 16.4a5 5 0 017 0M2 8.8a15 15 0 015-3M10 5.2a15 15 0 0112 3.6M5 12.6a10 10 0 014.4-2.6M12 20h.01",
  mail: "M4 5h16a1 1 0 011 1v12a1 1 0 01-1 1H4a1 1 0 01-1-1V6a1 1 0 011-1zM3 7l9 6 9-6", file: "M7 3h7l5 5v12a1 1 0 01-1 1H7a1 1 0 01-1-1V4a1 1 0 011-1zM14 3v5h5",
  more: "M5 12h.01M12 12h.01M19 12h.01", logout: "M9 4H5a1 1 0 00-1 1v14a1 1 0 001 1h4M16 8l4 4-4 4M20 12H9", barcode: "M4 6v12M7 6v12M10 6v12M14 6v12M17 6v12M20 6v12",
  globe: "M12 21a9 9 0 100-18 9 9 0 000 18zM3 12h18M12 3a14 14 0 010 18M12 3a14 14 0 000 18", card: "M3 6h18a1 1 0 011 1v10a1 1 0 01-1 1H3a1 1 0 01-1-1V7a1 1 0 011-1zM2 10h20",
  bolt: "M13 3L5 14h6l-1 7 8-11h-6l1-7z", undo: "M9 14L4 9l5-5M4 9h10a6 6 0 010 12h-3",
  leaf: "M20 4C10 4 4 9 4 15a5 5 0 005 5c6 0 11-6 11-16zM4 20c2-5 5-8 9-10",
  warehouse: "M3 10l9-6 9 6v10H3V10zM8 20v-6h8v6M8 17h8",
  swap: "M7 7h13l-3-3M17 17H4l3 3", clipboard: "M9 4h6v3H9V4zM7 5H5a1 1 0 00-1 1v14a1 1 0 001 1h14a1 1 0 001-1V6a1 1 0 00-1-1h-2M8 12h8M8 16h5",
  grid: "M4 4h7v7H4V4zM13 4h7v7h-7V4zM4 13h7v7H4v-7zM13 13h7v7h-7v-7z", history: "M3 12a9 9 0 109-9 9 9 0 00-7 3.4M3 4v5h5M12 8v4l3 2",
  eye: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 15a3 3 0 100-6 3 3 0 000 6z",
  eyeoff: "M3 3l18 18M10.6 6.1A9.8 9.8 0 0112 6c6 0 10 6 10 6a17 17 0 01-3.2 3.9M6.6 7.6C3.9 9.4 2 12 2 12s4 6 10 6c1.4 0 2.7-.3 3.8-.8M9.9 9.9a3 3 0 004.2 4.2",
  copy: "M9 9h11v11H9V9zM5 15V4h11", shield: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3zM9 12l2 2 4-4",
  key: "M15 7a4 4 0 11-3.5 6L4 20.5V17h3v-2h2v-2l2.5-.5A4 4 0 0115 7zM16 8h.01",
  pin: "M12 21s7-6.2 7-11a7 7 0 10-14 0c0 4.8 7 11 7 11zM12 12a2.5 2.5 0 100-5 2.5 2.5 0 000 5z", truck: "M3 6h11v10H3V6zM14 10h4l3 3v3h-7v-6zM7 19a1.5 1.5 0 100-3 1.5 1.5 0 000 3zM17 19a1.5 1.5 0 100-3 1.5 1.5 0 000 3z",
};
export const ico = (n, cls = "") => raw(`<svg class="ico ${cls}" viewBox="0 0 24 24" aria-hidden="true"><path d="${D[n] || D.more}"/></svg>`);

/* ------------------------------------------------------------------ état & stockage */
export const S = { token: null, user: null, ent: null, plan: "gratuit", statut: "gratuit", limites: {}, meta: null, online: navigator.onLine, modules: [], perms: [] };
export const store = {
  get(k, d = null) { try { const v = localStorage.getItem(`iapme.${k}`); return v === null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem(`iapme.${k}`, JSON.stringify(v)); return true; } catch { return false; } },
  del(k) { try { localStorage.removeItem(`iapme.${k}`); } catch { /* stockage indisponible */ } },
};
const ecouteurs = {};
export const bus = { on(n, f) { (ecouteurs[n] ||= []).push(f); }, emit(n, d) { (ecouteurs[n] || []).forEach((f) => f(d)); } };
/** Enregistre (ou remplace) le jeton de session : stockage sécurisé du téléphone en application (Keychain / Keystore), localStorage sur le web. */
export function definirJeton(token) { S.token = token; ecrireJeton(token); }
export const can = (...roles) => roles.includes(S.user?.role);
export const peutGerer = () => can("owner", "admin", "manager");
/** Permission fine (matrice du serveur, reprise dans /auth/me) et module sectoriel actif. Le serveur reste l'autorité : ceci ne sert qu'à masquer ce qui serait refusé. */
export const peut = (permission) => S.perms.includes("*") || S.perms.includes(permission);
export const moduleActif = (code) => S.modules.includes(code);

/* ------------------------------------------------------------------ API */
export class UserError extends Error {}
export class ApiError extends Error { constructor(status, message, code, repli = false) { super(message); this.status = status; this.code = code; this.repli = repli; } }
const texteErreur = (j, status) => {
  const d = j?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d) && d.length) return d.map((e) => e.msg || e).join(" · ");
  return status >= 500 ? t("err.serveur") : t("err.inconnue");
};
async function appel(method, path, { params, body, form, brut } = {}) {
  const url = new URL(`/api/v1${path}`, urlApi());
  for (const [k, v] of Object.entries(params || {})) if (v !== undefined && v !== null && v !== "" && v !== false) url.searchParams.set(k, v);
  const headers = { "Accept-Language": getLang() };         // le serveur répond (messages d'erreur) dans la langue de l'interface
  if (S.token) headers.Authorization = `Bearer ${S.token}`;
  let data;
  if (form) data = form;
  else if (body !== undefined) { headers["Content-Type"] = "application/json"; data = JSON.stringify(body); }
  let r;
  try { r = await fetch(url, { method, headers, body: data }); } catch { throw new ApiError(0, t("err.reseau")); }
  if (brut && r.ok) return r;
  if (r.status === 204) return null;
  const j = await r.json().catch(() => null);
  if (!r.ok) {
    if (r.status === 401 && S.token) bus.emit("session-expiree");
    throw new ApiError(r.status, texteErreur(j, r.status), j?.code, j?.repli === true);
  }
  return j;
}
export const api = {
  get: (p, params) => appel("GET", p, { params }), put: (p, body) => appel("PUT", p, { body }), post: (p, body, params) => appel("POST", p, { body, params }), patch: (p, body) => appel("PATCH", p, { body }),
  del: (p) => appel("DELETE", p), upload: (p, form) => appel("POST", p, { form }), brut: (p, params) => appel("GET", p, { params, brut: true }),
};

/** Exécute une action utilisateur : gère l'état occupé du bouton, les erreurs, le dépassement de quota. */
export async function run(fn, { btn, ok } = {}) {
  if (btn) btn.setAttribute("aria-busy", "true");
  try {
    const r = await fn();
    if (ok) toast(ok);
    return r;
  } catch (e) {
    if (e instanceof ApiError && e.status === 402) quotaModal(e.message);
    else if (e instanceof ApiError || e instanceof UserError) toast(e.message, "err");
    else { console.error(e); toast(t("err.inconnue"), "err"); }
    return undefined;
  } finally { if (btn) btn.removeAttribute("aria-busy"); }
}

/* ------------------------------------------------------------------ formats */
const parler = () => (S.ent?.pays ? `${getLang()}-${S.ent.pays}` : getLang());
const cacheFmt = new Map();
function fmt(cle, make) {
  const k = `${cle}|${parler()}`;
  if (!cacheFmt.has(k)) { try { cacheFmt.set(k, make(parler())); } catch { cacheFmt.set(k, make(getLang())); } }
  return cacheFmt.get(k);
}
export const money = (v, cur = S.ent?.devise || "EUR") => fmt(`m${cur}`, (l) => new Intl.NumberFormat(l, { style: "currency", currency: cur })).format(Number(v) || 0);
export const moneyCompact = (v, cur = S.ent?.devise || "EUR") => fmt(`c${cur}`, (l) => new Intl.NumberFormat(l, { style: "currency", currency: cur, notation: "compact", maximumFractionDigits: 1 })).format(Number(v) || 0);
export const num = (v, max = 2) => fmt(`n${max}`, (l) => new Intl.NumberFormat(l, { maximumFractionDigits: max })).format(Number(v) || 0);
export const pct = (v) => `${v > 0 ? "+" : ""}${num(v, 1)} %`;
export const dec = (cur = S.ent?.devise) => (S.meta?.devises?.find((d) => d.code === cur)?.decimales ?? 2);
export const parseIso = (s) => { const [y, m, d] = String(s).slice(0, 10).split("-").map(Number); return new Date(y, m - 1, d); };
export const iso = (d = new Date()) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const dateCourte = (s) => {
  if (!s) return "";
  const d = parseIso(s), meme = d.getFullYear() === new Date().getFullYear();
  return fmt(meme ? "dc" : "dca", (l) => new Intl.DateTimeFormat(l, meme ? { day: "numeric", month: "short" } : { day: "numeric", month: "short", year: "numeric" })).format(d);
};
export const dateLongue = (s) => (s ? fmt("dl", (l) => new Intl.DateTimeFormat(l, { dateStyle: "long" })).format(typeof s === "string" && s.length <= 10 ? parseIso(s) : new Date(s)) : "");
export const nomPays = (code) => { try { return new Intl.DisplayNames([getLang()], { type: "region" }).of(code) || code; } catch { return code; } };
/** Horodatage serveur (UTC, parfois sans suffixe de fuseau) affiché dans le fuseau de l'entreprise. */
export const quand = (iso) => { if (!iso) return ""; const d = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`); return Number.isNaN(+d) ? "" : new Intl.DateTimeFormat(getLang(), { dateStyle: "medium", timeStyle: "short", timeZone: S.ent?.fuseau || undefined }).format(d); };
export const joursRestants = (isoStr) => (isoStr ? Math.max(0, Math.ceil((new Date(isoStr) - Date.now()) / 864e5)) : 0);
export const initiales = (s) => String(s || "?").trim().split(/\s+/).slice(0, 2).map((x) => x[0]).join("").toUpperCase();
export const debounce = (fn, ms = 250) => { let h; return (...a) => { clearTimeout(h); h = setTimeout(() => fn(...a), ms); }; };
export const uid = () => (crypto.randomUUID ? crypto.randomUUID().replace(/-/g, "") : `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 12)}`);
export const arrondi = (v, d = dec()) => { const f = 10 ** d; return Math.round((Number(v) + Number.EPSILON) * f) / f; };
export const nombreSaisi = (s) => { const v = parseFloat(String(s ?? "").replace(/\s/g, "").replace(",", ".")); return Number.isFinite(v) ? v : 0; };

/* ------------------------------------------------------------------ actions déléguées */
export const actions = {};
export const formulaires = {};
export const saisies = {};
document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-act]");
  if (!el || el.disabled) return;
  const fn = actions[el.dataset.act];
  if (fn) { if (el.tagName === "A" && !el.hasAttribute("href")) e.preventDefault(); fn(el, e); }
});
document.addEventListener("submit", (e) => {
  const f = e.target.closest("form[data-form]");
  if (!f) return;
  e.preventDefault();
  formulaires[f.dataset.form]?.(f, e);
});
for (const type of ["input", "change"]) {
  document.addEventListener(type, (e) => {
    const el = e.target.closest(`[data-${type}]`);
    if (el) saisies[el.dataset[type]]?.(el, e);
  });
}
export const donnees = (form) => Object.fromEntries(new FormData(form).entries());
export const nettoyer = (o) => Object.fromEntries(Object.entries(o).map(([k, v]) => [k, v === "" ? null : v]));

/* ------------------------------------------------------------------ calques : tiroir, modale, confirmation, toasts */
const calques = $("#layers");
const pile = [];
const FOCUSABLE = 'a[href],button:not([disabled]),input:not([disabled]):not([type=hidden]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])';

function empiler(el, voile, onClose, large) {
  const precedent = document.activeElement;
  const entree = { el, voile, onClose, precedent };
  pile.push(entree);
  calques.append(voile, el);
  const ferme = () => {
    const i = pile.indexOf(entree);
    if (i < 0) return;
    pile.splice(i, 1);
    el.remove(); voile.remove();
    document.body.style.overflow = pile.length ? "hidden" : "";
    onClose?.();
    if (precedent?.isConnected) precedent.focus?.();
  };
  entree.fermer = ferme;
  voile.addEventListener("click", ferme);
  document.body.style.overflow = "hidden";
  setTimeout(() => (el.querySelector("[autofocus]") || el.querySelector(".corps input, .corps select, .corps textarea") || el.querySelector(FOCUSABLE))?.focus({ preventScroll: true }), 30);
  return ferme;
}
document.addEventListener("keydown", (e) => {
  const haut = pile[pile.length - 1];
  if (!haut) return;
  if (e.key === "Escape") { e.preventDefault(); haut.fermer(); return; }
  if (e.key === "Tab") {
    const f = [...haut.el.querySelectorAll(FOCUSABLE)].filter((x) => x.offsetParent !== null);
    if (!f.length) return;
    const premier = f[0], dernier = f[f.length - 1];
    if (e.shiftKey && document.activeElement === premier) { e.preventDefault(); dernier.focus(); } else if (!e.shiftKey && document.activeElement === dernier) { e.preventDefault(); premier.focus(); }
  }
});

/** Calque libre (palette de commandes…) : voile, focus, Échap, retour du focus. Renvoie la fonction de fermeture. */
export function calque(el, onClose) {
  const voile = Object.assign(document.createElement("div"), { className: "voile" });
  return empiler(el, voile, onClose);
}

/** Tiroir latéral (feuille plein écran sur mobile). `body` / `foot` : html``. Renvoie un contrôleur. */
export function drawer({ title, body, foot, large = false, onClose }) {
  const voile = Object.assign(document.createElement("div"), { className: "voile" });
  const el = document.createElement("aside");
  el.className = `tiroir${large ? " large" : ""}`;
  el.setAttribute("role", "dialog"); el.setAttribute("aria-modal", "true"); el.setAttribute("aria-label", title);
  const ctl = {
    el,
    set(b, f) { mount($(".corps", el), b); if (f !== undefined) { const ft = $("footer", el); mount(ft, f); ft.hidden = f === "" || f?.s === ""; } },
    title(x) { $("h2", el).textContent = x; el.setAttribute("aria-label", x); },
    $: (s) => $(s, el),
  };
  el.innerHTML = `<header><h2>${esc(title)}</h2><button class="btn icon ghost" data-act="fermer" aria-label="${esc(t("commun.fermer"))}">${ico("x")}</button></header><div class="corps"></div><footer></footer>`;
  ctl.close = empiler(el, voile, onClose, large);
  ctl.set(body, foot ?? "");
  return ctl;
}
actions.fermer = (el) => { const e = pile.find((p) => p.el.contains(el)); e?.fermer(); };
export const fermerTout = () => [...pile].reverse().forEach((p) => p.fermer());
/** Ferme le calque le plus récent (tiroir, fenêtre) ; false s'il n'y en a pas — sert au bouton « retour » d'Android. */
export const fermerDernier = () => { const e = pile[pile.length - 1]; if (!e) return false; e.fermer(); return true; };

export function modal({ title, body, actionsHtml }) {
  const voile = Object.assign(document.createElement("div"), { className: "voile" });
  const el = document.createElement("div");
  el.className = "modale"; el.setAttribute("role", "dialog"); el.setAttribute("aria-modal", "true"); el.setAttribute("aria-label", title);
  mount(el, html`<h2>${title}</h2><div>${body}</div><div class="actions">${actionsHtml}</div>`);
  const ferme = empiler(el, voile);
  return { el, close: ferme };
}
export function confirmer(message, { ok = t("commun.confirmer"), danger = false, titre = t("commun.confirmation") } = {}) {
  return new Promise((resolve) => {
    const m = modal({ title: titre, body: html`<p class="muted">${message}</p>`, actionsHtml: html`<button class="btn" data-r="0">${t("commun.annuler")}</button><button class="btn ${danger ? "danger" : "primary"}" data-r="1" autofocus>${ok}</button>` });
    m.el.addEventListener("click", (e) => { const b = e.target.closest("[data-r]"); if (b) { m.close(); resolve(b.dataset.r === "1"); } });
    const obs = new MutationObserver(() => { if (!m.el.isConnected) { obs.disconnect(); resolve(false); } });
    obs.observe(calques, { childList: true });
  });
}
export function quotaModal(message) {
  const m = modal({ title: t("quota.titre"), body: html`<p>${message}</p><p class="muted">${t("quota.aide")}</p>`,
    actionsHtml: html`<button class="btn" data-r="x">${t("commun.plus_tard")}</button><button class="btn primary" data-r="plans">${t("quota.voir_plans")}</button>` });
  m.el.addEventListener("click", (e) => { const b = e.target.closest("[data-r]"); if (!b) return; m.close(); if (b.dataset.r === "plans") { fermerTout(); location.hash = "#/reglages/abonnement"; } });
}
export function toast(message, genre = "") {
  const el = Object.assign(document.createElement("div"), { className: `toast ${genre}`, textContent: message });
  $("#toasts").append(el);
  setTimeout(() => el.remove(), genre === "err" ? 6500 : 3800);
}

/* ------------------------------------------------------------------ liste déroulante avec recherche (client, produit…) */
export function combo(input, { chercher, choisir, afficher }) {
  const boite = document.createElement("div");
  boite.className = "combo";
  input.parentNode.insertBefore(boite, input);
  boite.append(input);
  input.setAttribute("autocomplete", "off"); input.setAttribute("role", "combobox"); input.setAttribute("aria-expanded", "false");
  let ul = null, items = [], idx = -1, seq = 0;
  const fermer = () => { ul?.remove(); ul = null; idx = -1; input.setAttribute("aria-expanded", "false"); };
  const marquer = () => [...(ul?.querySelectorAll("button") || [])].forEach((b, i) => b.setAttribute("aria-selected", String(i === idx)));
  const pick = (i) => { const it = items[i]; if (!it) return; fermer(); choisir(it, input); };
  const ouvrir = async () => {
    const n = ++seq;
    let r = [];
    try { r = await chercher(input.value.trim()); } catch { r = []; }
    if (n !== seq) return;
    items = r; idx = items.length ? 0 : -1;
    fermer();
    if (!items.length) return;
    ul = document.createElement("ul"); ul.setAttribute("role", "listbox");
    ul.innerHTML = items.map((it, i) => `<li><button type="button" data-i="${i}">${afficher(it)}</button></li>`).join("");
    boite.append(ul); input.setAttribute("aria-expanded", "true"); marquer();
  };
  const ouvrirDiffere = debounce(ouvrir, 180);
  input.addEventListener("input", ouvrirDiffere);
  input.addEventListener("focus", () => { if (!ul) ouvrir(); });
  input.addEventListener("keydown", (e) => {
    if (!ul) return;
    if (e.key === "ArrowDown") { e.preventDefault(); idx = Math.min(items.length - 1, idx + 1); marquer(); } else if (e.key === "ArrowUp") { e.preventDefault(); idx = Math.max(0, idx - 1); marquer(); } else if (e.key === "Enter" && idx >= 0) { e.preventDefault(); e.stopPropagation(); pick(idx); } else if (e.key === "Escape") { e.stopPropagation(); fermer(); }
  });
  boite.addEventListener("mousedown", (e) => { const b = e.target.closest("button[data-i]"); if (b) { e.preventDefault(); pick(+b.dataset.i); } });
  input.addEventListener("blur", () => setTimeout(fermer, 120));
  return { fermer };
}

/* ------------------------------------------------------------------ petits gabarits partagés */
export const vide = (titre, texte, bouton) => html`<div class="vide"><h3>${titre}</h3>${texte ? html`<p>${texte}</p>` : ""}${bouton || ""}</div>`;
export const squelettes = (n = 6) => raw('<div class="squelette"></div>'.repeat(n));
export const seg = (act, options, valeur, extra = "") => html`<div class="seg" role="group">${options.map(([v, libelle]) => html`<button type="button" data-act="${act}" data-v="${v}" ${extra} aria-pressed="${String(v === valeur)}">${libelle}</button>`)}</div>`;
export function celluleStatut(p) {
  if (p.statut === "annule") return html`<span class="badge plain">${t("st.annule")}</span>`;
  if (p.statut === "brouillon") return html`<span class="badge plain">${t("st.brouillon")}</span>`;
  if (p.statut === "paye") return html`<span class="badge ok">${t("st.paye")}</span>`;
  if (p.type_piece === "facture" && p.en_retard) return html`<span class="badge late">${t("st.retard")}</span>`;
  if (p.statut === "partiel") return html`<span class="badge warn">${t("st.partiel")}</span>`;
  if (p.statut === "accepte") return html`<span class="badge ok">${t("st.accepte")}</span>`;
  if (p.statut === "refuse") return html`<span class="badge late">${t("st.refuse")}</span>`;
  return html`<span class="badge info">${p.type_piece === "devis" ? t("st.envoye") : t("st.a_encaisser")}</span>`;
}
export async function telecharger(blob, nom) {
  if (await livrerFichier(blob, nom)) return;
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: nom });
  document.body.append(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
}
/** PDF : onglet du navigateur sur le web ; feuille de partage du téléphone en application (un « blob: » ne s'ouvre pas dans une fenêtre de l'application). */
export async function ouvrirBlob(blob, nom = "document.pdf") {
  if (await livrerFichier(blob, nom)) return;
  const u = URL.createObjectURL(blob); window.open(u, "_blank", "noopener"); setTimeout(() => URL.revokeObjectURL(u), 60000);
}
export async function ouvrirPdf(piece) { const r = await api.brut(`/pieces/${piece.id}/pdf`); await ouvrirBlob(await r.blob(), `${piece.numero || `piece-${piece.id}`}.pdf`.replace(/[\\/]/g, "-")); }
/** Lien wa.me : le message est écrit dans WhatsApp de l'utilisateur. Sans numéro exploitable, WhatsApp laisse choisir le contact. */
export function whatsapp(telephone, texte) {
  const n = e164(telephone, S.ent?.pays) || "";
  return `https://wa.me/${n}?text=${encodeURIComponent(texte)}`;
}
