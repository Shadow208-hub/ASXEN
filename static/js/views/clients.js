// Clients : qui me doit quoi, relances en un geste (WhatsApp / e-mail), fiche client.
import { $, S, actions, api, bus, confirmer, dateCourte, debounce, donnees, drawer, formulaires, html, ico, mount, money, nettoyer, nomPays, peutGerer, raw, run, saisies, seg, squelettes, t, toast, vide, whatsapp, celluleStatut } from "../core.js";
import { getLang } from "../i18n.js";
import { ouvrirImport } from "./importer.js";

const F = { q: "", deb: false };
let decalage = 0, total = 0, zone = null, actif = false;
const LIMITE = 50;

const ligne = (c) => html`<button class="ligne clients" data-act="client" data-id="${c.id}">
  <span class="a-nom"><span class="titre">${c.nom}</span><span class="sous">${[c.telephone, c.ville].filter(Boolean).join(" · ") || c.email || ""}</span></span>
  <span class="a-du montant num ${c.solde > 0 ? (c.en_retard > 0 ? "solde-du" : "") : "faint"}">${c.solde > 0 ? money(c.solde) : "—"}</span>
  <span class="a-retard num">${c.en_retard > 0 ? html`<span class="badge late">${money(c.en_retard)}</span>` : ""}</span>
  <span class="a-ca muted num right">${c.ca_total > 0 ? money(c.ca_total) : ""}</span></button>`;

async function charger(ajout = false) {
  if (!ajout) { decalage = 0; mount($("#liste-clients", zone), squelettes(5)); }
  const r = await api.get("/clients", { q: F.q, debiteurs: F.deb, limite: LIMITE, decalage });
  total = r.total;
  const cible = $("#liste-clients", zone);
  if (!cible) return;
  if (!ajout && !r.items.length) {
    mount(cible, vide(F.deb ? t("clients.personne_ne_doit") : F.q ? t("clients.vide_filtre") : t("clients.vide_titre"), F.deb || F.q ? "" : t("clients.vide_texte"), F.deb || F.q ? "" : html`<button class="btn primary" data-act="client-nouveau">${t("clients.nouveau")}</button>`));
    $("#plus-clients", zone).hidden = true; return;
  }
  const rows = r.items.map(ligne).map((x) => x.s).join("");
  if (ajout) cible.insertAdjacentHTML("beforeend", rows);
  else mount(cible, html`<div class="ligne clients tete" aria-hidden="true"><span>${t("clients.col_nom")}</span><span class="right">${t("clients.col_du")}</span><span>${t("clients.col_retard")}</span><span class="right">${t("clients.col_ca")}</span></div>${raw(rows)}`);
  decalage += r.items.length;
  $("#plus-clients", zone).hidden = decalage >= total;
}

export default {
  titre: () => t("nav.clients"),
  actions: () => peutGerer() ? html`<button class="btn" data-act="import-clients">${ico("upload", "s")}<span>${t("imp.importer_bouton")}</span></button><button class="btn primary" data-act="client-nouveau">${ico("plus")}<span>${t("clients.nouveau")}</span></button>` : html`<button class="btn primary" data-act="client-nouveau">${ico("plus")}<span>${t("clients.nouveau")}</span></button>`,
  async monter(el) {
    zone = el; actif = true; Object.assign(F, { q: "", deb: false });
    mount(el, html`<div class="outils"><div id="seg-deb">${segDeb()}</div>
      <label class="cherche">${ico("search", "s")}<input type="search" data-input="clients-q" placeholder="${t("clients.chercher")}" aria-label="${t("clients.chercher")}"></label></div>
      <div class="liste" id="liste-clients"></div><div class="plus" id="plus-clients" hidden><button class="btn" data-act="plus-clients">${t("commun.voir_plus")}</button></div>`);
    await charger();
  },
  detruire() { actif = false; },
};
const segDeb = () => seg("clients-deb", [["0", t("clients.tous")], ["1", t("clients.qui_doivent")]], F.deb ? "1" : "0");
actions["clients-deb"] = (el) => { F.deb = el.dataset.v === "1"; mount($("#seg-deb", zone), segDeb()); charger(); };
saisies["clients-q"] = debounce((el) => { F.q = el.value.trim(); charger(); }, 280);
actions["plus-clients"] = (el) => run(() => charger(true), { btn: el });
actions.client = (el) => ouvrirClient(+el.dataset.id);
actions["client-nouveau"] = () => ouvrirClient();
actions["import-clients"] = () => ouvrirImport("clients", () => actif && charger());
bus.on("donnees-maj", () => { if (actif && zone?.isConnected) charger(); });
bus.on("piece-maj", () => { if (actif && zone?.isConnected) charger(); });

