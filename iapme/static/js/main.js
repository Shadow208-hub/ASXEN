// Point d'entrée : session, coque (rail / barre d'onglets), routeur par hash, bandeaux d'état.
import { $, S, actions, api, bus, can, definirJeton, drawer, effacerJeton, esc, estApp, fermerDernier, fermerTout, lireJeton, html, ico, joursRestants, mount, moduleActif, nomPays, peut, run, store, t, toast, initiales, modal, dateCourte, money } from "./core.js";
import { getLang, setLang } from "./i18n.js";
import { enAttente, effacerRejets, rejetees, synchroniser } from "./offline.js";
import { ecranAcces } from "./views/auth.js";
import { ouvrirPalette } from "./views/palette.js";
import { ouvrirAssistant } from "./views/assistant.js";

import { analyserLien, ecouter, initHabillage, lienDeLancement, nettoyerCache, quitter } from "./native.js";
import { armerVerrou, estVerrouille } from "./verrou.js";
const VUES = {
  accueil: () => import("./views/accueil.js"), ventes: () => import("./views/ventes.js"), caisse: () => import("./views/caisse.js"),
  stock: () => import("./views/stock.js"), agriculture: () => import("./views/agriculture.js"), clients: () => import("./views/clients.js"), depenses: () => import("./views/depenses.js"), reglages: () => import("./views/reglages.js"),
};
const NAV_BASE = [["accueil", "home"], ["ventes", "receipt"], ["caisse", "caisse"], ["stock", "box"], ["clients", "users"], ["depenses", "wallet"]];
/** Entrées de navigation : le noyau, puis un écran par module sectoriel actif (et permis au rôle). */
const navigation = () => [...NAV_BASE, ...(moduleActif("agriculture") && peut("agriculture.lire") ? [["agriculture", "leaf"]] : [])];
const appliquerSession = (me) => Object.assign(S, { user: me.utilisateur, ent: me.entreprise, plan: me.plan, statut: me.statut_plan, limites: me.limites, modules: me.modules || [], perms: me.permissions || [] });
let vueCourante = null;
let jeton = 0;

/* ------------------------------------------------------------------ session */
export async function ouvrirSession(token) {
  definirJeton(token);
  let me;
  try { me = await api.get("/auth/me"); store.set("session", me); }
  catch (e) { me = e.status === 0 ? store.get("session") : null; if (!me) throw e; }     // hors ligne : on reprend la dernière session connue (la caisse doit s'ouvrir sans réseau)
  appliquerSession(me);
  await setLang(me.entreprise.langue);
  await chargerMeta();
  demarrerCoque();
}
async function chargerMeta() {
  try { S.meta = await api.get("/meta", { pays: S.ent.pays, devise: S.ent.devise }); store.set("meta", { pays: S.meta.pays, devises: S.meta.devises }); }
  catch { S.meta = store.get("meta") || { pays: [], devises: [{ code: S.ent.devise, decimales: 2 }] }; }      // hors ligne : dernier référentiel connu
}
export async function rafraichirSession() {
  const me = await api.get("/auth/me");
  store.set("session", me);
  appliquerSession(me);
  majBandeaux();
  return me;
}
export function deconnecter() {
  vueCourante?.detruire?.();
  vueCourante = null;
  fermerTout();
  effacerJeton(); store.del("session");
  Object.assign(S, { token: null, user: null, ent: null, plan: "gratuit", statut: "gratuit", limites: {}, modules: [], perms: [] });
  history.replaceState(null, "", location.pathname);
  ecranAcces($("#app"));
}
bus.on("session-expiree", () => { if (S.token) { toast(t("auth.session_expiree"), "err"); deconnecter(); } });
actions.deconnexion = () => deconnecter();

