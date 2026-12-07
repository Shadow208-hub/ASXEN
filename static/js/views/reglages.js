// Réglages : entreprise, équipe, abonnement & paiements, utilisation (quotas et tokens IA évités).
import { $, S, actions, api, bus, can, confirmer, dateCourte, dateLongue, donnees, drawer, esc, formulaires, html, ico, joursRestants, modal, money, mount, nettoyer, nomPays, num, quand, run, saisies, squelettes, store, t, toast, vide, ApiError, UserError } from "../core.js";
import { champMdp, exigerMdp } from "../mdp_ui.js";
import { ouvrirPaiement } from "./paiement.js";
import { blocSecurite } from "./securite.js";
import { getLang, LANGUES } from "../i18n.js";
import { actualiserCoque, rafraichirSession, rafraichirVue } from "../main.js";

const ONGLETS = ["entreprise", "modules", "abonnement", "equipe", "usage", "activite"];
let onglet = "entreprise", zone = null;
let cycle = "mensuel";

export default {
  titre: () => t("nav.reglages"),
  actions: () => html``,
  async monter(el, params) {
    zone = el;
    onglet = ONGLETS.includes(params[0]) ? params[0] : "entreprise";
    mount(el, html`<div class="onglets" role="tablist">${ONGLETS.filter((o) => (o !== "equipe" && o !== "activite") || can("owner", "admin")).map((o) => html`<button role="tab" data-act="onglet" data-o="${o}" aria-selected="${String(o === onglet)}">${t(`reg.${o}`)}</button>`)}</div><div id="onglet"></div>`);
    await dessiner();
  },
};
actions.onglet = (el) => { onglet = el.dataset.o; history.replaceState(null, "", `#/reglages/${onglet}`); zone.querySelectorAll("[role=tab]").forEach((b) => b.setAttribute("aria-selected", String(b === el))); dessiner(); };
async function dessiner() {
  const z = $("#onglet", zone);
  mount(z, squelettes(4));
  try { await { entreprise, modules, abonnement, equipe, usage, activite }[onglet](z); } catch (e) { mount(z, vide(t("err.chargement"), e.message)); }
}

