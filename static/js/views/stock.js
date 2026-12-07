// Stock : produits et services, alertes de réapprovisionnement, mouvements, import Excel.
import { $, S, actions, api, arrondi, bus, confirmer, dateCourte, debounce, donnees, drawer, formulaires, html, ico, mount, modal, money, moduleActif, nettoyer, nombreSaisi, num, peut, peutGerer, raw, run, saisies, seg, squelettes, t, toast, vide } from "../core.js";
import { ouvrirImport } from "./importer.js";


const F = { q: "", categorie: "", bas: false };
let decalage = 0, total = 0, zone = null, actif = false, categories = [];
const LIMITE = 50;

const ligne = (p) => html`<button class="ligne produits" data-act="produit" data-id="${p.id}">
  <span class="a-nom"><span class="titre">${p.nom}</span><span class="sous">${[p.reference, p.code_barres].filter(Boolean).join(" · ") || (p.type_produit === "service" ? t("stock.service") : "")}</span></span>
  <span class="a-cat muted">${p.categorie || ""}</span>
  <span class="a-prix montant num">${money(p.prix_vente)}${p.prix_achat > 0 ? html`<span class="sous">${t("stock.achat")} ${money(p.prix_achat)}</span>` : ""}</span>
  <span class="a-stock">${p.suivi_stock && p.type_produit !== "service" ? html`<span class="badge ${p.stock_bas ? "late" : p.stock <= 0 ? "late" : "plain"} num">${num(p.stock, 3)}${p.unite ? ` ${p.unite}` : ""}</span>` : html`<span class="faint">—</span>`}</span></button>`;

async function charger(ajout = false) {
  if (!ajout) { decalage = 0; mount($("#liste-produits", zone), squelettes(6)); }
  const r = await api.get("/produits", { q: F.q, categorie: F.categorie, stock_bas: F.bas, limite: LIMITE, decalage });
  total = r.total;
  const cible = $("#liste-produits", zone);
  if (!cible) return;
  if (!ajout && !r.items.length) {
    const filtre = F.q || F.categorie || F.bas;
    mount(cible, vide(filtre ? t("stock.vide_filtre") : t("stock.vide_titre"), filtre ? "" : t("stock.vide_texte"), filtre ? "" : (peutGerer() ? html`<div class="row wrap" style="justify-content:center"><button class="btn primary" data-act="produit-nouveau">${t("stock.nouveau")}</button><button class="btn" data-act="import-produits">${t("imp.importer_bouton")}</button></div>` : "")));
    $("#plus-produits", zone).hidden = true; return;
  }
  const rows = r.items.map(ligne).map((x) => x.s).join("");
  if (ajout) cible.insertAdjacentHTML("beforeend", rows);
  else mount(cible, html`<div class="ligne produits tete" aria-hidden="true"><span>${t("stock.col_nom")}</span><span>${t("stock.col_cat")}</span><span class="right">${t("stock.col_prix")}</span><span>${t("stock.col_stock")}</span></div>${raw(rows)}`);
  decalage += r.items.length;
  $("#plus-produits", zone).hidden = decalage >= total;
  $("#compte-produits", zone).textContent = t("stock.total", { n: total });
}

const ONGLETS = ["produits", "sites", "appro"];
let onglet = "produits";
const actionsProduits = () => peutGerer() ? html`<button class="btn" data-act="import-produits">${ico("upload", "s")}<span>${t("imp.importer_bouton")}</span></button><button class="btn primary" data-act="produit-nouveau">${ico("plus")}<span>${t("stock.nouveau")}</span></button>` : html``;