/* ------------------------------------------------------------------ coque */
function demarrerCoque() {
  dessinerCoque();
  majBandeaux();
  navigue();
  synchroniser();
  traiterRetourPaiement();
  armerVerrou();
  if (lienEnAttente) { traiterLien(lienEnAttente); lienEnAttente = null; }
}
/** Après l'activation d'un module : relit la session et redessine le menu (la vue courante est rechargée). */
export async function actualiserCoque() {
  await rafraichirSession();
  dessinerCoque();
  majBandeaux();
  navigue();
}
function dessinerCoque() {
  const libelles = { accueil: t("nav.accueil"), ventes: t("nav.ventes"), caisse: t("nav.caisse"), stock: t("nav.stock"), clients: t("nav.clients"), depenses: t("nav.depenses"), agriculture: t("nav.agriculture") };
  mount($("#app"), html`
    <div class="app">
      <aside class="rail">
        <a class="logo" href="#/accueil" aria-label="IAPME"><span class="mark"><i></i><i></i><i></i></span>iapme</a>
        <nav class="nav" aria-label="${t("nav.principale")}">
          ${navigation().map(([k, i]) => html`<a href="#/${k}" data-nav="${k}">${ico(i)}<span>${libelles[k]}</span></a>`)}
        </nav>
        <div class="bas">
          <nav class="nav">
            <button data-act="assistant">${ico("spark")}<span>${t("nav.assistant")}</span></button>
            <a href="#/reglages" data-nav="reglages">${ico("sliders")}<span>${t("nav.reglages")}</span></a>
          </nav>
          <div class="who"><span class="grow"><b>${S.user.prenom || S.user.nom}</b>${S.ent.nom}</span>
            <button class="btn icon sm ghost" data-act="deconnexion" aria-label="${t("auth.deconnexion")}" title="${t("auth.deconnexion")}">${ico("logout")}</button></div>
        </div>
      </aside>
      <div class="main">
        <header class="top">
          <h1 id="titre"></h1>
          <div class="row" id="top-actions"></div>
          <button class="cherche" data-act="palette" aria-label="${t("pal.ouvrir")}">${ico("search", "s")}<span>${t("pal.placeholder_court")}</span><kbd>Ctrl K</kbd></button>
        </header>
        <div id="bandeaux"></div>
        <main class="page" id="page" tabindex="-1"></main>
      </div>
      <nav class="tabbar" aria-label="${t("nav.principale")}">
        <a href="#/accueil" data-nav="accueil">${ico("home")}<span>${t("nav.accueil")}</span></a>
        <a href="#/ventes" data-nav="ventes">${ico("receipt")}<span>${t("nav.ventes")}</span></a>
        <a href="#/caisse" data-nav="caisse" class="centre-caisse"><span class="pastille">${ico("caisse")}</span><span>${t("nav.caisse")}</span></a>
        <a href="#/stock" data-nav="stock">${ico("box")}<span>${t("nav.stock")}</span></a>
        <button data-act="plus-menu">${ico("more")}<span>${t("nav.plus")}</span></button>
      </nav>
    </div>`);
}

actions.palette = () => ouvrirPalette();
actions.assistant = () => ouvrirAssistant();
actions["plus-menu"] = () => {
  const d = drawer({ title: t("nav.plus"), body: html`<div class="stack s">
    ${[["clients", "users", t("nav.clients")], ["depenses", "wallet", t("nav.depenses")], ...(moduleActif("agriculture") && peut("agriculture.lire") ? [["agriculture", "leaf", t("nav.agriculture")]] : []), ["reglages", "sliders", t("nav.reglages")]].map(([k, i, l]) => html`<a class="btn block" style="justify-content:flex-start" href="#/${k}" data-act="fermer">${ico(i)}${l}</a>`)}
    <button class="btn block" style="justify-content:flex-start" data-act="assistant-depuis-menu">${ico("spark")}${t("nav.assistant")}</button>
    <button class="btn block danger" style="justify-content:flex-start" data-act="deconnexion">${ico("logout")}${t("auth.deconnexion")}</button></div>`, foot: "" });
  d.el.classList.add("menu");
};
actions["assistant-depuis-menu"] = (el) => { actions.fermer(el); ouvrirAssistant(); };
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k" && S.token) { e.preventDefault(); ouvrirPalette(); }
});

/* ------------------------------------------------------------------ routeur */
function route() {
  const [, vue = "accueil", ...reste] = location.hash.split("?")[0].split("/");
  return { vue: VUES[vue] ? vue : "accueil", params: reste };
}
async function navigue() {
  if (!S.token) return;
  const { vue, params } = route();
  const moi = ++jeton;
  vueCourante?.detruire?.();
  fermerTout();
  document.querySelectorAll("[data-nav]").forEach((a) => (a.dataset.nav === vue ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));
  const page = $("#page");
  mount(page, html`<div class="liste">${Array.from({ length: 6 }, () => html`<div class="squelette"></div>`)}</div>`);
  try {
    const mod = (await VUES[vue]()).default;
    if (moi !== jeton) return;
    vueCourante = mod;
    $("#titre").textContent = mod.titre();
    document.title = `${mod.titre()} · IAPME`;
    mount($("#top-actions"), mod.actions?.() || "");
    mount(page, "");
    await mod.monter(page, params);
    if (moi === jeton) window.scrollTo(0, 0);
  } catch (e) {
    if (moi === jeton) mount(page, html`<div class="vide"><h3>${t("err.chargement")}</h3><p>${e.message}</p><button class="btn" data-act="recharger">${t("commun.reessayer")}</button></div>`);
  }
}
actions.recharger = () => navigue();
addEventListener("hashchange", navigue);
export const rafraichirVue = () => navigue();

