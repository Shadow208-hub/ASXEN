// Module Agriculture : exploitations → parcelles → cultures par saison, opérations (intrants tirés du stock), récoltes par lot, bilan et traçabilité.
import { $, S, UserError, actions, api, bus, combo, confirmer, dateCourte, donnees, drawer, esc, formulaires, html, ico, iso, modal, money, moduleActif, mount, nettoyer, nombreSaisi, num, peut, run, saisies, seg, squelettes, t, toast, vide } from "../core.js";

const ONGLETS = ["apercu", "cultures", "parcelles"];
const STATUTS = ["planifiee", "en_cours", "recoltee", "abandonnee"];
const OPERATIONS = ["semis", "fertilisation", "traitement", "irrigation", "desherbage", "main_oeuvre", "entretien", "autre"];
const STYLE = { planifiee: "plain", en_cours: "info", recoltee: "ok", abandonnee: "late" };
const ecrire = () => peut("agriculture.ecrire");

let zone = null, onglet = "apercu", actif = false;
let saison = "";              // filtre de saison de l'aperçu ("" = toutes)
let filtreCultures = "actives";
let saisons = [], exploitations = [], parcelles = [];

const badge = (s) => html`<span class="badge ${STYLE[s] || "plain"}">${t(`agri.st_${s}`)}</span>`;
const unite = (v, u) => `${num(v, 3)}${u ? ` ${u}` : ""}`;

export default {
  titre: () => t("nav.agriculture"),
  actions: () => html``,
  async monter(el, params) {
    zone = el; actif = true;
    if (!moduleActif("agriculture")) {
      return mount(el, vide(t("agri.inactif_titre"), t("agri.inactif_texte"), peut("modules.gerer") ? html`<a class="btn primary" href="#/reglages/modules">${t("mod.activer")}</a>` : ""));
    }
    onglet = ONGLETS.includes(params[0]) ? params[0] : "apercu";
    mount(el, squelettes(4));
    try { await charger(); } catch (e) { return mount(el, vide(t("err.chargement"), e.message)); }
    if (!exploitations.length) return accueil();
    await montrerCorps();
  },
  detruire() { actif = false; },
};
async function montrerCorps() {
  mount(zone, html`<div class="onglets" role="tablist">${ONGLETS.map((o) => html`<button role="tab" data-act="agri-onglet" data-o="${o}" aria-selected="${String(o === onglet)}">${t(`agri.onglet_${o}`)}</button>`)}</div><div id="agri-corps"></div>`);
  await dessiner();
}
async function charger() {
  [saisons, exploitations, parcelles] = await Promise.all([api.get("/agriculture/saisons"), api.get("/agriculture/exploitations"), api.get("/agriculture/parcelles")].map((p) => p.then((r) => r.items)));
}
actions["agri-onglet"] = (el) => {
  onglet = el.dataset.o;
  history.replaceState(null, "", `#/agriculture/${onglet}`);
  zone.querySelectorAll("[role=tab]").forEach((b) => b.setAttribute("aria-selected", String(b === el)));
  dessiner();
};
async function dessiner() {
  const c = $("#agri-corps", zone);
  if (!c) return;
  mount($("#top-actions"), ecrire() ? html`<button class="btn primary" data-act="culture-nouvelle">${ico("plus")}<span>${t("agri.nouvelle_culture")}</span></button>` : html``);
  mount(c, squelettes(4));
  try { await { apercu, cultures, parcelles: ecranParcelles }[onglet](c); } catch (e) { mount(c, vide(t("err.chargement"), e.message)); }
}
async function rafraichir() {
  if (!actif || !zone?.isConnected) return;
  await charger();
  if (!exploitations.length) return accueil();
  if (!$("#agri-corps", zone)) return montrerCorps();
  dessiner();
}
bus.on("agri-maj", rafraichir);

/* ================================================================== première utilisation */
function accueil() {
  mount($("#top-actions"), html``);
  mount(zone, html`<div class="vide"><h3>${t("agri.vide_titre")}</h3><p>${t("agri.vide_texte")}</p>
    ${ecrire() ? html`<form class="stack" data-form="exploitation-rapide" style="width:min(380px,100%);text-align:left"><label class="field"><span>${t("agri.f_exploitation")} *</span><input name="nom" required maxlength="150" placeholder="${t("agri.f_exploitation_ph")}" autofocus></label>
      <label class="field"><span>${t("agri.f_localisation")}</span><input name="localisation" maxlength="255"></label>
      <button class="btn primary" type="submit">${t("agri.creer_exploitation")}</button></form>` : ""}</div>`);
}
formulaires["exploitation-rapide"] = (f) => run(async () => { await api.post("/agriculture/exploitations", nettoyer(donnees(f))); toast(t("commun.enregistre")); bus.emit("agri-maj"); }, { btn: f.querySelector("[type=submit]") });