export default {
  titre: () => t("nav.stock"),
  actions: () => html``,
  async monter(el, params) {
    zone = el; actif = true;
    onglet = ONGLETS.includes(params[0]) ? params[0] : "produits";
    Object.assign(F, { q: "", categorie: "", bas: params[0] === "bas" });
    mount(el, html`<div class="onglets" role="tablist">${ONGLETS.map((o) => html`<button role="tab" data-act="stock-onglet" data-o="${o}" aria-selected="${String(o === onglet)}">${t(`stock.onglet_${o}`)}</button>`)}</div><div id="stock-corps"></div>`);
    await dessinerOnglet();
  },
  detruire() { actif = false; },
};
actions["stock-onglet"] = (el) => {
  onglet = el.dataset.o;
  history.replaceState(null, "", onglet === "produits" ? "#/stock" : `#/stock/${onglet}`);
  zone.querySelectorAll("[role=tab]").forEach((b) => b.setAttribute("aria-selected", String(b === el)));
  dessinerOnglet();
};
async function dessinerOnglet() {
  const c = $("#stock-corps", zone);
  mount($("#top-actions"), onglet === "produits" ? actionsProduits() : html``);
  if (onglet === "produits") return produits(c);
  mount(c, squelettes(4));
  try {
    const m = await import(onglet === "sites" ? "./sites.js" : "./commandes.js");
    if (!actif || onglet === "produits" || !c.isConnected) return;
    await (onglet === "sites" ? m.montrerSites(c) : m.montrerAppro(c));
  } catch (e) { mount(c, vide(t("err.chargement"), e.message)); }
}
async function produits(c) {
  categories = await api.get("/produits/categories").catch(() => []);
  mount(c, html`<div class="outils">
    <div id="seg-bas">${segBas()}</div>
    ${categories.length ? html`<select data-change="stock-cat" aria-label="${t("stock.col_cat")}" style="width:auto"><option value="">${t("stock.toutes_cat")}</option>${categories.map((x) => html`<option>${x}</option>`)}</select>` : ""}
    <label class="cherche">${ico("search", "s")}<input type="search" data-input="stock-q" placeholder="${t("stock.chercher")}" aria-label="${t("stock.chercher")}"></label>
    <span class="muted" id="compte-produits"></span></div>
    <div class="liste" id="liste-produits"></div><div class="plus" id="plus-produits" hidden><button class="btn" data-act="plus-produits">${t("commun.voir_plus")}</button></div>`);
  await charger();
}
const segBas = () => seg("stock-bas", [["0", t("stock.tous")], ["1", t("stock.bas")]], F.bas ? "1" : "0");
actions["stock-bas"] = (el) => { F.bas = el.dataset.v === "1"; mount($("#seg-bas", zone), segBas()); charger(); };
saisies["stock-cat"] = (el) => { F.categorie = el.value; charger(); };
saisies["stock-q"] = debounce((el) => { F.q = el.value.trim(); charger(); }, 280);
actions["plus-produits"] = (el) => run(() => charger(true), { btn: el });
actions.produit = (el) => ouvrirProduit(+el.dataset.id);
actions["produit-nouveau"] = () => ouvrirProduit();
actions["import-produits"] = () => ouvrirImport("produits", () => actif && onglet === "produits" && charger());
bus.on("donnees-maj", () => { if (actif && onglet === "produits" && zone?.isConnected && $("#liste-produits", zone)) charger(); });