/* ================================================================== entreprise */
async function entreprise(z) {
  const e = await api.get("/entreprise"), admin = can("owner", "admin");
  const pays = (S.meta?.pays || []).map((p) => ({ code: p.code, nom: nomPays(p.code) })).sort((a, b) => a.nom.localeCompare(b.nom, getLang()));
  const devises = S.meta?.devises?.map((d) => d.code) || [e.devise];
  const zones = (typeof Intl.supportedValuesOf === "function" ? Intl.supportedValuesOf("timeZone") : [e.fuseau]);
  const f = (nom, label, val, extra = "") => html`<label class="field"><span>${label}</span><input name="${nom}" value="${val ?? ""}" ${extra}></label>`;
  mount(z, html`<form class="stack l" data-form="entreprise" style="max-width:720px"><fieldset class="stack l" style="border:0;padding:0;margin:0" ${admin ? "" : "disabled"}>
    <section class="stack"><h2 style="font-size:17px">${t("reg.identite")}</h2>
      ${f("nom", t("auth.entreprise"), e.nom, "required minlength=2")}
      ${f("telephone", t("clients.f_telephone"), e.telephone, "type=tel")}
      ${f("adresse", t("clients.f_adresse"), e.adresse)}
      <div class="grid3">${f("ville", t("clients.f_ville"), e.ville)}${f("code_postal", t("reg.code_postal"), e.code_postal)}${f("numero_fiscal", t("reg.numero_fiscal"), e.numero_fiscal)}</div>
      ${f("site_web", t("reg.site"), e.site_web)}</section>
    <section class="stack"><h2 style="font-size:17px">${t("reg.region")}</h2>
      <div class="grid2"><label class="field"><span>${t("auth.pays")}</span><select name="pays">${pays.map((p) => html`<option value="${p.code}" ${p.code === e.pays ? "selected" : ""}>${p.nom}</option>`)}</select></label>
        <label class="field"><span>${t("reg.devise_gestion")}</span><select name="devise">${devises.map((c) => html`<option ${c === e.devise ? "selected" : ""}>${c}</option>`)}</select><small>${t("reg.devise_aide")}</small></label></div>
      <div class="grid2"><label class="field"><span>${t("auth.langue")}</span><select name="langue">${Object.entries(LANGUES).map(([c, n]) => html`<option value="${c}" ${c === e.langue ? "selected" : ""}>${n}</option>`)}</select></label>
        <label class="field"><span>${t("reg.fuseau")}</span><select name="fuseau">${zones.map((z2) => html`<option ${z2 === e.fuseau ? "selected" : ""}>${z2}</option>`)}</select></label></div></section>
    <section class="stack"><h2 style="font-size:17px">${t("reg.facturation")}</h2>
      <div class="grid3">${f("tva_defaut", t("reg.tva_defaut"), e.tva_defaut, 'inputmode="decimal"')}${f("delai_paiement_jours", t("reg.delai"), e.delai_paiement_jours, 'type="number" min="0" max="365"')}<span></span></div>
      <div class="grid3">${f("prefixe_facture", t("reg.prefixe_facture"), e.prefixe_facture, "maxlength=10")}${f("prefixe_devis", t("reg.prefixe_devis"), e.prefixe_devis, "maxlength=10")}${f("prefixe_avoir", t("reg.prefixe_avoir"), e.prefixe_avoir, "maxlength=10")}</div>
      <label class="field"><span>${t("reg.coordonnees")}</span><textarea name="coordonnees_paiement" rows="3" placeholder="${t("reg.coordonnees_ph")}">${e.coordonnees_paiement || ""}</textarea></label>
      <label class="field"><span>${t("reg.mentions")}</span><textarea name="mentions" rows="2">${e.mentions || ""}</textarea></label>
      <label class="check"><input type="checkbox" name="stock_negatif" ${e.stock_negatif ? "checked" : ""}>${t("reg.stock_negatif")}</label>
      <label class="check"><input type="checkbox" name="relances_auto" ${e.relances_auto ? "checked" : ""}>${t("reg.relances_auto")}</label></section>
    </fieldset>
    ${admin ? html`<div><button class="btn primary" type="submit">${t("commun.enregistrer")}</button></div>` : html`<p class="muted">${t("reg.lecture_seule")}</p>`}</form>
    <section class="stack" style="max-width:720px;margin-top:40px"><h2 style="font-size:17px">${t("reg.mon_compte")}</h2>
      <p class="muted">${S.user.prenom} ${S.user.nom} · ${S.user.email} · ${t(`role.${S.user.role}`)}</p>
      <h3 style="font-size:15px;margin-top:6px">${t("sec.titre")}</h3><div id="securite"></div>
      ${admin ? html`<div class="row wrap"><button class="btn" data-act="demo-reg">${t("reg.charger_demo")}</button></div>` : ""}</section>`);
  blocSecurite($("#securite", z));
}
formulaires.entreprise = (f) => run(async () => {
  const d = nettoyer(donnees(f)), ancienne = S.ent.langue;
  const corps = { ...d, tva_defaut: Number(String(d.tva_defaut ?? "0").replace(",", ".")), delai_paiement_jours: parseInt(d.delai_paiement_jours || "0", 10), stock_negatif: f.elements.stock_negatif.checked, relances_auto: f.elements.relances_auto.checked };
  await api.patch("/entreprise", corps);
  await rafraichirSession();
  toast(t("commun.enregistre"));
  if (d.langue !== ancienne) { store.set("langue", d.langue); location.reload(); }
}, { btn: f.querySelector("[type=submit]") });
actions["demo-reg"] = (el) => run(async () => { await api.post("/entreprise/demo"); toast(t("home.demo_ok")); }, { btn: el });