/* ================================================================== aperçu */
async function apercu(c) {
  const a = await api.get("/agriculture/apercu", { saison_id: saison });
  const max = Math.max(0, ...a.classement.map((x) => x.rendement_ha || 0));
  mount(c, html`
    <div class="outils"><label class="row"><span class="muted">${t("agri.saison")}</span><select data-change="agri-saison" style="width:auto"><option value="">${t("agri.toutes_saisons")}</option>${saisons.map((s) => html`<option value="${s.id}" ${String(s.id) === String(saison) ? "selected" : ""}>${s.nom}</option>`)}</select></label>
      ${ecrire() ? html`<button class="btn sm" data-act="saison-nouvelle">${ico("plus", "s")}${t("agri.nouvelle_saison")}</button>` : ""}</div>
    <div class="kpis">
      <div class="kpi"><span class="lbl">${t("agri.parcelles")}</span><span class="val num">${num(a.parcelles, 0)}</span><span class="sub">${num(a.superficie_ha, 2)} ha</span></div>
      <div class="kpi"><span class="lbl">${t("agri.en_cours")}</span><span class="val num">${num(a.cultures_en_cours, 0)}</span><span class="sub">${num(a.superficie_en_culture_ha, 2)} ha</span></div>
      <div class="kpi"><span class="lbl">${t("agri.cout_total")}</span><span class="val num ${money(a.cout_total).length > 11 ? "l" : ""}">${money(a.cout_total)}</span></div>
      <div class="kpi"><span class="lbl">${t("agri.production")}</span><span class="val num">${num(a.production_nette, 1)}</span></div></div>
    <div class="cols">
      <section class="bloc"><h2>${t("agri.classement")}<small>${t("agri.par_ha")}</small></h2>
        ${a.classement.length ? html`<div class="rang">${a.classement.map((x) => html`<div class="r"><span><b>${x.parcelle}</b> <span class="muted">· ${x.exploitation || ""}</span></span>
          <span class="num"><b>${x.rendement_ha != null ? num(x.rendement_ha, 2) : "—"}</b>${x.cout_ha != null ? html` <small class="faint">${money(x.cout_ha)}/ha</small>` : ""}</span>
          <div class="jauge"><i style="width:${max > 0 && x.rendement_ha ? Math.round((x.rendement_ha / max) * 100) : 0}%"></i></div></div>`)}</div>` : html`<p class="muted" style="padding:14px 0">${t("agri.classement_vide")}</p>`}</section>
      <section class="bloc"><h2>${t("agri.tracabilite")}</h2>
        <form class="row" data-form="lot" style="margin:12px 0"><input name="lot" placeholder="LOT-2026-0001" aria-label="${t("agri.lot")}" required style="flex:1"><button class="btn" type="submit">${t("agri.tracer")}</button></form>
        <div id="lot-resultat" class="muted">${t("agri.tracabilite_aide")}</div></section></div>`);
}
saisies["agri-saison"] = (el) => { saison = el.value; dessiner(); };
formulaires.lot = (f) => run(async () => {
  const lot = donnees(f).lot.trim();
  const z = $("#lot-resultat");
  try {
    const r = await api.get(`/agriculture/lots/${encodeURIComponent(lot)}/tracabilite`);
    mount(z, html`<div class="stack s"><div><b class="num">${r.lot}</b> ${r.qualite ? html`<span class="badge plain info">${r.qualite}</span>` : ""}</div>
      <div class="muted">${r.culture.nom}${r.culture.variete ? ` (${r.culture.variete})` : ""} · ${r.parcelle?.nom || "—"}${r.exploitation ? ` · ${r.exploitation}` : ""}${r.saison ? ` · ${r.saison}` : ""}</div>
      <div class="num">${t("agri.recolte_le", { d: dateCourte(r.date_recolte) })} · <b>${unite(r.net, r.unite)}</b> ${r.perte > 0 ? html`<span class="faint">(${t("agri.perte_n", { n: num(r.perte, 3) })})</span>` : ""}</div>
      ${r.intrants.length ? html`<div><small class="faint">${t("agri.intrants")}</small>${r.intrants.map((i) => html`<div class="enc"><span class="grow">${i.produit}</span><span class="num">${num(i.quantite, 3)}</span></div>`)}</div>` : ""}
      ${r.operations.length ? html`<div><small class="faint">${t("agri.operations")}</small>${r.operations.map((o) => html`<div class="enc"><span class="grow">${t(`agri.op_${o.type_operation}`)}${o.description ? html` <span class="muted">· ${o.description}</span>` : ""}</span><small class="faint">${dateCourte(o.date)}</small></div>`)}</div>` : ""}</div>`);
  } catch (e) { mount(z, html`<span class="solde-du">${e.status === 404 ? t("agri.lot_inconnu") : e.message}</span>`); }
});

