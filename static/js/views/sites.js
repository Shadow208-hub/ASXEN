// Sites : entrepôts et établissements (noyau), transferts de stock entre entrepôts (module Commerce).
import { $, S, UserError, actions, api, bus, combo, confirmer, dateCourte, donnees, drawer, esc, formulaires, html, ico, modal, money, moduleActif, mount, nettoyer, nombreSaisi, num, peut, run, saisies, squelettes, t, toast, vide } from "../core.js";

let zone = null, entrepots = [], etabs = [];
const gerer = () => peut("sites.ecrire");
const transferable = () => moduleActif("commerce") && peut("stock.transferer");

/** Monte l'écran Entrepôts dans `el`. */
export async function montrerSites(el) {
  zone = el;
  mount(el, squelettes(4));
  try {
    [entrepots, etabs] = await Promise.all([api.get("/entrepots").then((r) => r.items), api.get("/etablissements").then((r) => r.items)]);
    const transferts = moduleActif("commerce") && peut("commerce.lire") ? await api.get("/commerce/transferts").catch(() => []) : null;
    dessiner(transferts);
  } catch (e) { mount(el, vide(t("err.chargement"), e.message)); }
}
function dessiner(transferts) {
  const total = entrepots.reduce((s, e) => s + (e.valeur_stock || 0), 0);
  mount(zone, html`
    <section class="bloc"><h2>${t("ent.titre")}<small class="num">${t("ent.valeur_totale", { m: money(total) })}</small></h2>
      <div class="row wrap" style="margin:10px 0 4px">
        ${gerer() ? html`<button class="btn sm primary" data-act="entrepot-nouveau">${ico("plus", "s")}${t("ent.nouveau")}</button>` : ""}
        ${transferable() && entrepots.length > 1 ? html`<button class="btn sm" data-act="transfert-nouveau">${ico("swap", "s")}${t("ent.transferer")}</button>` : ""}</div>
      <div class="liste">${entrepots.map((e) => html`<button class="ligne sites" data-act="entrepot" data-id="${e.id}">
        <span class="a-nom"><span class="titre">${e.nom} ${e.principal ? html`<span class="badge info plain">${t("ent.principal")}</span>` : ""}</span><span class="sous">${[e.etablissement, e.adresse].filter(Boolean).join(" · ") || ""}</span></span>
        <span class="a-refs muted num">${e.nb_references != null ? t("ent.refs", { n: e.nb_references }) : ""}</span>
        <span class="a-val montant num">${money(e.valeur_stock)}<span class="sous">${t("ent.valeur")}</span></span></button>`)}</div>
      ${entrepots.length === 1 ? html`<p class="muted" style="margin-top:10px">${t("ent.astuce")}</p>` : ""}</section>
    <section class="bloc" style="margin-top:30px"><h2>${t("etab.titre")}</h2>
      ${gerer() ? html`<div style="margin:10px 0 4px"><button class="btn sm" data-act="etab-nouveau">${ico("plus", "s")}${t("etab.nouveau")}</button></div>` : ""}
      ${etabs.length ? html`<div class="liste">${etabs.map((e) => html`<button class="ligne sites" data-act="etab" data-id="${e.id}" ${gerer() ? "" : "disabled"}>
        <span class="a-nom"><span class="titre">${e.nom}</span><span class="sous">${[t(`etab.type_${e.type_etablissement}`), e.ville].filter(Boolean).join(" · ")}</span></span><span class="a-refs muted">${e.telephone || ""}</span><span></span></button>`)}</div>`
      : html`<p class="muted" style="padding:10px 0">${t("etab.vide")}</p>`}</section>
    ${transferts ? html`<section class="bloc" style="margin-top:30px"><h2>${t("trf.titre")}</h2>
      ${transferts.length ? transferts.slice(0, 12).map((x) => html`<div class="enc"><span class="grow"><b>${x.produit}</b> <span class="muted num">${num(x.quantite, 3)}${x.unite ? ` ${x.unite}` : ""}</span><br><small class="faint">${x.depuis} → ${x.vers}${x.note ? ` · ${x.note}` : ""}</small></span><small class="faint">${dateCourte(x.date)}</small></div>`)
      : html`<p class="muted" style="padding:10px 0">${t("trf.vide")}</p>`}</section>` : ""}`);
}
bus.on("donnees-maj", () => { if (zone?.isConnected && $("[data-act=entrepot-nouveau], .ligne.sites", zone)) montrerSites(zone); });