/* ================================================================== abonnement & paiements */
async function abonnement(z) {
  const o = await api.get("/billing"), h = await api.get("/billing/historique").catch(() => []), proprio = can("owner");
  const fin = o.statut === "actif" ? o.plan_fin : o.statut === "essai" ? o.essai_fin : null;
  const nomPlan = (c) => o.plans.find((p) => p.code === c)?.nom || c;
  mount(z, html`
    <section class="row between wrap" style="margin-bottom:20px"><div><h2 style="font-size:20px">${t("abo.plan_actuel", { p: nomPlan(o.plan) })}</h2>
      <p class="muted">${o.statut === "essai" ? t("abo.essai", { n: joursRestants(o.essai_fin) }) : o.statut === "actif" ? t("abo.actif_jusqua", { d: dateLongue(fin) }) : o.statut === "expire" ? t("abo.expire") : t("abo.gratuit")}</p></div>
      <div class="seg" role="group"><button data-act="abo-cycle" data-v="mensuel" aria-pressed="${String(cycle === "mensuel")}">${t("abo.mensuel")}</button><button data-act="abo-cycle" data-v="annuel" aria-pressed="${String(cycle === "annuel")}">${t("abo.annuel")}</button></div></section>
    <div class="plans">${o.plans.map((p) => planCarte(p, o, proprio))}</div>
    <p class="muted" style="margin-top:16px">${ico("globe", "s")} ${t("abo.mondial", { b: o.devise_base })}</p>
    ${h.length ? html`<section class="bloc" style="margin-top:34px"><h2>${t("abo.historique")}</h2>${h.map((x) => html`<div class="enc"><span class="grow"><b>${nomPlan(x.plan)}</b> · ${t(`abo.${x.cycle}`)} <span class="muted">· ${x.fournisseur}</span><br><small class="faint">${dateCourte(x.date)}</small></span><span class="num">${money(x.montant, x.devise)}</span><span class="badge ${x.statut === "reussi" ? "ok" : x.statut === "echoue" ? "late" : "warn"}">${t(`abo.st_${x.statut}`)}</span></div>`)}</section>` : ""}`);
  z._offres = o;
}
function planCarte(p, o, proprio) {
  const px = p.prix[cycle], L = p.limites, actuel = p.code === o.plan && o.statut === "actif";
  const gratuit = Number(px.eur) === 0, lim = (v, s) => (v === null ? t("abo.illimite") : num(v, 0)) + (s ? ` ${s}` : "");
  const sous = !gratuit && px.devise_locale !== "EUR" ? html`<small class="muted num">≈ ${money(px.eur, "EUR")} / ${t(cycle === "annuel" ? "abo.an" : "abo.mois")}</small>` : "";
  return html`<article class="plan ${actuel ? "actuel" : ""}"><h3>${p.nom}</h3>
    <div><span class="prix num">${gratuit ? money(0, px.devise_locale) : money(px.local, px.devise_locale)}</span> <span class="muted">${gratuit ? "" : `/ ${t(cycle === "annuel" ? "abo.an" : "abo.mois")}`}</span><br>${sous}</div>
    ${!gratuit && Number(px.coef_ppp) < 1 ? html`<span class="badge ok plain">${t("abo.ppp", { n: Math.round((1 - Number(px.coef_ppp)) * 100) })}</span>` : ""}
    <ul><li>${t("abo.l_utilisateurs", { n: lim(L.utilisateurs) })}</li><li>${t("abo.l_produits", { n: lim(L.produits) })}</li><li>${t("abo.l_pieces", { n: lim(L.pieces_mois) })}</li><li>${t("abo.l_ocr", { n: lim(L.ocr_pages_mois) })}</li>
      <li>${L.ia_appels_mois ? t("abo.l_ia", { n: lim(L.ia_appels_mois) }) : t("abo.l_ia_non")}</li>${L.relances_auto ? html`<li>${t("abo.l_relances")}</li>` : ""}${!L.pdf_marque ? html`<li>${t("abo.l_pdf")}</li>` : ""}</ul>
    ${gratuit ? html`<button class="btn" disabled>${p.code === o.plan && o.statut !== "essai" ? t("abo.plan_courant") : t("abo.inclus")}</button>`
      : proprio ? html`<button class="btn ${actuel ? "" : "primary"}" data-act="abo-choisir" data-plan="${p.code}">${actuel ? t("abo.prolonger") : t("abo.choisir")}</button>` : html`<small class="muted">${t("abo.proprio_seul")}</small>`}</article>`;
}
actions["abo-cycle"] = (el) => { cycle = el.dataset.v; dessiner(); };
actions["abo-choisir"] = (el) => ouvrirPaiement({ offres: $("#onglet", zone)._offres, plan: el.dataset.plan, cycle });

