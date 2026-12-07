// Commandes : clients (→ facture) et fournisseurs (→ réception en stock), prévision de réapprovisionnement.
// Ce module ne possède pas d'écran propre : il est monté dans Ventes (commandes clients) et Stock (approvisionnement).
import { $, S, UserError, actions, api, arrondi, bus, combo, confirmer, dateCourte, donnees, drawer, esc, formulaires, html, ico, iso, modal, money, moduleActif, mount, nombreSaisi, num, peut, raw, run, saisies, seg, squelettes, t, toast, vide } from "../core.js";

const STYLE = { brouillon: "plain", confirmee: "info", partielle: "warn", terminee: "ok", annulee: "plain" };
const badge = (s) => html`<span class="badge ${STYLE[s] || "plain"}">${t(`cmd.st_${s}`)}</span>`;
const ecrire = () => peut("commandes.ecrire");

/* ================================================================== liste */
let L = { sens: "client", el: null, statut: "" };

function ligneListe(c) {
  const tiers = c.tiers_nom || (c.sens === "client" ? t("ventes.comptoir") : "—");
  const reste = c.statut === "partielle" ? html`<span class="sous">${t("cmd.reste", { n: num(c.reste_a_traiter, 3) })}</span>` : c.date_prevue && ["confirmee", "partielle"].includes(c.statut) ? html`<span class="sous">${t("cmd.prevue", { d: dateCourte(c.date_prevue) })}</span>` : "";
  return html`<button class="ligne cmds" data-type="${c.sens === "client" ? "facture" : "devis"}" data-act="commande" data-id="${c.id}">
    <span class="a-num"><span class="titre num">${c.numero}</span><span class="sous">${tiers}</span></span>
    <span class="a-date muted num">${dateCourte(c.date_commande)}${reste}</span>
    <span class="a-total montant num">${money(c.total, c.devise)}</span>
    <span class="a-statut">${badge(c.statut)}</span></button>`;
}

/** Monte la liste des commandes d'un sens (client | fournisseur) dans `el`. */
export async function montrerCommandes(el, sens) {
  L = { sens, el, statut: L.sens === sens ? L.statut : "" };
  mount(el, html`<div class="outils"><div id="seg-cmd">${segStatut()}</div></div><div class="liste" id="liste-cmd">${squelettes(4)}</div>`);
  await chargerListe();
}
const segStatut = () => seg("cmd-filtre", [["", t("cmd.toutes")], ["brouillon", t("cmd.st_brouillon")], ["ouvertes", t("cmd.ouvertes")], ["terminee", t("cmd.st_terminee")]], L.statut);
async function chargerListe() {
  const z = $("#liste-cmd", L.el);
  if (!z) return;
  const r = await api.get("/commandes", { sens: L.sens, limite: 100 });
  const items = r.items.filter((c) => !L.statut || (L.statut === "ouvertes" ? ["confirmee", "partielle"].includes(c.statut) : c.statut === L.statut));
  if (!items.length) {
    const vraiment = !r.items.length;
    return mount(z, vide(vraiment ? t(`cmd.vide_${L.sens}`) : t("cmd.vide_filtre"), vraiment ? t(`cmd.vide_${L.sens}_texte`) : "",
      vraiment && ecrire() ? html`<button class="btn primary" data-act="commande-nouvelle" data-sens="${L.sens}">${t(`cmd.nouvelle_${L.sens}`)}</button>` : ""));
  }
  mount(z, html`<div class="ligne cmds tete" aria-hidden="true"><span>${t("ventes.col_numero")}</span><span>${t("ventes.col_date")}</span><span class="right">${t("ventes.col_total")}</span><span>${t("ventes.col_statut")}</span></div>${items.map(ligneListe)}`);
}
actions["cmd-filtre"] = (el) => { L.statut = el.dataset.v; mount($("#seg-cmd", L.el), segStatut()); chargerListe(); };
actions.commande = (el) => ouvrirCommande(+el.dataset.id);
actions["commande-nouvelle"] = (el) => ouvrirEditeur({ sens: el.dataset.sens });
bus.on("commande-maj", () => { if (L.el?.isConnected) chargerListe(); });

