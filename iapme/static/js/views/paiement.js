// Paiement d'un abonnement : choix du moyen (disponibles / « pas encore disponible »), numéro à débiter, attente de validation sur le téléphone, retour du prestataire.
import { $, S, UserError, actions, api, estApp, formulaires, html, modal, money, ouvrirExterne, run, saisies, t, toast, donnees } from "../core.js";
import { fermerNavigateur } from "../native.js";
import { rafraichirSession, rafraichirVue } from "../main.js";

const INTERVALLE_MS = 3000, DUREE_MAX_MS = 5 * 60 * 1000;
const chiffres = (s) => String(s || "").replace(/\D/g, "");
const nomMoyen = (code, repli) => { const c = `pay.${code}`; const v = t(c); return v === c ? repli || code : v; };

/** Ouvre le choix du moyen de paiement pour `plan` (offres = réponse de GET /billing). */
export function ouvrirPaiement({ offres, plan, cycle }) {
  const p = offres.plans.find((x) => x.code === plan), px = p.prix[cycle];
  const moyens = offres.fournisseurs, indispo = offres.indisponibles || [];
  if (!moyens.length) return toast(t("abo.aucun_moyen"), "err");
  const methodes = (f) => f.methodes.map((x) => t(`pay.m_${x}`)).join(" · ");
  const m = modal({ title: t("abo.payer_titre", { p: p.nom }), body: html`<form id="f-pay" class="stack" data-form="pay" novalidate>
    <input type="hidden" name="plan" value="${plan}"><input type="hidden" name="cycle" value="${cycle}">
    <p><b class="num">${money(px.local, px.devise_locale)}</b> <span class="muted">/ ${t(cycle === "annuel" ? "abo.an" : "abo.mois")}${px.devise_locale !== "EUR" ? ` · ≈ ${money(px.eur, "EUR")}` : ""}</span></p>
    <div class="moyens" role="radiogroup" aria-label="${t("abo.moyen")}">${moyens.map((f, i) => html`<label class="moyen"><input type="radio" name="fournisseur" value="${f.code}" data-champs="${f.champs.join(" ")}" data-input="pay-moyen" ${i === 0 ? "checked" : ""}>
      <span><b>${nomMoyen(f.code, f.nom)}</b><small>${methodes(f)}${f.devise !== px.devise_locale ? ` · ${t("abo.debit_en", { d: f.devise })}` : ""}</small></span></label>`)}</div>
    <label class="field" data-champ="telephone" hidden><span>${t("abo.tel")}</span><input name="telephone" type="tel" inputmode="tel" autocomplete="tel" placeholder="6 70 00 00 00" value="${S.ent?.telephone || ""}"><small>${t("abo.tel_aide")}</small></label>
    ${indispo.length ? html`<div class="moyens a-venir"><p class="muted" id="pay-bientot">${t("abo.indispo_titre")}</p><ul aria-labelledby="pay-bientot">${indispo.map((f) => html`<li class="moyen indispo" aria-disabled="true"><b>${nomMoyen(f.code, f.nom)}</b><span class="badge plain">${t("abo.pas_dispo")}</span></li>`)}</ul></div>` : ""}
    <small class="muted">${t("abo.securise")}</small></form>`,
  actionsHtml: html`<button class="btn" data-act="fermer">${t("commun.annuler")}</button><button class="btn primary" type="submit" form="f-pay">${t("abo.continuer")}</button>` });
  actions._pay = m;
  afficherChamps(m.el.querySelector("form"));
}

/** Montre le champ « téléphone » seulement si le moyen choisi le demande (MTN Mobile Money). */
function afficherChamps(form) {
  const choisi = form.querySelector('input[name="fournisseur"]:checked'), champs = (choisi?.dataset.champs || "").split(" ");
  const tel = form.querySelector('[data-champ="telephone"]');
  tel.hidden = !champs.includes("telephone");
}
saisies["pay-moyen"] = (el) => afficherChamps(el.closest("form"));