/* ================================================================== équipe */
let membres = [];
async function equipe(z) {
  membres = await api.get("/entreprise/equipe");
  mount(z, html`<div class="row between" style="margin-bottom:12px"><p class="muted">${t("reg.equipe_aide")}</p><button class="btn primary" data-act="membre-nouveau">${ico("plus", "s")}${t("reg.ajouter_membre")}</button></div>
    <div class="liste">${membres.map((u) => html`<button class="ligne" style="grid-template-columns:minmax(0,1fr) auto auto" data-act="membre" data-id="${u.id}"><span><span class="titre">${[u.prenom, u.nom].filter(Boolean).join(" ")}</span><span class="sous">${u.email}</span></span><span class="badge info plain">${t(`role.${u.role}`)}${u.totp_actif ? " · 2FA" : ""}</span>${u.is_active ? "" : html`<span class="badge late">${t("reg.inactif")}</span>`}</button>`)}</div>`);
}
actions["membre-nouveau"] = () => formMembre();
actions.membre = (el) => formMembre(membres.find((m) => m.id === +el.dataset.id));
let M = null;
function formMembre(u) {
  const roles = ["admin", "manager", "employee"];
  M = { u, d: drawer({ title: u ? [u.prenom, u.nom].join(" ") : t("reg.ajouter_membre"), body: html`<form id="f-membre" class="stack" data-form="membre">
    <div class="grid2"><label class="field"><span>${t("auth.nom")} *</span><input name="nom" required value="${u?.nom || ""}" ${u ? "" : "autofocus"}></label><label class="field"><span>${t("auth.prenom")}</span><input name="prenom" value="${u?.prenom || ""}"></label></div>
    <label class="field"><span>${t("auth.email")} *</span><input name="email" type="email" required value="${u?.email || ""}" ${u ? "disabled" : ""}></label>
    <label class="field"><span>${t("reg.role")}</span><select name="role" ${u?.role === "owner" ? "disabled" : ""}>${(u?.role === "owner" ? ["owner"] : roles).map((r) => html`<option value="${r}" ${r === (u?.role || "employee") ? "selected" : ""}>${t(`role.${r}`)}</option>`)}</select><small>${t(`role.${u?.role || "employee"}_d`)}</small></label>
    ${champMdp({ libelle: u ? t("reg.nouveau_mdp") : t("auth.mdp"), requis: !u, placeholder: u ? t("reg.laisser_vide") : "" })}
    ${u && u.role !== "owner" ? html`<label class="check"><input type="checkbox" name="is_active" ${u.is_active ? "checked" : ""}>${t("reg.actif")}</label>` : ""}
    ${u?.totp_actif && u.id !== S.user.id && (S.user.role === "owner" || !["owner", "admin"].includes(u.role)) ? html`<div><button type="button" class="btn" data-act="membre-2fa" data-id="${u.id}">${t("sec.reinit_2fa")}</button></div>` : ""}</form>`,
  foot: html`<button class="btn primary" type="submit" form="f-membre">${t("commun.enregistrer")}</button>` }) };
}
actions["membre-2fa"] = async (el) => {
  if (!(await confirmer(t("sec.reinit_2fa_confirmer"), { danger: true, ok: t("sec.reinit_2fa") }))) return;
  run(async () => { await api.post(`/entreprise/equipe/${el.dataset.id}/reinitialiser-2fa`); M.d.close(); toast(t("sec.reinit_2fa_ok")); dessiner(); }, { btn: el });
};
formulaires.membre = (f) => run(async () => {
  if (f.elements.mot_de_passe.value) exigerMdp(f);
  const d = nettoyer(donnees(f));
  if (M.u) { const c = { nom: d.nom, prenom: d.prenom || "", mot_de_passe: d.mot_de_passe || undefined }; if (f.elements.role && !f.elements.role.disabled) c.role = d.role; if (f.elements.is_active) c.is_active = f.elements.is_active.checked; await api.patch(`/entreprise/equipe/${M.u.id}`, c); }
  else await api.post("/entreprise/equipe", { nom: d.nom, prenom: d.prenom || "", email: d.email, role: d.role, mot_de_passe: d.mot_de_passe });
  M.d.close(); toast(t("commun.enregistre")); dessiner();
}, { btn: document.querySelector('[form="f-membre"]') });

/* ================================================================== utilisation */
async function usage(z) {
  const u = await api.get("/entreprise/usage"), ia = u.ia;
  const total = ia.documents_ocr, part = total ? Math.round((ia.documents_sans_ia / total) * 100) : 0;
  const quota = (cle, label) => { const v = u.utilise[cle], l = u.limites[cle]; if (l === 0 && v === 0) return ""; const pc = l ? Math.min(100, (v / l) * 100) : 0; return html`<div class="quota ${l && v >= l ? "plein" : ""}"><div class="row between"><span>${label}</span><b class="num">${num(v, 0)} / ${l === null ? "∞" : num(l, 0)}</b></div><div class="jauge"><i style="width:${l === null ? 4 : Math.max(2, pc)}%"></i></div></div>`; };
  mount(z, html`<div class="cols" style="grid-template-columns:minmax(0,1fr) minmax(0,1fr)">
    <section class="bloc"><h2>${t("usage.quotas")}<small>${u.periode}</small></h2><div class="stack" style="margin-top:16px">${quota("utilisateurs", t("usage.utilisateurs"))}${quota("produits", t("usage.produits"))}${quota("clients", t("usage.clients"))}${quota("pieces_mois", t("usage.pieces"))}${quota("ocr_pages_mois", t("usage.ocr"))}${quota("ia_appels_mois", t("usage.ia"))}</div></section>
    <section class="bloc"><h2>${t("usage.economies")}</h2><div class="stack" style="margin-top:16px">
      <div class="kpi" style="padding:0"><span class="lbl">${t("usage.tokens_evites")}</span><span class="val num">≈ ${num(ia.tokens_evites_estimes, 0)}</span></div>
      <p class="muted">${total ? t("usage.docs_sans_ia", { a: ia.documents_sans_ia, b: total, p: part }) : t("usage.aucun_doc")}</p>
      <p class="muted">${t("usage.assistant", { l: ia.questions_locales, c: ia.cache_hits, a: ia.appels })}</p>
      ${ia.appels ? html`<p class="muted num">${t("usage.tokens_utilises", { i: num(ia.tokens_entree, 0), o: num(ia.tokens_sortie, 0) })}</p>` : ""}</div></section></div>`);
}