/* ================================================================== détail */
let V = null;       // { d: tiroir, c: commande }

export async function ouvrirCommande(id) {
  V = { d: drawer({ title: t("cmd.titre"), body: squelettes(3), foot: "" }), c: null };
  try { V.c = await api.get(`/commandes/${id}`); } catch (e) { V.d.set(vide(t("err.chargement"), e.message)); return; }
  dessinerCommande();
}
function dessinerCommande() {
  const c = V.c, ouverte = ["confirmee", "partielle"].includes(c.statut), fourn = c.sens === "fournisseur", nonRecue = c.lignes.every((l) => l.quantite_traitee === 0);
  V.d.title(c.numero);
  const boutons = [];
  if (ecrire()) {
    if (c.statut === "brouillon") boutons.push(html`<button class="btn danger" data-act="cmd-suppr">${t("commun.supprimer")}</button><button class="btn" data-act="cmd-modifier">${t("commun.modifier")}</button><button class="btn primary" data-act="cmd-confirmer">${t("cmd.confirmer")}</button>`);
    if (ouverte && nonRecue) boutons.push(html`<button class="btn danger" data-act="cmd-annuler">${t("cmd.annuler")}</button>`);
    if (ouverte && fourn) boutons.push(html`<button class="btn primary" data-act="cmd-recevoir">${t("cmd.recevoir")}</button>`);
    if (ouverte && !fourn) boutons.push(html`<button class="btn primary" data-act="cmd-facturer">${t("cmd.facturer")}</button>`);
  }
  if (c.statut === "terminee" && c.piece_id) boutons.push(html`<button class="btn" data-act="cmd-voir-facture">${t("cmd.voir_facture")}</button>`);
  V.d.set(html`<div class="stack">
    <div class="row between wrap"><span>${badge(c.statut)} <span class="muted">${t(`cmd.sens_${c.sens}`)}</span></span><b class="num" style="font-size:22px">${money(c.total, c.devise)}</b></div>
    <div class="grid2 garde"><div><small class="faint">${t(fourn ? "cmd.fournisseur" : "compo.client")}</small><div><b>${c.tiers_nom || (fourn ? "—" : t("ventes.comptoir"))}</b></div></div>
      <div><small class="faint">${t("ventes.col_date")}</small><div class="num">${dateCourte(c.date_commande)}${c.date_prevue ? html` · <span class="muted">${t("cmd.prevue", { d: dateCourte(c.date_prevue) })}</span>` : ""}</div></div></div>
    <table class="lignes-doc"><thead><tr><th>${t("compo.designation")}</th><th class="r">${t("compo.qte")}</th><th class="r">${t("compo.prix_ht")}</th><th class="r">${t("ventes.col_total")}</th></tr></thead><tbody>
      ${c.lignes.map((l) => html`<tr><td>${l.designation}${l.quantite_traitee > 0 ? html`<br><small class="faint">${t(fourn ? "cmd.recu" : "cmd.facture_qte", { a: num(l.quantite_traitee, 3), b: num(l.quantite, 3) })}</small>` : ""}</td>
        <td class="r num">${num(l.quantite, 3)}${l.unite ? ` ${l.unite}` : ""}</td><td class="r num">${money(l.prix_unitaire, c.devise)}</td><td class="r num">${money(l.total_ht, c.devise)}</td></tr>`)}</tbody></table>
    <div class="totaux num"><div><span class="muted">${t("compo.sous_total")}</span><span>${money(c.sous_total, c.devise)}</span></div>${c.total_tva > 0 ? html`<div><span class="muted">${t("compo.tva")}</span><span>${money(c.total_tva, c.devise)}</span></div>` : ""}<div class="gros"><span>${t("compo.total_ttc")}</span><span>${money(c.total, c.devise)}</span></div></div>
    ${c.notes ? html`<p class="muted">${c.notes}</p>` : ""}</div>`, html`${boutons}`);
}
const sync = (c) => { V.c = c; dessinerCommande(); bus.emit("commande-maj"); bus.emit("donnees-maj"); };
actions["cmd-confirmer"] = (el) => run(async () => { sync(await api.post(`/commandes/${V.c.id}/confirmer`)); toast(t("cmd.confirmee_ok")); }, { btn: el });
actions["cmd-annuler"] = async (el) => { if (await confirmer(t("cmd.annuler_confirm"), { danger: true })) run(async () => { sync(await api.post(`/commandes/${V.c.id}/annuler`)); toast(t("cmd.annulee_ok")); }, { btn: el }); };
actions["cmd-suppr"] = async (el) => { if (await confirmer(t("cmd.suppr_confirm"), { danger: true })) run(async () => { await api.del(`/commandes/${V.c.id}`); V.d.close(); bus.emit("commande-maj"); toast(t("commun.supprime")); }, { btn: el }); };
actions["cmd-modifier"] = () => { const c = V.c; V.d.close(); ouvrirEditeur({ sens: c.sens, commande: c }); };
actions["cmd-voir-facture"] = () => import("./ventes.js").then((m) => { const id = V.c.piece_id; V.d.close(); m.ouvrirPiece(id); });
actions["cmd-facturer"] = (el) => run(async () => {
  const c = await api.post(`/commandes/${V.c.id}/facturer`, { emettre: true });
  sync(c); toast(t("cmd.facturee_ok")); bus.emit("piece-maj");
  if (c.piece_id) import("./ventes.js").then((m) => { V.d.close(); m.ouvrirPiece(c.piece_id); });
}, { btn: el });