formulaires.pay = (f) => run(async () => {
  const d = donnees(f), choisi = f.querySelector('input[name="fournisseur"]:checked');
  if (!choisi) throw new UserError(t("abo.aucun_moyen"));
  const veutTel = (choisi.dataset.champs || "").split(" ").includes("telephone");
  if (veutTel && chiffres(d.telephone).length < 8) { f.elements.telephone.focus(); throw new UserError(t("abo.tel_requis")); }
  const r = await api.post("/billing/checkout", { plan: d.plan, cycle: d.cycle, fournisseur: choisi.value, ...(veutTel ? { telephone: d.telephone } : {}), ...(estApp() ? { app: true } : {}) });
  actions._pay?.close();
  if (r.attente) return suivrePaiement(r.reference, { mode: "telephone", numero: d.telephone, montant: money(r.montant, r.devise) });
  if (estApp()) {                                          // application : page de paiement dans le navigateur du système, retour par lien profond ou par sondage
    await ouvrirExterne(r.url);
    return suivrePaiement(r.reference, { mode: "navigateur" });
  }
  location.href = r.url;                                    // web : page de paiement du prestataire (retour automatique ensuite)
}, { btn: document.querySelector('[form="f-pay"]') });

/** Fenêtre d'attente : interroge le serveur jusqu'à confirmation, échec ou expiration. Appelée aussi au retour d'un lien profond. */
let courant = null;                                           // paiement dont la fenêtre d'attente est ouverte
export function suivrePaiement(reference, { mode = "navigateur", numero = "", montant = "" } = {}) {
  const texte = mode === "telephone" ? t("abo.attente_tel", { m: montant, n: numero }) : t("abo.attente_nav");
  const m = modal({ title: t(mode === "telephone" ? "abo.attente_tel_titre" : "abo.attente_titre"), body: html`<div class="attente"><span class="spin" aria-hidden="true"></span><p id="att-txt" role="status" aria-live="polite">${texte}</p></div>`,
    actionsHtml: html`<button class="btn" data-act="fermer">${t("abo.fermer_attente")}</button><button class="btn primary" data-act="pay-verifier">${t("abo.verifier")}</button>` });
  const fin = Date.now() + DUREE_MAX_MS;
  let arret = false, enCours = false;
  const lire = async () => {
    if (arret || enCours) return;
    enCours = true;
    try {
      const r = await api.get(`/billing/paiements/${encodeURIComponent(reference)}`);
      if (r.statut === "reussi") { arret = true; m.close(); await rafraichirSession(); rafraichirVue(); toast(t("abo.active")); }
      else if (r.statut === "echoue" || r.statut === "annule") { arret = true; m.close(); toast(t("abo.echec"), "err"); }
      else if (Date.now() > fin) { arret = true; const z = $("#att-txt", m.el); if (z) z.textContent = t("abo.attente_fin"); m.el.querySelector(".spin")?.remove(); }
    } catch { /* coupure réseau : on réessaie au prochain tour */ } finally { enCours = false; }
  };
  const minuteur = setInterval(() => { if (!m.el.isConnected || arret) { clearInterval(minuteur); arret = true; return; } lire(); }, INTERVALLE_MS);
  m.el._verifier = lire;
  courant = { reference, m };
  lire();
}
actions["pay-verifier"] = (el) => el.closest(".modale")?._verifier?.();

/** Retour de la page de paiement vers l'application (lien profond iapme://paiement) : on referme le navigateur et on relit l'état auprès du serveur. */
export async function retourPaiement({ etat, ref }) {
  await fermerNavigateur();
  if (!location.hash.startsWith("#/reglages")) { location.hash = "#/reglages/abonnement"; await new Promise((ok) => setTimeout(ok, 450)); }      // la navigation referme les fenêtres ouvertes : on attend qu'elle soit finie
  if (etat === "annule") { courant?.m.close(); return toast(t("abo.annule")); }
  if (courant && (!ref || ref === courant.reference) && courant.m.el.isConnected) return courant.m.el._verifier?.();
  if (ref) suivrePaiement(ref, { mode: "navigateur" });
}