/* ================================================================== fiche produit */
let D = null;   // { d, p }
export async function ouvrirProduit(id) {
  D = { d: drawer({ title: id ? t("stock.fiche") : t("stock.nouveau"), body: squelettes(3), foot: "" }), p: null };
  if (id) { try { D.p = await api.get(`/produits/${id}`); } catch (e) { D.d.set(vide(t("err.chargement"), e.message)); return; } }
  dessinerProduit();
  if (id) { chargerMouvements(); chargerRepartition(); }
}
/** Stock par entrepôt : n'apparaît que s'il existe plus d'un entrepôt. */
async function chargerRepartition() {
  try {
    const l = await api.get(`/entrepots/produit/${D.p.id}`);
    const z = $("#repartition");
    if (!z || l.length < 2) return;
    mount(z, html`<div style="margin:6px 0 14px"><small class="faint">${t("stock.par_entrepot")}</small>${l.map((x) => html`<div class="enc"><span class="grow">${x.nom}${x.principal ? html` <span class="badge info plain">${t("ent.principal")}</span>` : ""}</span><b class="num">${num(x.quantite, 3)}${D.p.unite ? ` ${D.p.unite}` : ""}</b></div>`)}
      ${moduleActif("commerce") && peut("stock.transferer") ? html`<button class="btn sm" style="margin-top:8px" data-act="produit-transferer">${ico("swap", "s")}${t("ent.transferer")}</button>` : ""}</div>`);
  } catch { /* module ou permission absents : la fiche reste complète sans cette section */ }
}
actions["produit-transferer"] = () => import("./sites.js").then((m) => m.ouvrirTransfert({ id: D.p.id, nom: D.p.nom }));
function dessinerProduit() {
  const p = D.p, edit = !!p, gestion = peutGerer();
  if (edit) D.d.title(p.nom);
  D.d.set(html`<form id="f-produit" class="stack" data-form="produit"><fieldset class="stack" style="border:0;padding:0;margin:0" ${gestion ? "" : "disabled"}>
    <label class="field"><span>${t("stock.f_nom")} *</span><input name="nom" required maxlength="150" value="${p?.nom || ""}" ${edit ? "" : "autofocus"}></label>
    <div class="grid2 garde"><label class="field"><span>${t("stock.f_prix_vente")}</span><input name="prix_vente" inputmode="decimal" value="${p ? p.prix_vente : ""}" placeholder="0"></label>
      <label class="field"><span>${t("stock.f_prix_achat")}</span><input name="prix_achat" inputmode="decimal" value="${p && p.prix_achat ? p.prix_achat : ""}" placeholder="0"><small id="marge"></small></label></div>
    <div class="grid2 garde"><label class="field"><span>${t("stock.f_tva")}</span><input name="tva" inputmode="decimal" value="${p?.tva ?? ""}" placeholder="${S.ent.tva_defaut} (${t("stock.defaut")})"></label>
      <label class="field"><span>${t("stock.f_unite")}</span><input name="unite" maxlength="30" value="${p?.unite || ""}" placeholder="kg, pièce…"></label></div>
    <div class="grid2"><label class="field"><span>${t("stock.f_categorie")}</span><input name="categorie" list="cats-liste" maxlength="80" value="${p?.categorie || ""}"><datalist id="cats-liste">${categories.map((c) => html`<option value="${c}">`)}</datalist></label>
      <label class="field"><span>${t("stock.f_type")}</span><select name="type_produit"><option value="produit" ${p?.type_produit !== "service" ? "selected" : ""}>${t("stock.produit")}</option><option value="service" ${p?.type_produit === "service" ? "selected" : ""}>${t("stock.service")}</option></select></label></div>
    <div class="grid2"><label class="field"><span>${t("stock.f_reference")}</span><input name="reference" maxlength="100" value="${p?.reference || ""}"></label>
      <label class="field"><span>${t("stock.f_code_barres")}</span><input name="code_barres" maxlength="64" value="${p?.code_barres || ""}" inputmode="numeric"></label></div>
    <div class="grid2 garde"><label class="field"><span>${t("stock.f_seuil")}</span><input name="seuil_alerte" inputmode="decimal" value="${p && p.seuil_alerte ? p.seuil_alerte : ""}" placeholder="0"></label>
      ${edit ? "" : html`<label class="field"><span>${t("stock.f_stock_initial")}</span><input name="stock_initial" inputmode="decimal" placeholder="0"></label>`}</div>
    <label class="check"><input type="checkbox" name="suivi_stock" ${p?.suivi_stock !== false ? "checked" : ""}>${t("stock.f_suivi")}</label>
    </fieldset></form>
    ${edit ? html`<section class="bloc" style="margin-top:26px"><h2>${t("stock.niveau")}<small class="num">${num(p.stock, 3)}${p.unite ? ` ${p.unite}` : ""}</small></h2>
      ${gestion && p.suivi_stock ? html`<div class="row wrap" style="margin:12px 0"><button class="btn sm" data-act="stock-entree">${ico("plus", "s")}${t("stock.entree")}</button><button class="btn sm" data-act="stock-inventaire">${t("stock.inventaire")}</button><button class="btn sm" data-act="stock-sortie">${ico("minus", "s")}${t("stock.perte")}</button></div>` : ""}
      <div id="repartition"></div>
      <div id="mouvements" class="muted">${t("commun.chargement")}</div></section>` : ""}`,
  gestion ? html`${edit ? html`<button class="btn danger" data-act="produit-suppr">${t("commun.supprimer")}</button>` : ""}<button class="btn primary" type="submit" form="f-produit">${t("commun.enregistrer")}</button>` : html``);
  calcMarge();
}
const calcMarge = () => { const f = $("#f-produit"); const m = $("#marge"); if (!f || !m) return; const pv = nombreSaisi(f.elements.prix_vente.value), pa = nombreSaisi(f.elements.prix_achat.value); m.textContent = pv > 0 && pa > 0 ? t("stock.marge", { n: num(((pv - pa) / pv) * 100, 1) }) : ""; };
document.addEventListener("input", (e) => { if (e.target.closest?.("#f-produit") && (e.target.name === "prix_vente" || e.target.name === "prix_achat")) calcMarge(); });