/* ================================================================== cultures */
async function cultures(c) {
  const r = await api.get("/agriculture/cultures", { statut: filtreCultures, saison_id: saison });
  mount(c, html`<div class="outils"><div>${seg("agri-filtre", [["actives", t("agri.en_cours")], ["", t("agri.toutes")], ["recoltee", t("agri.st_recoltee")]], filtreCultures)}</div></div>
    <div class="liste">${r.items.length ? html`<div class="ligne cultures tete" aria-hidden="true"><span>${t("agri.col_culture")}</span><span>${t("agri.col_parcelle")}</span><span class="right">${t("agri.col_cout")}</span><span class="right">${t("agri.col_recolte")}</span><span>${t("ventes.col_statut")}</span></div>
      ${r.items.map((x) => html`<button class="ligne cultures" data-act="culture" data-id="${x.id}">
        <span class="a-nom"><span class="titre">${x.nom}${x.variete ? ` · ${x.variete}` : ""}</span><span class="sous">${[x.saison, x.date_semis ? t("agri.seme_le", { d: dateCourte(x.date_semis) }) : ""].filter(Boolean).join(" · ")}</span></span>
        <span class="a-parc"><span class="titre">${x.parcelle || "—"}</span><span class="sous">${num(x.superficie_ha, 2)} ha</span></span>
        <span class="a-cout montant num">${x.cout_total > 0 ? money(x.cout_total) : "—"}</span>
        <span class="a-rec montant num">${x.recolte_nette > 0 ? num(x.recolte_nette, 2) : "—"}${x.rendement_ha ? html`<span class="sous">${num(x.rendement_ha, 2)} ${t("agri.par_ha")}</span>` : ""}</span>
        <span class="a-statut">${badge(x.statut)}</span></button>`)}` : vide(t("agri.aucune_culture"), t("agri.aucune_culture_texte"), ecrire() ? html`<button class="btn primary" data-act="culture-nouvelle">${t("agri.nouvelle_culture")}</button>` : "")}</div>`);
}
actions["agri-filtre"] = (el) => { filtreCultures = el.dataset.v; dessiner(); };
actions.culture = (el) => ouvrirCulture(+el.dataset.id);