/* ---- réception d'une commande fournisseur (totale ou partielle) ---- */
actions["cmd-recevoir"] = async () => {
  const c = V.c, entrepots = (await api.get("/entrepots").catch(() => ({ items: [] }))).items;
  const restes = c.lignes.filter((l) => l.quantite - l.quantite_traitee > 0);
  const m = modal({ title: t("cmd.recevoir"), body: html`<form id="f-reception" class="stack" data-form="reception">
    <div class="stack s">${restes.map((l) => html`<label class="field"><span>${l.designation} <span class="faint">· ${t("cmd.reste", { n: num(l.quantite - l.quantite_traitee, 3) })}</span></span>
      <input name="l${l.id}" inputmode="decimal" value="${num(l.quantite - l.quantite_traitee, 3).replace(/\s/g, "")}" data-max="${l.quantite - l.quantite_traitee}"></label>`)}</div>
    ${entrepots.length > 1 ? html`<label class="field"><span>${t("cmd.entrepot_dest")}</span><select name="entrepot_id">${entrepots.map((e) => html`<option value="${e.id}" ${e.id === c.entrepot_id || (!c.entrepot_id && e.principal) ? "selected" : ""}>${e.nom}</option>`)}</select></label>` : ""}
    <label class="check"><input type="checkbox" name="maj_prix_achat" checked>${t("cmd.maj_prix_achat")}</label></form>`,
  actionsHtml: html`<button class="btn" data-act="fermer">${t("commun.annuler")}</button><button class="btn primary" type="submit" form="f-reception">${t("cmd.valider_reception")}</button>` });
  V.modale = m;
};
formulaires.reception = (f) => run(async () => {
  const lignes = V.c.lignes.map((l) => ({ ligne_id: l.id, quantite: nombreSaisi(f.elements[`l${l.id}`]?.value) })).filter((l) => l.quantite > 0);
  if (!lignes.length) throw new UserError(t("cmd.rien_a_recevoir"));
  const corps = { lignes, maj_prix_achat: f.elements.maj_prix_achat.checked };
  if (f.elements.entrepot_id) corps.entrepot_id = +f.elements.entrepot_id.value;
  const c = await api.post(`/commandes/${V.c.id}/recevoir`, corps);
  V.modale.close(); sync(c); toast(t("cmd.recue_ok"));
}, { btn: document.querySelector('[form="f-reception"]') });

/* ================================================================== éditeur */
let O = null, edit = null;      // état + tiroir

const ligneVide = () => ({ produit_id: null, designation: "", quantite: "1", prix_unitaire: "", remise_pct: "0", tva_taux: String(S.ent.tva_defaut ?? 0), unite: null });
const dansNjours = (n) => { const d = new Date(); d.setDate(d.getDate() + n); return iso(d); };