/* ================================================================== modules sectoriels */
async function modules(z) {
  const c = await api.get("/modules"), admin = can("owner", "admin");
  const actifs = c.actifs.length;
  mount(z, html`<div class="stack l" style="max-width:720px">
    <section class="stack"><h2 style="font-size:17px">${t("mod.secteur_titre")}</h2>
      <label class="field"><span>${t("mod.secteur")}</span><select data-change="mod-secteur" ${admin ? "" : "disabled"}><option value="" ${c.secteur ? "" : "selected"}>—</option>${c.secteurs.map((k) => html`<option value="${k}" ${k === c.secteur ? "selected" : ""}>${t(`mod.secteur_${k}`)}</option>`)}</select><small>${t("mod.secteur_aide")}</small></label></section>
    <section class="stack"><h2 style="font-size:17px">${t("mod.titre")}<small class="muted" style="font-weight:500;margin-left:10px">${c.limite == null ? t("mod.illimite") : t("mod.quota", { a: actifs, n: c.limite })}</small></h2>
      <p class="muted">${t("mod.aide")}</p>
      <div class="liste">${c.modules.map((m) => html`<div class="ligne module">
        <span class="a-nom"><span class="titre">${t(`mod.${m.code}`)} ${m.recommande ? html`<span class="badge info plain">${t("mod.recommande")}</span>` : ""}</span><span class="sous">${t(`mod.${m.code}_desc`)}</span></span>
        ${!m.disponible ? html`<span class="badge plain">${t("mod.bientot")}</span>`
          : admin ? html`<label class="interrupteur"><input type="checkbox" data-change="mod-bascule" data-code="${m.code}" ${m.actif ? "checked" : ""} aria-label="${t(`mod.${m.code}`)}"><span aria-hidden="true"></span></label>`
          : html`<span class="badge ${m.actif ? "ok" : "plain"}">${m.actif ? t("mod.actif") : t("mod.inactif")}</span>`}</div>`)}</div>
      <p class="muted">${t("mod.donnees_conservees")}</p></section></div>`);
}
saisies["mod-bascule"] = (el) => run(async () => {
  try { await (el.checked ? api.put(`/modules/${el.dataset.code}`) : api.del(`/modules/${el.dataset.code}`)); }
  catch (e) { el.checked = !el.checked; throw e; }
  toast(t(el.checked ? "mod.active_ok" : "mod.desactive_ok"));
  await actualiserCoque();
});
saisies["mod-secteur"] = (el) => run(async () => {
  if (!el.value) return;
  const r = await api.put("/modules/secteur", { secteur: el.value, activer_recommande: true });
  toast(r.active ? t("mod.active_ok") : t("commun.enregistre"));
  await actualiserCoque();
});

/* ================================================================== activité (journal d'audit) */
async function activite(z) {
  const lignes = await api.get("/entreprise/journal");
  const action = (a) => { const k = `jour.${a}`; const v = t(k); return v === k ? a : v; };
  mount(z, html`<div style="max-width:760px"><p class="muted" style="margin-bottom:10px">${t("jour.aide")}</p>${lignes.length ? lignes.map((j) => html`<div class="enc"><span class="grow"><b>${action(j.action)}</b>${j.detail ? html` <span class="muted">· ${j.detail}</span>` : ""}<br><small class="faint">${j.utilisateur || "—"}</small></span><small class="faint num">${quand(j.date)}</small></div>`) : vide(t("jour.vide"), "")}</div>`);
}