/* ---- fiche culture ---- */
let K = null;
export async function ouvrirCulture(id) {
  K = { d: drawer({ title: t("agri.culture"), large: true, body: squelettes(4), foot: "" }), c: null };
  try { K.c = await api.get(`/agriculture/cultures/${id}`); } catch (e) { K.d.set(vide(t("err.chargement"), e.message)); return; }
  dessinerCulture();
}
function dessinerCulture() {
  const c = K.c, b = c.bilan, e = c.estimation, w = ecrire();
  K.d.title(`${c.nom}${c.variete ? ` · ${c.variete}` : ""}`);
  const stat = (lbl, val, sub) => html`<div class="kpi" style="padding:12px 0"><span class="lbl">${lbl}</span><span class="val l num" style="font-size:22px">${val}</span>${sub ? html`<span class="sub">${sub}</span>` : ""}</div>`;
  K.d.set(html`<div class="stack l">
    <div class="row between wrap"><span class="muted">${[c.exploitation, c.parcelle, `${num(c.superficie_ha, 2)} ha`, c.saison].filter(Boolean).join(" · ")}</span>
      ${w ? html`<select data-change="culture-statut" style="width:auto" aria-label="${t("ventes.col_statut")}">${STATUTS.map((s) => html`<option value="${s}" ${s === c.statut ? "selected" : ""}>${t(`agri.st_${s}`)}</option>`)}</select>` : badge(c.statut)}</div>
    <section class="bloc"><h2>${t("agri.bilan")}</h2>
      <div class="grid3" style="margin-top:8px">${stat(t("agri.cout_total"), money(b.cout_total), b.cout_autres > 0 ? t("agri.dont_intrants", { m: money(b.cout_intrants) }) : "")}
        ${stat(t("agri.recolte_nette"), num(b.recolte_nette, 2), b.taux_perte_pct != null ? t("agri.perte_pct", { n: num(b.taux_perte_pct, 1) }) : "")}
        ${stat(t("agri.rendement"), b.rendement_ha != null ? num(b.rendement_ha, 2) : "—", t("agri.par_ha"))}</div>
      ${b.cout_unitaire != null || b.cout_ha != null ? html`<p class="muted num">${[b.cout_unitaire != null ? t("agri.cout_unitaire", { m: money(b.cout_unitaire) }) : "", b.cout_ha != null ? t("agri.cout_ha", { m: money(b.cout_ha) }) : ""].filter(Boolean).join(" · ")}</p>` : ""}
      ${e && c.statut !== "recoltee" ? html`<p class="astuce">${ico("bolt", "s")}<span>${t("agri.estimation", { n: num(e.production_estimee, 1), r: num(e.rendement_ha, 2) })} <small class="faint">${e.source === "historique" ? t("agri.estim_hist", { n: e.nb_references }) : t("agri.estim_prevu")}</small></span></p>` : ""}</section>
    <section class="bloc"><h2>${t("agri.operations")}${w ? html`<small><button class="btn sm" data-act="operation-nouvelle">${ico("plus", "s")}${t("agri.ajouter")}</button></small>` : ""}</h2>
      ${c.operations.length ? c.operations.map((o) => html`<div class="enc"><span class="grow"><b>${t(`agri.op_${o.type_operation}`)}</b>${o.description ? html` <span class="muted">· ${o.description}</span>` : ""}
        ${o.produit ? html`<br><small class="faint">${o.produit} × ${num(o.quantite, 3)}</small>` : ""}</span><span class="num">${o.cout > 0 ? money(o.cout) : ""}</span><small class="faint">${dateCourte(o.date)}</small>
        ${w ? html`<button class="btn icon sm ghost" data-act="operation-suppr" data-id="${o.id}" aria-label="${t("commun.supprimer")}">${ico("x", "s")}</button>` : ""}</div>`) : html`<p class="muted" style="padding:10px 0">${t("agri.aucune_operation")}</p>`}</section>
    <section class="bloc"><h2>${t("agri.recoltes")}${w ? html`<small><button class="btn sm" data-act="recolte-nouvelle">${ico("plus", "s")}${t("agri.ajouter")}</button></small>` : ""}</h2>
      ${c.recoltes.length ? c.recoltes.map((r) => html`<div class="enc"><span class="grow"><b class="num">${r.lot}</b> ${r.stocke ? html`<span class="badge ok plain">${t("agri.en_stock")}</span>` : ""}<br><small class="faint">${unite(r.net, r.unite)}${r.perte > 0 ? ` · ${t("agri.perte_n", { n: num(r.perte, 3) })}` : ""}${r.qualite ? ` · ${r.qualite}` : ""}</small></span><small class="faint">${dateCourte(r.date)}</small>
        ${w ? html`<button class="btn icon sm ghost" data-act="recolte-suppr" data-id="${r.id}" aria-label="${t("commun.supprimer")}">${ico("x", "s")}</button>` : ""}</div>`) : html`<p class="muted" style="padding:10px 0">${t("agri.aucune_recolte")}</p>`}</section></div>`,
  w ? html`<button class="btn" data-act="culture-modifier">${t("commun.modifier")}</button>` : "");
}
const majCulture = (c) => { K.c = c; dessinerCulture(); bus.emit("agri-maj"); };
saisies["culture-statut"] = (el) => run(async () => majCulture(await api.patch(`/agriculture/cultures/${K.c.id}`, { statut: el.value })));
actions["culture-modifier"] = () => { const c = K.c; K.d.close(); formCulture(c); };