/* ================================================================== entrepôt */
let E = null;
actions["entrepot-nouveau"] = () => formEntrepot();
actions.entrepot = (el) => formEntrepot(entrepots.find((e) => e.id === +el.dataset.id));
function formEntrepot(e) {
  const edition = !!e, lecture = !gerer();
  E = { e, d: drawer({ title: e?.nom || t("ent.nouveau"), body: html`<form id="f-entrepot" class="stack" data-form="entrepot"><fieldset class="stack" style="border:0;padding:0;margin:0" ${lecture ? "disabled" : ""}>
    <label class="field"><span>${t("ent.f_nom")} *</span><input name="nom" required maxlength="150" value="${e?.nom || ""}" ${edition ? "" : "autofocus"}></label>
    <label class="field"><span>${t("ent.f_etablissement")}</span><select name="etablissement_id"><option value="">—</option>${etabs.map((x) => html`<option value="${x.id}" ${x.id === e?.etablissement_id ? "selected" : ""}>${x.nom}</option>`)}</select></label>
    <label class="field"><span>${t("clients.f_adresse")}</span><input name="adresse" maxlength="255" value="${e?.adresse || ""}"></label></fieldset></form>
    ${edition ? html`<section class="bloc" style="margin-top:26px"><h2>${t("ent.contenu")}</h2><div id="contenu-entrepot" class="muted">${t("commun.chargement")}</div></section>` : ""}`,
  foot: lecture ? "" : html`${edition && !e.principal ? html`<button class="btn danger" data-act="entrepot-suppr">${t("commun.supprimer")}</button>` : ""}<button class="btn primary" type="submit" form="f-entrepot">${t("commun.enregistrer")}</button>` }) };
  if (edition) contenu(e.id);
}
async function contenu(id) {
  try {
    const r = await api.get(`/entrepots/${id}/stock`);
    const z = $("#contenu-entrepot");
    if (!z) return;
    const pleins = r.items.filter((x) => x.quantite !== 0);
    mount(z, pleins.length ? html`${pleins.map((x) => html`<div class="enc"><span class="grow">${x.nom}</span><b class="num ${x.quantite <= 0 ? "solde-du" : ""}">${num(x.quantite, 3)}${x.unite ? ` ${x.unite}` : ""}</b></div>`)}` : html`<p>${t("ent.vide")}</p>`);
  } catch { /* le reste de la fiche reste utilisable */ }
}
formulaires.entrepot = (f) => run(async () => {
  const d = nettoyer(donnees(f)), corps = { nom: d.nom, etablissement_id: d.etablissement_id ? +d.etablissement_id : null, adresse: d.adresse };
  if (E.e) await api.patch(`/entrepots/${E.e.id}`, corps); else await api.post("/entrepots", corps);
  E.d.close(); toast(t("commun.enregistre")); bus.emit("donnees-maj");
}, { btn: document.querySelector('[form="f-entrepot"]') });
actions["entrepot-suppr"] = async (el) => { if (await confirmer(t("ent.suppr_confirm"), { danger: true })) run(async () => { await api.del(`/entrepots/${E.e.id}`); E.d.close(); toast(t("commun.supprime")); bus.emit("donnees-maj"); }, { btn: el }); };

/* ================================================================== établissement */
let B = null;
actions["etab-nouveau"] = () => formEtab();
actions.etab = (el) => formEtab(etabs.find((e) => e.id === +el.dataset.id));
function formEtab(e) {
  B = { e, d: drawer({ title: e?.nom || t("etab.nouveau"), body: html`<form id="f-etab" class="stack" data-form="etab">
    <label class="field"><span>${t("ent.f_nom")} *</span><input name="nom" required maxlength="150" value="${e?.nom || ""}" ${e ? "" : "autofocus"}></label>
    <label class="field"><span>${t("etab.f_type")}</span><select name="type_etablissement">${["siege", "agence", "point_vente", "depot"].map((k) => html`<option value="${k}" ${k === (e?.type_etablissement || "agence") ? "selected" : ""}>${t(`etab.type_${k}`)}</option>`)}</select></label>
    <div class="grid2"><label class="field"><span>${t("clients.f_ville")}</span><input name="ville" maxlength="100" value="${e?.ville || ""}"></label><label class="field"><span>${t("clients.f_telephone")}</span><input name="telephone" type="tel" maxlength="30" value="${e?.telephone || ""}"></label></div>
    <label class="field"><span>${t("clients.f_adresse")}</span><input name="adresse" maxlength="255" value="${e?.adresse || ""}"></label></form>`,
  foot: html`${e ? html`<button class="btn danger" data-act="etab-suppr">${t("commun.supprimer")}</button>` : ""}<button class="btn primary" type="submit" form="f-etab">${t("commun.enregistrer")}</button>` }) };
}
formulaires.etab = (f) => run(async () => {
  const corps = nettoyer(donnees(f));
  if (B.e) await api.patch(`/etablissements/${B.e.id}`, corps); else await api.post("/etablissements", corps);
  B.d.close(); toast(t("commun.enregistre")); bus.emit("donnees-maj");
}, { btn: document.querySelector('[form="f-etab"]') });
actions["etab-suppr"] = async (el) => { if (await confirmer(t("etab.suppr_confirm"), { danger: true })) run(async () => { await api.del(`/etablissements/${B.e.id}`); B.d.close(); toast(t("commun.supprime")); bus.emit("donnees-maj"); }, { btn: el }); };