/* ------------------------------------------------------------------ bandeaux : essai, abonnement, réseau, file hors ligne */
export function majBandeaux() {
  const zone = $("#bandeaux");
  if (!zone) return;
  const n = enAttente().length, rej = rejetees().length, parts = [];
  if (!navigator.onLine) parts.push(html`<div class="bandeau hors">${ico("wifioff")}<span>${t("bandeau.hors_ligne")}${n ? ` ${t("bandeau.en_attente", { n })}` : ""}</span></div>`);
  else if (n) parts.push(html`<div class="bandeau hors">${ico("upload")}<span>${t("bandeau.synchro", { n })}</span><button class="btn sm" data-act="synchro">${t("bandeau.envoyer")}</button></div>`);
  if (rej) parts.push(html`<div class="bandeau">${ico("alert")}<span>${t("bandeau.rejets", { n: rej })}</span><button class="btn sm" data-act="voir-rejets">${t("bandeau.voir")}</button></div>`);
  if (S.statut === "essai") parts.push(html`<div class="bandeau">${ico("bolt")}<span>${t("bandeau.essai", { n: joursRestants(S.ent.essai_fin) })}</span><a class="btn sm" href="#/reglages/abonnement">${t("bandeau.choisir_plan")}</a></div>`);
  else if (S.statut === "expire") parts.push(html`<div class="bandeau">${ico("alert")}<span>${t("bandeau.expire")}</span><a class="btn sm" href="#/reglages/abonnement">${t("bandeau.renouveler")}</a></div>`);
  mount(zone, html`${parts}`);
}
bus.on("file", majBandeaux);
bus.on("reseau", majBandeaux);
actions.synchro = (el) => run(async () => { const n = await synchroniser(); if (n) toast(t("bandeau.synchro_ok", { n })); rafraichirVue(); }, { btn: el });
actions["voir-rejets"] = () => {
  const m = modal({ title: t("bandeau.rejets_titre"), body: html`<div class="stack s">${rejetees().map((r) => html`<div><b>${r.raison}</b><div class="muted">${dateCourte(r.vente.date_emission || r.le)} · ${r.vente.lignes.length} ${t("caisse.articles_court")}</div></div>`)}</div>`,
    actionsHtml: html`<button class="btn primary" data-r="1">${t("bandeau.effacer")}</button>` });
  m.el.addEventListener("click", (e) => { if (e.target.closest("[data-r]")) { effacerRejets(); m.close(); majBandeaux(); } });
};

/* ------------------------------------------------------------------ retour de paiement (?paiement=ok&ref=…) */
async function traiterRetourPaiement() {
  const p = new URLSearchParams(location.search);
  const etat = p.get("paiement"), ref = p.get("ref");
  if (!etat) return;
  history.replaceState(null, "", location.pathname + location.hash);
  if (etat === "annule") return toast(t("abo.annule"));
  location.hash = "#/reglages/abonnement";
  if (etat === "ok" && ref) {
    for (let i = 0; i < 6; i++) {                                       // la confirmation du prestataire peut arriver quelques secondes après la redirection
      try { const r = await api.get(`/billing/paiements/${ref}`); if (r.statut === "reussi") { await rafraichirSession(); rafraichirVue(); return toast(t("abo.active")); } if (r.statut === "echoue") break; } catch { /* réessai */ }
      await new Promise((ok) => setTimeout(ok, 1800));
    }
    return toast(t("abo.attente"));
  }
  toast(etat === "attente" ? t("abo.attente") : t("abo.echec"), etat === "attente" ? "" : "err");
}

/* ------------------------------------------------------------------ application mobile (Capacitor) */
const traiterLien = (l) => import("./views/paiement.js").then((m) => m.retourPaiement(l));        // le module de paiement n'est chargé qu'à la demande
let lienEnAttente = null;                                 // lien profond reçu avant l'ouverture de la session (application relancée par la page de paiement)
async function initNatif() {
  if (!estApp()) return;
  initHabillage(matchMedia("(prefers-color-scheme: dark)").matches);
  nettoyerCache();
  ecouter("appUrlOpen", ({ url }) => { const l = analyserLien(url); if (!l) return; if (S.user) traiterLien(l); else lienEnAttente = l; });
  ecouter("backButton", () => {                           // Android : ferme d'abord les fenêtres, puis remonte, puis quitte
    if (estVerrouille()) return;
    if (fermerDernier()) return;
    if (S.user && !/^#?\/?(accueil)?$/.test(location.hash)) { if (history.length > 1) history.back(); else location.hash = "#/accueil"; return; }
    quitter();
  });
  lienEnAttente = analyserLien(await lienDeLancement());
}

/* ------------------------------------------------------------------ démarrage */
async function init() {
  await initNatif();
  const langue = ["fr", "en", "es", "pt"].includes(navigator.language?.slice(0, 2)) ? navigator.language.slice(0, 2) : "en";
  await setLang(store.get("langue", langue));
  const token = await lireJeton();
  if (token) {
    try { await ouvrirSession(token); return; } catch (e) { if (e.status !== 0) { effacerJeton(); store.del("session"); } else { toast(t("err.reseau"), "err"); } S.token = null; }
  }
  ecranAcces($("#app"));
}
if ("serviceWorker" in navigator && location.protocol.startsWith("http") && !estApp()) addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => {}));      // en application, les fichiers sont déjà embarqués
init();