/* ---- opération ---- */
actions["operation-nouvelle"] = () => {
  const m = modal({ title: t("agri.nouvelle_operation"), body: html`<form id="f-operation" class="stack" data-form="operation">
    <div class="grid2 garde"><label class="field"><span>${t("agri.f_type")}</span><select name="type_operation">${OPERATIONS.map((o) => html`<option value="${o}">${t(`agri.op_${o}`)}</option>`)}</select></label>
      <label class="field"><span>${t("compo.date")}</span><input type="date" name="date_operation" value="${iso()}"></label></div>
    <label class="field"><span>${t("agri.f_description")}</span><input name="description" maxlength="255"></label>
    <label class="field"><span>${t("agri.f_intrant")}</span><input id="op-produit" placeholder="${t("agri.f_intrant_ph")}" autocomplete="off"><small>${t("agri.f_intrant_aide")}</small></label>
    <div class="grid2 garde"><label class="field"><span>${t("stock.quantite")}</span><input name="quantite" inputmode="decimal" placeholder="0"></label>
      <label class="field"><span>${t("agri.f_autres_couts")}</span><input name="cout_autres" inputmode="decimal" placeholder="0"></label></div></form>`,
  actionsHtml: html`<button class="btn" data-act="fermer">${t("commun.annuler")}</button><button class="btn primary" type="submit" form="f-operation">${t("commun.enregistrer")}</button>` });
  K.op = { m, produit: null };
  const champ = $("#op-produit", m.el);
  combo(champ, {
    chercher: (q) => (q.length < 1 ? [] : api.get("/produits", { q, limite: 8 }).then((r) => r.items.filter((p) => p.suivi_stock && p.type_produit !== "service"))),
    afficher: (p) => `<span>${esc(p.nom)}</span><span class="muted num">${esc(num(p.stock, 3))}${p.unite ? ` ${esc(p.unite)}` : ""}</span>`,
    choisir: (p, input) => { K.op.produit = p; input.value = p.nom; },
  });
  champ.addEventListener("input", () => { if (K.op.produit && champ.value.trim() !== K.op.produit.nom) K.op.produit = null; });
};
formulaires.operation = (f) => run(async () => {
  const d = donnees(f), qte = nombreSaisi(d.quantite);
  if (K.op.produit && qte <= 0) throw new UserError(t("agri.qte_requise"));
  const corps = { type_operation: d.type_operation, date_operation: d.date_operation || undefined, description: d.description || undefined, cout_autres: nombreSaisi(d.cout_autres) };
  if (K.op.produit) Object.assign(corps, { produit_id: K.op.produit.id, quantite: qte });
  const c = await api.post(`/agriculture/cultures/${K.c.id}/operations`, corps);
  K.op.m.close(); majCulture(c); toast(t("commun.enregistre")); bus.emit("donnees-maj");
}, { btn: document.querySelector('[form="f-operation"]') });
actions["operation-suppr"] = async (el) => {
  if (!(await confirmer(t("agri.operation_suppr"), { danger: true }))) return;
  run(async () => { await api.del(`/agriculture/operations/${el.dataset.id}`); majCulture(await api.get(`/agriculture/cultures/${K.c.id}`)); bus.emit("donnees-maj"); toast(t("commun.supprime")); }, { btn: el });
};

/* ---- récolte ---- */
actions["recolte-nouvelle"] = () => {
  const c = K.c;
  const m = modal({ title: t("agri.nouvelle_recolte"), body: html`<form id="f-recolte" class="stack" data-form="recolte">
    <div class="grid2 garde"><label class="field"><span>${t("agri.f_quantite")} *</span><input name="quantite" inputmode="decimal" required autofocus placeholder="0"></label>
      <label class="field"><span>${t("agri.f_perte")}</span><input name="perte" inputmode="decimal" placeholder="0"></label></div>
    <div class="grid3 garde"><label class="field"><span>${t("compo.date")}</span><input type="date" name="date_recolte" value="${iso()}"></label>
      <label class="field"><span>${t("stock.f_unite")}</span><input name="unite" maxlength="30" placeholder="kg"></label>
      <label class="field"><span>${t("agri.f_qualite")}</span><input name="qualite" maxlength="60"></label></div>
    ${c.produit_id ? html`<label class="check"><input type="checkbox" name="stocker" checked>${t("agri.stocker", { p: c.produit || "" })}</label>` : html`<small class="faint">${t("agri.pas_de_produit")}</small>`}
    <label class="check"><input type="checkbox" name="cloturer">${t("agri.cloturer")}</label></form>`,
  actionsHtml: html`<button class="btn" data-act="fermer">${t("commun.annuler")}</button><button class="btn primary" type="submit" form="f-recolte">${t("commun.enregistrer")}</button>` });
  K.rec = m;
};
formulaires.recolte = (f) => run(async () => {
  const d = donnees(f);
  const corps = { quantite: nombreSaisi(d.quantite), perte: nombreSaisi(d.perte), date_recolte: d.date_recolte || undefined, unite: d.unite || undefined, qualite: d.qualite || undefined, stocker: !!f.elements.stocker?.checked, cloturer: f.elements.cloturer.checked };
  const c = await api.post(`/agriculture/cultures/${K.c.id}/recoltes`, corps);
  K.rec.close(); majCulture(c); toast(t("agri.recolte_ok", { l: c.recoltes[0]?.lot || "" })); bus.emit("donnees-maj");
}, { btn: document.querySelector('[form="f-recolte"]') });
actions["recolte-suppr"] = async (el) => {
  if (!(await confirmer(t("agri.recolte_suppr"), { danger: true }))) return;
  run(async () => { await api.del(`/agriculture/recoltes/${el.dataset.id}`); majCulture(await api.get(`/agriculture/cultures/${K.c.id}`)); bus.emit("donnees-maj"); toast(t("commun.supprime")); }, { btn: el });
};