/** Ouvre l'éditeur. `lignes` permet de préremplir (ex. depuis la prévision de réapprovisionnement). */
export async function ouvrirEditeur({ sens = "client", commande = null, lignes = null } = {}) {
  const fourn = sens === "fournisseur";
  O = commande ? {
    id: commande.id, sens, tiers_id: commande.client_id ?? commande.fournisseur_id, tiers_nom: commande.tiers_nom || "", devise: commande.devise, date_commande: commande.date_commande, date_prevue: commande.date_prevue || "",
    entrepot_id: commande.entrepot_id, notes: commande.notes || "",
    lignes: commande.lignes.map((l) => ({ produit_id: l.produit_id, designation: l.designation, quantite: String(l.quantite), prix_unitaire: String(l.prix_unitaire), remise_pct: String(l.remise_pct), tva_taux: String(l.tva_taux), unite: l.unite })),
  } : { id: null, sens, tiers_id: null, tiers_nom: "", devise: S.ent.devise, date_commande: iso(), date_prevue: fourn ? dansNjours(7) : "", entrepot_id: null, notes: "", lignes: lignes?.length ? lignes : [ligneVide()] };
  O.entrepots = (await api.get("/entrepots").catch(() => ({ items: [] }))).items;
  edit = drawer({ title: O.id ? t("cmd.modifier") : t(`cmd.nouvelle_${sens}`), large: true, body: corpsEditeur(), foot: html`<button class="btn" data-act="cmd-enregistrer" data-confirmer="0">${t("compo.brouillon")}</button><button class="btn primary" data-act="cmd-enregistrer" data-confirmer="1">${t("cmd.confirmer")}</button>` });
  dessinerLignesEd();
  const champ = $("#cmd-tiers", edit.el), note = champ.closest("label").querySelector("small");
  combo(champ, {
    chercher: (q) => api.get(fourn ? "/fournisseurs" : "/clients", fourn ? { q } : { q, limite: 8 }).then((r) => r.items.slice(0, 8)),
    afficher: (c) => `<span>${esc(c.nom)}</span><span class="muted">${esc(c.telephone || c.ville || "")}</span>`,
    choisir: (c, input) => { O.tiers_id = c.id; O.tiers_nom = c.nom; input.value = c.nom; note.textContent = t("compo.client_lie"); },
  });
  champ.addEventListener("input", () => { if (O.tiers_id && champ.value.trim() !== O.tiers_nom) { O.tiers_id = null; note.textContent = t("compo.client_libre"); } });
}
function corpsEditeur() {
  const fourn = O.sens === "fournisseur", devises = S.meta?.devises?.map((d) => d.code) || [S.ent.devise];
  return html`<div class="stack">
    <div class="row between wrap"><b>${t(`cmd.sens_${O.sens}`)}</b>
      <label class="row"><span class="muted">${t("compo.devise")}</span><select data-change="cmd-devise" style="width:auto">${devises.map((c) => html`<option ${c === O.devise ? "selected" : ""}>${c}</option>`)}</select></label></div>
    <label class="field"><span>${t(fourn ? "cmd.fournisseur" : "compo.client")}</span><input id="cmd-tiers" value="${O.tiers_nom}" placeholder="${t(fourn ? "cmd.fournisseur_ph" : "compo.client_ph")}" autocomplete="off"><small>${O.tiers_id ? t("compo.client_lie") : t("compo.client_libre")}</small></label>
    <div class="grid2 garde"><label class="field"><span>${t("compo.date")}</span><input type="date" data-input="cmd-champ" data-k="date_commande" value="${O.date_commande}"></label>
      <label class="field"><span>${t("cmd.date_prevue")}</span><input type="date" data-input="cmd-champ" data-k="date_prevue" value="${O.date_prevue}"></label></div>
    ${O.entrepots.length > 1 ? html`<label class="field"><span>${t(fourn ? "cmd.entrepot_dest" : "cmd.entrepot_src")}</span><select data-change="cmd-entrepot">${O.entrepots.map((e) => html`<option value="${e.id}" ${e.id === O.entrepot_id || (!O.entrepot_id && e.principal) ? "selected" : ""}>${e.nom}</option>`)}</select></label>` : ""}
    <div class="editeur" id="cmd-editeur"></div>
    <button class="btn block" data-act="cmd-ajouter-ligne">${ico("plus", "s")}${t("compo.ajouter_ligne")}</button>
    <div class="totaux num" id="cmd-totaux"></div>
    <label class="field"><span>${t("compo.notes")}</span><textarea data-input="cmd-champ" data-k="notes" rows="2">${O.notes}</textarea></label></div>`;
}
function dessinerLignesEd() {
  const cur = O.devise, fourn = O.sens === "fournisseur";
  mount($("#cmd-editeur", edit.el), html`${O.lignes.map((l, i) => html`<div class="ed-ligne" data-i="${i}">
    <div class="nom"><input data-input="cmd-ligne" data-k="designation" value="${l.designation}" placeholder="${t("compo.designation_ph")}" aria-label="${t("compo.designation")}"></div>
    <input data-input="cmd-ligne" data-k="quantite" inputmode="decimal" value="${l.quantite}" aria-label="${t("compo.qte")}" placeholder="${t("compo.qte")}">
    <input data-input="cmd-ligne" data-k="prix_unitaire" inputmode="decimal" value="${l.prix_unitaire}" aria-label="${t("compo.prix_ht")}" placeholder="${t("compo.prix_ht")}">
    <input data-input="cmd-ligne" data-k="remise_pct" inputmode="decimal" value="${l.remise_pct}" aria-label="${t("compo.remise")}" placeholder="${t("compo.remise")}">
    <input data-input="cmd-ligne" data-k="tva_taux" inputmode="decimal" value="${l.tva_taux}" aria-label="${t("compo.tva_pct")}" placeholder="${t("compo.tva_pct")}">
    <button class="btn icon sm ghost" data-act="cmd-suppr-ligne" aria-label="${t("commun.supprimer")}" ${O.lignes.length === 1 ? "disabled" : ""}>${ico("x", "s")}</button>
    <span class="tot num muted" data-tot="${i}"></span></div>`)}
    <div class="row muted" style="font-size:12px"><span class="grow">${t("compo.legende")}</span></div>`);
  edit.el.querySelectorAll(".ed-ligne").forEach((el) => {
    const i = +el.dataset.i;
    combo($(".nom input", el), {
      chercher: (q) => (q.length < 1 ? [] : api.get("/produits", { q, limite: 8 }).then((r) => r.items)),
      afficher: (p) => `<span>${esc(p.nom)}</span><span class="muted num">${esc(money(fourn ? p.prix_achat || p.prix_vente : p.prix_vente, cur))}</span>`,
      choisir: (p) => { Object.assign(O.lignes[i], { produit_id: p.id, designation: p.nom, prix_unitaire: String(fourn && p.prix_achat > 0 ? p.prix_achat : p.prix_vente), tva_taux: String(p.tva ?? S.ent.tva_defaut ?? 0), unite: p.unite }); dessinerLignesEd(); },
    });
  });
  majTotauxEd();
}
function majTotauxEd() {
  if (!edit?.el.isConnected) return;
  const cur = O.devise, d = S.meta?.devises?.find((x) => x.code === cur)?.decimales ?? 2;
  let ht = 0, tva = 0;
  O.lignes.forEach((l, i) => {
    const lht = arrondi(nombreSaisi(l.quantite) * nombreSaisi(l.prix_unitaire) * (1 - nombreSaisi(l.remise_pct) / 100), d), ltva = arrondi((lht * nombreSaisi(l.tva_taux)) / 100, d);
    ht += lht; tva += ltva;
    const e = edit.el.querySelector(`[data-tot="${i}"]`); if (e) e.textContent = money(lht + ltva, cur);
  });
  const z = $("#cmd-totaux", edit.el);
  if (z) mount(z, html`<div><span class="muted">${t("compo.sous_total")}</span><span>${money(arrondi(ht, d), cur)}</span></div>${tva > 0 ? html`<div><span class="muted">${t("compo.tva")}</span><span>${money(arrondi(tva, d), cur)}</span></div>` : ""}<div class="gros"><span>${t("compo.total_ttc")}</span><span>${money(arrondi(ht + tva, d), cur)}</span></div>`);
}
saisies["cmd-champ"] = (el) => { O[el.dataset.k] = el.value; };
saisies["cmd-ligne"] = (el) => { const i = +el.closest(".ed-ligne").dataset.i; O.lignes[i][el.dataset.k] = el.value; if (el.dataset.k === "designation") O.lignes[i].produit_id = null; majTotauxEd(); };
saisies["cmd-devise"] = (el) => { O.devise = el.value; dessinerLignesEd(); };
saisies["cmd-entrepot"] = (el) => { O.entrepot_id = +el.value; };
actions["cmd-ajouter-ligne"] = () => { O.lignes.push(ligneVide()); dessinerLignesEd(); edit.el.querySelector(".ed-ligne:last-of-type .nom input")?.focus(); };
actions["cmd-suppr-ligne"] = (el) => { if (O.lignes.length > 1) { O.lignes.splice(+el.closest(".ed-ligne").dataset.i, 1); dessinerLignesEd(); } };
actions["cmd-enregistrer"] = (el) => run(async () => {
  const libre = $("#cmd-tiers", edit.el).value.trim(), fourn = O.sens === "fournisseur";
  if (O.tiers_id && libre !== O.tiers_nom) O.tiers_id = null;
  const lignes = O.lignes.filter((l) => l.designation.trim() || l.produit_id).map((l) => ({
    produit_id: l.produit_id || undefined, designation: l.designation.trim() || undefined, quantite: nombreSaisi(l.quantite) || 1, unite: l.unite || undefined,
    prix_unitaire: l.prix_unitaire === "" ? undefined : nombreSaisi(l.prix_unitaire), remise_pct: nombreSaisi(l.remise_pct), tva_taux: l.tva_taux === "" ? undefined : nombreSaisi(l.tva_taux),
  }));
  if (!lignes.length) throw new UserError(t("compo.aucune_ligne"));
  const tiers = fourn ? { fournisseur_id: O.tiers_id || undefined } : { client_id: O.tiers_id || undefined };
  const base = { ...tiers, tiers_nom: O.tiers_id ? undefined : libre || undefined, devise: O.devise, date_commande: O.date_commande, date_prevue: O.date_prevue || undefined, entrepot_id: O.entrepot_id || undefined, notes: O.notes || undefined, lignes };
  const confirmerTout = el.dataset.confirmer === "1";
  let c;
  if (O.id) { c = await api.patch(`/commandes/${O.id}`, base); if (confirmerTout) c = await api.post(`/commandes/${c.id}/confirmer`); }
  else c = await api.post("/commandes", { ...base, sens: O.sens, confirmer: confirmerTout });
  edit.close(); bus.emit("commande-maj"); toast(confirmerTout ? t("cmd.confirmee_ok") : t("compo.brouillon_ok"));
  ouvrirCommande(c.id);
}, { btn: el });