/* ================================================================== transfert entre entrepôts (module Commerce) */
let T = null;
actions["transfert-nouveau"] = () => ouvrirTransfert();
/** Ouvre le formulaire de transfert ; `produit` ({id, nom}) permet de le présélectionner. */
export async function ouvrirTransfert(produit = null) {
  if (entrepots.length < 2) entrepots = (await api.get("/entrepots")).items;
  const lots = entrepots;
  const m = modal({ title: t("trf.nouveau"), body: html`<form id="f-transfert" class="stack" data-form="transfert">
    <label class="field"><span>${t("trf.produit")}</span><input id="trf-produit" value="${produit?.nom || ""}" placeholder="${t("compo.designation_ph")}" autocomplete="off" ${produit ? "" : "autofocus"}></label>
    <div class="grid2 garde"><label class="field"><span>${t("trf.depuis")}</span><select name="depuis">${lots.map((e) => html`<option value="${e.id}">${e.nom}</option>`)}</select></label>
      <label class="field"><span>${t("trf.vers")}</span><select name="vers">${lots.map((e, i) => html`<option value="${e.id}" ${i === 1 ? "selected" : ""}>${e.nom}</option>`)}</select></label></div>
    <label class="field"><span>${t("stock.quantite")}</span><input name="quantite" inputmode="decimal" required placeholder="0"><small id="trf-dispo"></small></label>
    <label class="field"><span>${t("stock.note")}</span><input name="note" maxlength="255"></label></form>`,
  actionsHtml: html`<button class="btn" data-act="fermer">${t("commun.annuler")}</button><button class="btn primary" type="submit" form="f-transfert">${t("trf.valider")}</button>` });
  T = { m, produit };
  const champ = $("#trf-produit", m.el), dispo = $("#trf-dispo", m.el), depuis = m.el.querySelector("[name=depuis]");
  const majDispo = async () => {
    if (!T.produit) { dispo.textContent = ""; return; }
    try { const l = await api.get(`/entrepots/produit/${T.produit.id}`); const x = l.find((y) => y.entrepot_id === +depuis.value); dispo.textContent = x ? t("trf.dispo", { n: num(x.quantite, 3) }) : ""; } catch { dispo.textContent = ""; }
  };
  combo(champ, {
    chercher: (q) => (q.length < 1 ? [] : api.get("/produits", { q, limite: 8 }).then((r) => r.items.filter((p) => p.suivi_stock && p.type_produit !== "service"))),
    afficher: (p) => `<span>${esc(p.nom)}</span><span class="muted num">${esc(num(p.stock, 3))}</span>`,
    choisir: (p, input) => { T.produit = p; input.value = p.nom; majDispo(); },
  });
  champ.addEventListener("input", () => { if (T.produit && champ.value.trim() !== T.produit.nom) { T.produit = null; dispo.textContent = ""; } });
  depuis.addEventListener("change", majDispo);
  majDispo();
}
formulaires.transfert = (f) => run(async () => {
  const d = donnees(f);
  if (!T.produit) throw new UserError(t("trf.choisir_produit"));
  await api.post("/commerce/transferts", { produit_id: T.produit.id, depuis_entrepot_id: +d.depuis, vers_entrepot_id: +d.vers, quantite: nombreSaisi(d.quantite), note: d.note || null });
  T.m.close(); toast(t("trf.ok")); bus.emit("donnees-maj");
}, { btn: document.querySelector('[form="f-transfert"]') });