/* ---- création / modification d'une culture ---- */
let FC = null;
actions["culture-nouvelle"] = () => formCulture();
function formCulture(c) {
  if (!parcelles.length) { toast(t("agri.creer_parcelle_d_abord"), "err"); location.hash = "#/agriculture/parcelles"; return; }
  FC = { c, produit: c?.produit_id ? { id: c.produit_id, nom: c.produit } : null, d: null };
  FC.d = drawer({ title: c ? t("agri.modifier_culture") : t("agri.nouvelle_culture"), body: html`<form id="f-culture" class="stack" data-form="culture">
    <label class="field"><span>${t("agri.f_nom")} *</span><input name="nom" required maxlength="120" value="${c?.nom || ""}" placeholder="${t("agri.f_nom_ph")}" ${c ? "" : "autofocus"}></label>
    <div class="grid2 garde"><label class="field"><span>${t("agri.f_variete")}</span><input name="variete" maxlength="120" value="${c?.variete || ""}"></label>
      <label class="field"><span>${t("agri.saison")}</span><select name="saison_id"><option value="">—</option>${saisons.map((s) => html`<option value="${s.id}" ${s.id === (c?.saison_id ?? (saison ? +saison : null)) ? "selected" : ""}>${s.nom}</option>`)}</select></label></div>
    <label class="field"><span>${t("agri.col_parcelle")} *</span><select name="parcelle_id" ${c ? "disabled" : ""}>${parcelles.map((p) => html`<option value="${p.id}" ${p.id === c?.parcelle_id ? "selected" : ""}>${p.nom} · ${num(p.superficie_ha, 2)} ha</option>`)}</select></label>
    <div class="grid2 garde"><label class="field"><span>${t("agri.f_superficie")}</span><input name="superficie_ha" inputmode="decimal" value="${c ? c.superficie_ha : ""}" placeholder="${t("agri.f_superficie_ph")}"></label>
      <label class="field"><span>${t("agri.f_rendement_prevu")}</span><input name="rendement_prevu_ha" inputmode="decimal" value="${c?.rendement_prevu_ha || ""}" placeholder="0"></label></div>
    <div class="grid2 garde"><label class="field"><span>${t("agri.f_semis")}</span><input type="date" name="date_semis" value="${c?.date_semis || ""}"></label>
      <label class="field"><span>${t("agri.f_recolte_prevue")}</span><input type="date" name="date_recolte_prevue" value="${c?.date_recolte_prevue || ""}"></label></div>
    <label class="field"><span>${t("agri.f_produit")}</span><input id="culture-produit" value="${c?.produit || ""}" placeholder="${t("agri.f_produit_ph")}" autocomplete="off"><small>${t("agri.f_produit_aide")}</small></label>
    <label class="field"><span>${t("compo.notes")}</span><textarea name="notes" rows="2">${c?.notes || ""}</textarea></label></form>`,
  foot: html`<button class="btn primary" type="submit" form="f-culture">${t("commun.enregistrer")}</button>` });
  const champ = $("#culture-produit", FC.d.el);
  combo(champ, {
    chercher: (q) => api.get("/produits", { q, limite: 8 }).then((r) => r.items.filter((p) => p.type_produit !== "service")),
    afficher: (p) => `<span>${esc(p.nom)}</span><span class="muted">${esc(p.unite || "")}</span>`,
    choisir: (p, input) => { FC.produit = p; input.value = p.nom; },
  });
  champ.addEventListener("input", () => { if (FC.produit && champ.value.trim() !== FC.produit.nom) FC.produit = null; });
}
formulaires.culture = (f) => run(async () => {
  const d = nettoyer(donnees(f)), nb = (v) => (v === null || v === undefined ? undefined : nombreSaisi(v));
  const corps = { nom: d.nom, variete: d.variete, saison_id: d.saison_id ? +d.saison_id : undefined, superficie_ha: nb(d.superficie_ha), rendement_prevu_ha: nb(d.rendement_prevu_ha), date_semis: d.date_semis || undefined,
    date_recolte_prevue: d.date_recolte_prevue || undefined, produit_id: FC.produit?.id, notes: d.notes };
  let c;
  if (FC.c) c = await api.patch(`/agriculture/cultures/${FC.c.id}`, corps);
  else c = await api.post("/agriculture/cultures", { ...corps, parcelle_id: +d.parcelle_id });
  FC.d.close(); toast(t("commun.enregistre")); bus.emit("agri-maj"); ouvrirCulture(c.id);
}, { btn: document.querySelector('[form="f-culture"]') });