/* ================================================================== fiche client */
let D = null;
export async function ouvrirClient(id) {
  D = { d: drawer({ title: id ? t("clients.fiche") : t("clients.nouveau"), body: squelettes(3), foot: "" }), c: null, pieces: [] };
  if (id) { try { const r = await api.get(`/clients/${id}`); D.c = r.client; D.pieces = r.pieces; } catch (e) { D.d.set(vide(t("err.chargement"), e.message)); return; } }
  dessiner();
}
function dessiner() {
  const c = D.c, pays = (S.meta?.pays || []).map((p) => ({ code: p.code, nom: nomPays(p.code) })).sort((a, b) => a.nom.localeCompare(b.nom, getLang()));
  if (c) D.d.title(c.nom);
  const ouvertes = D.pieces.filter((p) => p.type_piece === "facture" && p.solde > 0 && ["emis", "partiel"].includes(p.statut));
  D.d.set(html`
    ${c ? html`<div class="kpis" style="grid-template-columns:repeat(3,1fr);margin-bottom:20px"><div class="kpi"><span class="lbl">${t("clients.col_du")}</span><span class="val num" style="font-size:22px;${c.solde > 0 ? "color:var(--tampon)" : ""}">${money(c.solde)}</span></div>
      <div class="kpi"><span class="lbl">${t("clients.col_retard")}</span><span class="val num" style="font-size:22px">${money(c.en_retard)}</span></div><div class="kpi"><span class="lbl">${t("clients.col_ca")}</span><span class="val num" style="font-size:22px">${money(c.ca_total)}</span></div></div>
      <div class="row wrap" style="margin-bottom:20px"><button class="btn primary sm" data-act="client-facture">${ico("plus", "s")}${t("clients.nouvelle_facture")}</button>${c.telephone ? html`<a class="btn sm" href="${whatsapp(c.telephone, "")}" target="_blank" rel="noopener">${ico("chat", "s")}WhatsApp</a><a class="btn sm" href="tel:${c.telephone}">${t("clients.appeler")}</a>` : ""}</div>
      ${ouvertes.length ? html`<section class="bloc" style="margin-bottom:22px"><h2>${t("clients.impayes")}</h2>${ouvertes.map((p) => html`<div class="enc"><button class="lien grow" style="text-align:left;text-decoration:none;color:inherit" data-act="piece" data-id="${p.id}"><b class="num">${p.numero}</b> <span class="muted">${dateCourte(p.date_emission)}</span><br><span class="num ${p.en_retard ? "solde-du" : ""}" style="font-weight:650">${money(p.solde, p.devise)}</span> ${p.en_retard ? html`<span class="badge late">${t("st.retard")}</span>` : ""}</button>
        ${p.en_retard ? html`<button class="btn sm" data-act="client-relancer" data-id="${p.id}">${ico("chat", "s")}${t("ventes.relancer")}${p.nb_relances ? ` (${p.nb_relances})` : ""}</button>` : ""}</div>`)}</section>` : ""}` : ""}
    <form id="f-client" class="stack" data-form="client"><fieldset class="stack" style="border:0;padding:0;margin:0" ${peutGerer() || !c ? "" : "disabled"}>
      <label class="field"><span>${t("clients.f_nom")} *</span><input name="nom" required maxlength="150" value="${c?.nom || ""}" ${c ? "" : "autofocus"}></label>
      <div class="grid2"><label class="field"><span>${t("clients.f_telephone")}</span><input name="telephone" type="tel" maxlength="30" value="${c?.telephone || ""}" placeholder="+237 6…"></label><label class="field"><span>${t("clients.f_email")}</span><input name="email" type="email" value="${c?.email || ""}"></label></div>
      <div class="grid2"><label class="field"><span>${t("clients.f_contact")}</span><input name="contact" maxlength="150" value="${c?.contact || ""}"></label><label class="field"><span>${t("clients.f_ville")}</span><input name="ville" maxlength="100" value="${c?.ville || ""}"></label></div>
      <div class="grid2"><label class="field"><span>${t("clients.f_pays")}</span><select name="pays"><option value=""></option>${pays.map((p) => html`<option value="${p.code}" ${c?.pays === p.code ? "selected" : ""}>${p.nom}</option>`)}</select></label><label class="field"><span>${t("clients.f_fiscal")}</span><input name="numero_fiscal" maxlength="60" value="${c?.numero_fiscal || ""}"></label></div>
      <label class="field"><span>${t("clients.f_adresse")}</span><input name="adresse" maxlength="255" value="${c?.adresse || ""}"></label>
      <label class="field"><span>${t("clients.f_notes")}</span><textarea name="notes" rows="2">${c?.notes || ""}</textarea></label></fieldset></form>
    ${D.pieces.length ? html`<section class="bloc" style="margin-top:26px"><h2>${t("clients.historique")}</h2>${D.pieces.slice(0, 15).map((p) => html`<button class="ligne" style="grid-template-columns:minmax(0,1fr) auto auto;padding-left:6px" data-act="piece" data-id="${p.id}"><span><span class="titre num">${p.numero}</span><span class="sous">${dateCourte(p.date_emission)}</span></span><span class="num" style="font-weight:600">${money(p.total, p.devise)}</span>${celluleStatut(p)}</button>`)}</section>` : ""}`,
  peutGerer() || !c ? html`${c ? html`<button class="btn danger" data-act="client-suppr">${t("commun.supprimer")}</button>` : ""}<button class="btn primary" type="submit" form="f-client">${t("commun.enregistrer")}</button>` : html``);
}
formulaires.client = (f) => run(async () => {
  const d = nettoyer(donnees(f));
  if (D.c) { D.c = { ...D.c, ...(await api.patch(`/clients/${D.c.id}`, d)) }; D.d.title(D.c.nom); toast(t("commun.enregistre")); }
  else { await api.post("/clients", d); D.d.close(); toast(t("clients.cree")); }
  bus.emit("donnees-maj");
}, { btn: document.querySelector('[form="f-client"]') });
actions["client-suppr"] = async (el) => { if (!(await confirmer(t("clients.suppr_confirm"), { danger: true }))) return; run(async () => { await api.del(`/clients/${D.c.id}`); D.d.close(); bus.emit("donnees-maj"); toast(t("commun.supprime")); }, { btn: el }); };
actions["client-facture"] = () => { const c = D.c; D.d.close(); import("./ventes.js").then((m) => m.ouvrirComposeur({ type: "facture", client: c })); };
actions["client-relancer"] = (el) => import("./ventes.js").then((m) => m.relancerPiece(+el.dataset.id));