/* ================================================================== approvisionnement : prévision + commandes fournisseurs */
let R = { items: [], sel: new Set(), couverture: 30, el: null };
const NIVEAUX = { rupture: "late", critique: "late", bientot: "warn", bas: "warn" };

/** Écran « Approvisionnement » : prévision de rupture (module Commerce) puis commandes fournisseurs. */
export async function montrerAppro(el) {
  R = { ...R, el, items: [], sel: new Set() };
  const commerce = moduleActif("commerce") && peut("commerce.lire");
  mount(el, html`${commerce ? html`<section class="bloc"><h2>${t("rea.titre")}<small><label class="row" style="gap:6px">${t("rea.couvrir")}
      <select data-change="rea-couverture" style="width:auto">${[15, 30, 60, 90].map((n) => html`<option value="${n}" ${n === R.couverture ? "selected" : ""}>${t("rea.jours", { n })}</option>`)}</select></label></small></h2>
      <div id="rea-corps">${squelettes(3)}</div></section>`
    : peut("modules.gerer") ? html`<div class="astuce">${ico("bolt", "s")}<span>${t("rea.module_off")}</span><a class="btn sm" href="#/reglages/modules">${t("mod.activer")}</a></div>` : ""}
    <section class="bloc" style="margin-top:${commerce ? 30 : 0}px"><h2>${t("cmd.fournisseurs")}${ecrire() ? html`<small><button class="btn sm primary" data-act="commande-nouvelle" data-sens="fournisseur">${ico("plus", "s")}${t("cmd.nouvelle_fournisseur")}</button></small>` : ""}</h2>
      <div id="appro-cmd" style="margin-top:8px"></div></section>`);
  if (commerce) chargerReappro();
  await montrerCommandesDans($("#appro-cmd", el), "fournisseur");
}
async function montrerCommandesDans(zone, sens) { await montrerCommandes(zone, sens); }
async function chargerReappro() {
  const z = $("#rea-corps", R.el);
  try {
    const r = await api.get("/commerce/reappro", { couverture: R.couverture });
    R.items = r.items;
    R.sel = new Set(r.items.map((i) => i.produit_id));            // tout ce que la prévision signale est coché ; on décoche ce qu'on ne veut pas commander
    dessinerReappro();
  } catch (e) { if (z) mount(z, vide(t("err.chargement"), e.message)); }
}
function dessinerReappro() {
  const z = $("#rea-corps", R.el);
  if (!z) return;
  if (!R.items.length) return mount(z, html`<p class="muted" style="padding:14px 0">${ico("check", "s")} ${t("rea.rien")}</p>`);
  mount(z, html`<div class="liste">${R.items.map((i) => html`<label class="ligne reappro"><input type="checkbox" data-change="rea-sel" data-id="${i.produit_id}" ${R.sel.has(i.produit_id) ? "checked" : ""} ${ecrire() ? "" : "disabled"} aria-label="${i.nom}">
      <span class="a-nom"><span class="titre">${i.nom}</span><span class="sous">${i.vitesse_jour > 0 ? t("rea.vitesse", { n: num(i.vitesse_jour * 7, 1), u: i.unite || "" }) : t("rea.sans_vente")}</span></span>
      <span class="a-stock num">${num(i.stock, 3)}${i.unite ? ` ${i.unite}` : ""}</span>
      <span class="a-niveau"><span class="badge ${NIVEAUX[i.niveau]}">${i.niveau === "rupture" ? t("rea.rupture") : i.jours_restants != null ? t("rea.jours_restants", { n: num(i.jours_restants, 0) }) : t("rea.bas")}</span></span>
      <span class="a-qte num">${t("rea.commander", { n: num(i.quantite_suggeree, 0) })}</span></label>`)}</div>
    ${ecrire() ? html`<div class="row" style="margin-top:12px;justify-content:flex-end"><button class="btn primary" data-act="rea-commander" ${R.sel.size ? "" : "disabled"}>${t("rea.commander_n", { n: R.sel.size })}</button></div>` : ""}`);
}
saisies["rea-couverture"] = (el) => { R.couverture = +el.value; mount($("#rea-corps", R.el), squelettes(3)); chargerReappro(); };
saisies["rea-sel"] = (el) => { const id = +el.dataset.id; el.checked ? R.sel.add(id) : R.sel.delete(id); const b = $("[data-act=rea-commander]", R.el); if (b) { b.disabled = !R.sel.size; b.textContent = t("rea.commander_n", { n: R.sel.size }); } };
actions["rea-commander"] = () => {
  const lignes = R.items.filter((i) => R.sel.has(i.produit_id)).map((i) => ({ produit_id: i.produit_id, designation: i.nom, quantite: String(Math.max(1, i.quantite_suggeree)), unite: i.unite,
    prix_unitaire: i.prix_achat > 0 ? String(i.prix_achat) : "", remise_pct: "0", tva_taux: String(S.ent.tva_defaut ?? 0) }));
  ouvrirEditeur({ sens: "fournisseur", lignes });
};
bus.on("commande-maj", () => { if (R.el?.isConnected && $("#appro-cmd", R.el)) { /* la liste se rafraîchit seule ; la prévision change après réception */ if (moduleActif("commerce")) chargerReappro(); } });