/* ================================================================== exploitations et parcelles */
function ecranParcelles(c) {
  mount(c, html`<div class="row wrap" style="margin-bottom:14px">${ecrire() ? html`<button class="btn sm" data-act="exploitation-nouvelle">${ico("plus", "s")}${t("agri.nouvelle_exploitation")}</button><button class="btn sm primary" data-act="parcelle-nouvelle">${ico("plus", "s")}${t("agri.nouvelle_parcelle")}</button>` : ""}</div>
    ${exploitations.map((e) => {
      const ps = parcelles.filter((p) => p.exploitation_id === e.id);
      return html`<section class="bloc" style="margin-bottom:24px"><h2>${ecrire() ? html`<button class="btn ghost sm" style="padding:0;font-size:inherit;font-weight:inherit" data-act="exploitation" data-id="${e.id}">${e.nom}</button>` : e.nom}<small>${e.localisation || ""}${ps.length ? ` · ${num(ps.reduce((s, p) => s + p.superficie_ha, 0), 2)} ha` : ""}</small></h2>
        ${ps.length ? html`<div class="liste">${ps.map((p) => html`<button class="ligne sites" data-act="parcelle" data-id="${p.id}" ${ecrire() ? "" : "disabled"}><span class="a-nom"><span class="titre">${p.nom}</span><span class="sous">${p.type_sol || ""}</span></span><span class="a-refs muted num">${num(p.superficie_ha, 2)} ha</span><span></span></button>`)}</div>`
        : html`<p class="muted" style="padding:10px 0">${t("agri.aucune_parcelle")}</p>`}</section>`;
    })}`);
}
let FE = null, FP = null;
actions["exploitation-nouvelle"] = () => formExploitation();
actions.exploitation = (el) => formExploitation(exploitations.find((e) => e.id === +el.dataset.id));
function formExploitation(e) {
  FE = { e, d: drawer({ title: e?.nom || t("agri.nouvelle_exploitation"), body: html`<form id="f-expl" class="stack" data-form="exploitation">
    <label class="field"><span>${t("agri.f_exploitation")} *</span><input name="nom" required maxlength="150" value="${e?.nom || ""}" ${e ? "" : "autofocus"}></label>
    <label class="field"><span>${t("agri.f_localisation")}</span><input name="localisation" maxlength="255" value="${e?.localisation || ""}"></label>
    <label class="field"><span>${t("compo.notes")}</span><textarea name="notes" rows="2">${e?.notes || ""}</textarea></label></form>`,
  foot: html`${e ? html`<button class="btn danger" data-act="exploitation-suppr">${t("commun.supprimer")}</button>` : ""}<button class="btn primary" type="submit" form="f-expl">${t("commun.enregistrer")}</button>` }) };
}
formulaires.exploitation = (f) => run(async () => {
  const corps = nettoyer(donnees(f));
  if (FE.e) await api.patch(`/agriculture/exploitations/${FE.e.id}`, corps); else await api.post("/agriculture/exploitations", corps);
  FE.d.close(); toast(t("commun.enregistre")); bus.emit("agri-maj");
}, { btn: document.querySelector('[form="f-expl"]') });
actions["exploitation-suppr"] = async (el) => { if (await confirmer(t("agri.exploitation_suppr"), { danger: true })) run(async () => { await api.del(`/agriculture/exploitations/${FE.e.id}`); FE.d.close(); toast(t("commun.supprime")); bus.emit("agri-maj"); }, { btn: el }); };