async function chargerMouvements() {
  const z = $("#mouvements");
  try {
    const m = await api.get(`/produits/${D.p.id}/mouvements`);
    if (!$("#mouvements")) return;
    mount($("#mouvements"), m.length ? html`${m.slice(0, 12).map((x) => html`<div class="enc"><span class="grow"><b class="num" style="color:${x.delta >= 0 ? "var(--paye)" : "var(--tampon)"}">${x.delta > 0 ? "+" : ""}${num(x.delta, 3)}</b> <span class="muted">${t(`motif.${x.motif}`)}</span>${x.note ? html`<br><small class="faint">${x.note}</small>` : ""}</span><span class="muted num">${num(x.stock_apres, 3)}</span><small class="faint">${dateCourte(x.date)}</small></div>`)}` : html`<p>${t("stock.aucun_mouvement")}</p>`);
  } catch { if (z) z.textContent = ""; }
}
formulaires.produit = (f) => run(async () => {
  const d = nettoyer(donnees(f));
  const corps = { nom: d.nom, prix_vente: nombreSaisi(d.prix_vente), prix_achat: nombreSaisi(d.prix_achat), tva: d.tva === null ? null : nombreSaisi(d.tva), unite: d.unite, categorie: d.categorie, type_produit: d.type_produit,
    reference: d.reference, code_barres: d.code_barres, seuil_alerte: nombreSaisi(d.seuil_alerte), suivi_stock: f.elements.suivi_stock.checked };
  let p;
  if (D.p) { p = await api.patch(`/produits/${D.p.id}`, corps); D.p = p; D.d.title(p.nom); toast(t("commun.enregistre")); chargerMouvements(); }
  else { p = await api.post("/produits", { ...corps, stock_initial: nombreSaisi(d.stock_initial) }); D.d.close(); toast(t("stock.cree")); }
  bus.emit("donnees-maj");
}, { btn: document.querySelector('[form="f-produit"]') });
actions["produit-suppr"] = async (el) => { if (!(await confirmer(t("stock.suppr_confirm"), { danger: true }))) return; run(async () => { await api.del(`/produits/${D.p.id}`); D.d.close(); bus.emit("donnees-maj"); toast(t("commun.supprime")); }, { btn: el }); };

/* ---- mouvements de stock ---- */
function ajustement(type) {
  const cfg = { entree: [t("stock.entree"), "achat"], sortie: [t("stock.perte"), "ajustement"], inventaire: [t("stock.inventaire"), "inventaire"] }[type];
  const m = modal({ title: cfg[0], body: html`<form class="stack" id="f-ajust" data-form="ajust"><input type="hidden" name="type" value="${type}"><input type="hidden" name="motif" value="${cfg[1]}">
    <label class="field"><span>${type === "inventaire" ? t("stock.compte") : t("stock.quantite")}</span><input name="valeur" inputmode="decimal" required autofocus placeholder="${type === "inventaire" ? num(D.p.stock, 3) : "0"}"></label>
    <label class="field"><span>${t("stock.note")}</span><input name="note" maxlength="255"></label></form>`,
  actionsHtml: html`<button class="btn" data-act="fermer">${t("commun.annuler")}</button><button class="btn primary" type="submit" form="f-ajust">${t("commun.enregistrer")}</button>` });
  D.modale = m;
}
actions["stock-entree"] = () => ajustement("entree");
actions["stock-sortie"] = () => ajustement("sortie");
actions["stock-inventaire"] = () => ajustement("inventaire");
formulaires.ajust = (f) => run(async () => {
  const d = donnees(f), v = nombreSaisi(d.valeur);
  const corps = d.type === "inventaire" ? { nouveau_stock: v, motif: d.motif, note: d.note || null } : { delta: d.type === "sortie" ? -Math.abs(v) : Math.abs(v), motif: d.motif, note: d.note || null };
  D.p = await api.post(`/produits/${D.p.id}/stock`, corps);
  D.modale.close(); dessinerProduit(); chargerMouvements(); bus.emit("donnees-maj"); toast(t("commun.enregistre"));
}, { btn: document.querySelector('[form="f-ajust"]') });