actions["parcelle-nouvelle"] = () => formParcelle();
actions.parcelle = (el) => formParcelle(parcelles.find((p) => p.id === +el.dataset.id));
function formParcelle(p) {
  FP = { p, d: drawer({ title: p?.nom || t("agri.nouvelle_parcelle"), body: html`<form id="f-parcelle" class="stack" data-form="parcelle">
    <label class="field"><span>${t("agri.f_nom_parcelle")} *</span><input name="nom" required maxlength="150" value="${p?.nom || ""}" ${p ? "" : "autofocus"}></label>
    <label class="field"><span>${t("agri.f_exploitation")}</span><select name="exploitation_id" ${p ? "disabled" : ""}>${exploitations.map((e) => html`<option value="${e.id}" ${e.id === p?.exploitation_id ? "selected" : ""}>${e.nom}</option>`)}</select></label>
    <div class="grid2 garde"><label class="field"><span>${t("agri.f_superficie")}</span><input name="superficie_ha" inputmode="decimal" value="${p ? p.superficie_ha : ""}" placeholder="0"></label>
      <label class="field"><span>${t("agri.f_sol")}</span><input name="type_sol" maxlength="80" value="${p?.type_sol || ""}"></label></div>
    <label class="field"><span>${t("compo.notes")}</span><textarea name="notes" rows="2">${p?.notes || ""}</textarea></label></form>`,
  foot: html`${p ? html`<button class="btn danger" data-act="parcelle-suppr">${t("commun.supprimer")}</button>` : ""}<button class="btn primary" type="submit" form="f-parcelle">${t("commun.enregistrer")}</button>` }) };
}
formulaires.parcelle = (f) => run(async () => {
  const d = nettoyer(donnees(f)), corps = { nom: d.nom, superficie_ha: nombreSaisi(d.superficie_ha), type_sol: d.type_sol, notes: d.notes };
  if (FP.p) await api.patch(`/agriculture/parcelles/${FP.p.id}`, corps); else await api.post("/agriculture/parcelles", { ...corps, exploitation_id: +d.exploitation_id });
  FP.d.close(); toast(t("commun.enregistre")); bus.emit("agri-maj");
}, { btn: document.querySelector('[form="f-parcelle"]') });
actions["parcelle-suppr"] = async (el) => { if (await confirmer(t("agri.parcelle_suppr"), { danger: true })) run(async () => { await api.del(`/agriculture/parcelles/${FP.p.id}`); FP.d.close(); toast(t("commun.supprime")); bus.emit("agri-maj"); }, { btn: el }); };

/* ---- saison ---- */
let SM = null;
actions["saison-nouvelle"] = () => {
  const an = new Date().getFullYear();
  const m = modal({ title: t("agri.nouvelle_saison"), body: html`<form id="f-saison" class="stack" data-form="saison"><label class="field"><span>${t("agri.f_nom_saison")} *</span><input name="nom" required maxlength="100" value="${an}" autofocus></label>
    <div class="grid2 garde"><label class="field"><span>${t("agri.f_debut")}</span><input type="date" name="date_debut" value="${an}-01-01" required></label><label class="field"><span>${t("agri.f_fin")}</span><input type="date" name="date_fin" value="${an}-12-31"></label></div></form>`,
  actionsHtml: html`<button class="btn" data-act="fermer">${t("commun.annuler")}</button><button class="btn primary" type="submit" form="f-saison">${t("commun.enregistrer")}</button>` });
  SM = m;
};
formulaires.saison = (f) => run(async () => {
  const d = nettoyer(donnees(f));
  const s = await api.post("/agriculture/saisons", { nom: d.nom, date_debut: d.date_debut, date_fin: d.date_fin || undefined });
  SM.close(); saison = String(s.id); toast(t("commun.enregistre")); bus.emit("agri-maj");
}, { btn: document.querySelector('[form="f-saison"]') });
