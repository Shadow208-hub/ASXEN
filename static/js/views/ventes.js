// Ventes : liste des factures / devis / avoirs, détail d'une pièce, composeur, encaissement, partage.
import { $, S, UserError, quand, ouvrirExterne, actions, api, arrondi, bus, celluleStatut, combo, confirmer, dateCourte, dateLongue, debounce, donnees, drawer, esc, formulaires, html, ico, iso, modal, money, mount, nombreSaisi, num, ouvrirPdf, peut, peutGerer, raw, run, saisies, seg, squelettes, t, toast, vide, whatsapp, ApiError } from "../core.js";

const F = { type: "", statut: "", q: "" };
let decalage = 0, total = 0, actif = false, zone = null;
const LIMITE = 50;
const PRESETS = { en_retard: { type: "facture", statut: "en_retard" }, devis: { type: "devis", statut: "emis" }, brouillon: { type: "", statut: "brouillon" }, a_encaisser: { type: "facture", statut: "a_encaisser" } };

const typeLabel = (x) => t(`type.${x}`);

function ligne(p) {
  return html`<button class="ligne pieces" data-type="${p.type_piece}" data-act="piece" data-id="${p.id}">
    <span class="a-num"><span class="titre num">${p.numero || t("st.brouillon")}</span><span class="sous">${typeLabel(p.type_piece)}</span></span>
    <span class="a-client"><span class="titre">${p.client_nom || t("ventes.comptoir")}</span>${p.type_piece === "facture" && p.date_echeance && p.solde > 0 ? html`<span class="sous ${p.en_retard ? "solde-du" : ""}">${t("ventes.echeance", { d: dateCourte(p.date_echeance) })}</span>` : ""}</span>
    <span class="a-date muted num">${dateCourte(p.date_emission)}</span>
    <span class="a-total montant num">${money(p.total, p.devise)}${p.type_piece === "facture" && p.solde > 0 && p.montant_paye > 0 ? html`<span class="sous">${t("ventes.reste", { m: money(p.solde, p.devise) })}</span>` : ""}</span>
    <span class="a-statut">${celluleStatut(p)}</span></button>`;
}

async function charger(ajout = false) {
  if (!ajout) { decalage = 0; mount($("#liste-pieces", zone), squelettes(5)); }
  const r = await api.get("/pieces", { type_piece: F.type, statut: F.statut, q: F.q, limite: LIMITE, decalage });
  total = r.total;
  const cible = $("#liste-pieces", zone);
  if (!cible) return;
  if (!ajout && !r.items.length) {
    mount(cible, vide(t("ventes.vide_titre"), F.q || F.type || F.statut ? t("ventes.vide_filtre") : t("ventes.vide_texte"),
      F.q || F.type || F.statut ? html`<button class="btn" data-act="reinit-filtres">${t("commun.reinitialiser")}</button>` : html`<button class="btn primary" data-act="nouvelle-piece" data-type="facture">${t("ventes.creer_facture")}</button>`));
    $("#plus-pieces", zone).hidden = true;
    return;
  }
  const rows = r.items.map(ligne).map((x) => x.s).join("");
  if (ajout) cible.insertAdjacentHTML("beforeend", rows);
  else mount(cible, html`<div class="ligne pieces tete" aria-hidden="true"><span>${t("ventes.col_numero")}</span><span>${t("ventes.col_client")}</span><span>${t("ventes.col_date")}</span><span class="right">${t("ventes.col_total")}</span><span>${t("ventes.col_statut")}</span></div>${raw(rows)}`);
  decalage += r.items.length;
  $("#plus-pieces", zone).hidden = decalage >= total;
}

let onglet = "documents";
const actionsOnglet = () => onglet === "commandes"
  ? (peut("commandes.ecrire") ? html`<button class="btn primary" data-act="commande-nouvelle" data-sens="client">${ico("plus")}<span>${t("cmd.nouvelle_client")}</span></button>` : html``)
  : html`<button class="btn primary" data-act="nouvelle-piece" data-type="facture">${ico("plus")}<span>${t("ventes.nouvelle")}</span></button>`;
actions["ventes-onglet"] = (el) => {
  onglet = el.dataset.o;
  history.replaceState(null, "", onglet === "commandes" ? "#/ventes/commandes" : "#/ventes");
  zone.querySelectorAll("[role=tab]").forEach((b) => b.setAttribute("aria-selected", String(b === el)));
  dessinerOnglet();
};
async function dessinerOnglet() {
  const c = $("#ventes-corps", zone);
  mount($("#top-actions"), actionsOnglet());
  if (onglet === "commandes") {
    mount(c, squelettes(4));
    try { (await import("./commandes.js")).montrerCommandes(c, "client"); } catch (e) { mount(c, vide(t("err.chargement"), e.message)); }
    return;
  }
  mount(c, html`
      <div class="outils">
        <div id="seg-type">${segType()}</div>
        <select data-change="filtre-statut" aria-label="${t("ventes.col_statut")}" style="width:auto">${[["", t("ventes.tous_statuts")], ["a_encaisser", t("st.a_encaisser")], ["en_retard", t("st.retard")], ["paye", t("st.paye")], ["brouillon", t("st.brouillon")], ["emis", t("st.envoye")], ["annule", t("st.annule")]].map(([v, l]) => html`<option value="${v}" ${v === F.statut ? "selected" : ""}>${l}</option>`)}</select>
        <label class="cherche">${ico("search", "s")}<input type="search" data-input="filtre-q" placeholder="${t("ventes.chercher")}" value="${F.q}" aria-label="${t("ventes.chercher")}"></label>
      </div>
      <div class="liste" id="liste-pieces"></div>
      <div class="plus" id="plus-pieces" hidden><button class="btn" data-act="plus-pieces">${t("commun.voir_plus")}</button></div>`);
  await charger();
}

export default {
  titre: () => t("nav.ventes"),
  actions: () => html``,
  async monter(el, params) {
    zone = el; actif = true;
    onglet = params[0] === "commandes" && peut("commandes.lire") ? "commandes" : "documents";
    Object.assign(F, { type: "", statut: "", q: "" }, PRESETS[params[0]] || {});
    mount(el, html`<div class="onglets" role="tablist">${["documents", "commandes"].map((o) => html`<button role="tab" data-act="ventes-onglet" data-o="${o}" aria-selected="${String(o === onglet)}">${t(`ventes.onglet_${o}`)}</button>`)}</div><div id="ventes-corps"></div>`);
    await dessinerOnglet();
  },
  detruire() { actif = false; },
};
const segType = () => seg("filtre-type", [["", t("ventes.tout")], ["facture", t("type.factures")], ["devis", t("type.devis_pl")], ["avoir", t("type.avoirs")]], F.type);
actions["filtre-type"] = (el) => { F.type = el.dataset.v; mount($("#seg-type", zone), segType()); charger(); };
saisies["filtre-statut"] = (el) => { F.statut = el.value; charger(); };
saisies["filtre-q"] = debounce((el) => { F.q = el.value.trim(); charger(); }, 280);
actions["reinit-filtres"] = () => { Object.assign(F, { type: "", statut: "", q: "" }); location.hash = "#/ventes"; import("../main.js").then((m) => m.rafraichirVue()); };
actions["plus-pieces"] = (el) => run(() => charger(true), { btn: el });
actions.piece = (el) => ouvrirPiece(+el.dataset.id);
actions["nouvelle-piece"] = (el) => ouvrirComposeur({ type: el.dataset.type || "facture" });
bus.on("piece-maj", () => { if (actif && onglet === "documents" && zone?.isConnected && $("#liste-pieces", zone)) charger(); });

/* ================================================================== détail d'une pièce */
let det = null;      // { d: contrôleur de tiroir, p: pièce }

export async function ouvrirPiece(id) {
  det = { d: drawer({ title: t("ventes.piece"), body: squelettes(4), foot: "", large: true }), p: null };
  await rafraichirDetail(id);
}
async function rafraichirDetail(id) {
  try { det.p = await api.get(`/pieces/${id}`); } catch (e) { det.d.set(vide(t("err.chargement"), e.message)); return; }
  dessinerDetail();
}
function dessinerDetail() {
  const p = det.p, cur = p.devise, ouverte = ["emis", "partiel"].includes(p.statut);
  const tampon = p.statut === "paye" && p.type_piece === "facture" ? html`<span class="tampon">${t("st.paye")}</span>` : p.statut === "annule" ? html`<span class="tampon rouge">${t("st.annule")}</span>` : p.statut === "refuse" ? html`<span class="tampon rouge">${t("st.refuse")}</span>` : "";
  const ht = p.sous_total, tva = p.total_tva;
  const pasBrouillon = p.statut !== "brouillon";
  det.d.title(`${typeLabel(p.type_piece)} ${p.numero || ""}`.trim());
  const gestion = peutGerer();
  const corps = html`
    <div class="entete-piece">${tampon}
      <div class="row">${celluleStatut(p)}${p.type_piece === "facture" && p.en_retard ? html`<span class="muted">${t("ventes.jours_retard", { n: Math.max(1, Math.round((Date.now() - new Date(p.date_echeance)) / 864e5)) })}</span>` : ""}</div>
      <div class="num-piece num">${p.numero || t("st.brouillon")}</div>
      <div class="total-piece num">${money(p.total, cur)}</div>
      <div class="muted">${p.client_id ? html`<button class="lien" data-act="client-depuis-piece" data-id="${p.client_id}">${p.client_nom}</button>` : p.client_nom || t("ventes.comptoir")} · ${dateLongue(p.date_emission)}${p.date_echeance ? ` · ${p.type_piece === "devis" ? t("ventes.valable") : t("ventes.echeance_label")} ${dateCourte(p.date_echeance)}` : ""}</div>
      ${cur !== S.ent.devise ? html`<small class="muted">${t("ventes.taux", { c: cur, d: S.ent.devise, t: num(p.taux_change, 6) })}</small>` : ""}
    </div>
    <table class="lignes-doc"><thead><tr><th>${t("compo.designation")}</th><th class="r">${t("compo.qte")}</th><th class="r">${t("compo.prix")}</th><th class="r">${t("compo.total_ttc")}</th></tr></thead>
      <tbody>${p.lignes.map((l) => html`<tr><td>${l.designation}${l.remise_pct > 0 ? html`<br><small class="muted">−${num(l.remise_pct, 1)} %</small>` : ""}${l.tva_taux > 0 ? html`<small class="faint"> · TVA ${num(l.tva_taux, 2)} %</small>` : ""}</td><td class="r num">${num(l.quantite, 3)}${l.unite ? ` ${l.unite}` : ""}</td><td class="r num">${money(l.prix_unitaire, cur)}</td><td class="r num">${money(l.total_ttc, cur)}</td></tr>`)}</tbody></table>
    <div class="totaux num"><div><span class="muted">${t("compo.sous_total")}</span><span>${money(ht, cur)}</span></div>${tva > 0 ? html`<div><span class="muted">${t("compo.tva")}</span><span>${money(tva, cur)}</span></div>` : ""}
      <div class="gros"><span>${t("compo.total_ttc")}</span><span>${money(p.total, cur)}</span></div>
      ${p.type_piece !== "devis" && pasBrouillon ? html`<div><span class="muted">${t("ventes.paye")}</span><span>${money(p.montant_paye, cur)}</span></div><div style="${p.solde > 0 ? "color:var(--tampon);font-weight:650" : ""}"><span>${t("ventes.solde")}</span><span>${money(p.solde, cur)}</span></div>` : ""}</div>
    ${p.encaissements.length ? html`<h3 style="margin:22px 0 6px;font-size:15px">${t("ventes.encaissements")}</h3>${p.encaissements.map((e) => html`<div class="enc ${e.annule ? "annule" : ""}"><span class="grow"><b class="num">${money(e.montant, cur)}</b> <span class="muted">${e.avoir_piece_id ? t("ventes.par_avoir") : t(`mode.${e.mode}`)}</span><br><small class="faint">${dateCourte(e.date_paiement)}${e.reference ? ` · ${e.reference}` : ""}</small></span>${!e.annule && !e.avoir_piece_id && gestion && p.statut !== "annule" ? html`<button class="btn sm ghost danger" data-act="annuler-enc" data-id="${e.id}">${t("ventes.annuler_enc")}</button>` : ""}</div>`)}` : ""}
    ${p.notes ? html`<p class="muted" style="margin-top:18px;white-space:pre-wrap">${p.notes}</p>` : ""}
    <div class="row wrap" style="margin-top:22px">
      ${pasBrouillon && p.statut !== "annule" ? html`<button class="btn sm" data-act="piece-pdf">${ico("file", "s")}${t("ventes.pdf")}</button>` : ""}
      ${p.type_piece === "facture" && ["emis", "partiel", "paye"].includes(p.statut) && gestion ? html`<button class="btn sm" data-act="piece-avoir">${ico("undo", "s")}${t("ventes.creer_avoir")}</button>` : ""}
      ${["emis", "partiel", "paye", "accepte"].includes(p.statut) && gestion ? html`<button class="btn sm danger" data-act="piece-annuler">${t("ventes.annuler_piece")}</button>` : ""}
      ${p.statut === "brouillon" && p.type_piece !== "avoir" ? html`<button class="btn sm" data-act="piece-modifier">${ico("edit", "s")}${t("commun.modifier")}</button>` : ""}
      ${p.source_piece_id ? html`<button class="btn sm ghost" data-act="piece" data-id="${p.source_piece_id}">${t("ventes.voir_source")}</button>` : ""}
    </div>`;
  let pied = html``;
  if (p.statut === "brouillon") pied = html`<button class="btn danger" data-act="piece-supprimer">${t("commun.supprimer")}</button><button class="btn primary" data-act="piece-emettre">${t("ventes.emettre")}</button>`;
  else if (p.type_piece === "facture" && ouverte) pied = html`${p.en_retard ? html`<button class="btn" data-act="piece-partager" data-genre="relance">${ico("chat", "s")}${t("ventes.relancer")}</button>` : html`<button class="btn" data-act="piece-partager" data-genre="envoi">${ico("send", "s")}${t("ventes.envoyer")}</button>`}<button class="btn primary" data-act="piece-encaisser">${ico("check", "s")}${t("ventes.encaisser")}</button>`;
  else if (p.type_piece === "facture" && p.statut === "paye") pied = html`<button class="btn" data-act="piece-partager" data-genre="envoi">${ico("send", "s")}${t("ventes.envoyer_recu")}</button>`;
  else if (p.type_piece === "devis" && p.statut === "emis") pied = html`<button class="btn" data-act="piece-partager" data-genre="envoi">${ico("send", "s")}${t("ventes.envoyer")}</button><button class="btn danger" data-act="devis-refuser">${t("ventes.refuser")}</button><button class="btn primary" data-act="devis-accepter">${t("ventes.accepter")}</button>`;
  else if (p.type_piece === "devis" && p.statut === "accepte") pied = html`<button class="btn primary" data-act="devis-convertir">${t("ventes.convertir")}</button>`;
  else if (p.type_piece === "avoir" && p.statut === "emis") pied = html`<button class="btn" data-act="piece-partager" data-genre="envoi">${ico("send", "s")}${t("ventes.envoyer")}</button>`;
  det.d.set(corps, pied);
}
const apresAction = (p) => { det.p = p; dessinerDetail(); bus.emit("piece-maj"); };
const agir = (el, fn, ok) => run(async () => apresAction(await fn()), { btn: el, ok });
actions["client-depuis-piece"] = (el) => import("./clients.js").then((m) => m.ouvrirClient(+el.dataset.id));
actions["piece-emettre"] = (el) => agir(el, () => api.post(`/pieces/${det.p.id}/emettre`), t("ventes.emise"));
actions["piece-pdf"] = (el) => run(() => ouvrirPdf(det.p), { btn: el });
actions["devis-accepter"] = (el) => agir(el, () => api.post(`/pieces/${det.p.id}/accepter`), t("ventes.devis_accepte"));
actions["devis-refuser"] = (el) => agir(el, () => api.post(`/pieces/${det.p.id}/refuser`));
actions["devis-convertir"] = (el) => run(async () => { const f = await api.post(`/pieces/${det.p.id}/convertir`, undefined, { emettre: "true" }); bus.emit("piece-maj"); toast(t("ventes.converti")); await rafraichirDetail(f.id); }, { btn: el });
actions["piece-avoir"] = async (el) => { if (!(await confirmer(t("ventes.avoir_confirm"), { ok: t("ventes.creer_avoir") }))) return; run(async () => { const a = await api.post(`/pieces/${det.p.id}/avoir`); bus.emit("piece-maj"); toast(t("ventes.avoir_cree")); await rafraichirDetail(a.id); }, { btn: el }); };
actions["piece-annuler"] = async (el) => { if (!(await confirmer(t("ventes.annuler_confirm"), { danger: true, ok: t("ventes.annuler_piece") }))) return; agir(el, () => api.post(`/pieces/${det.p.id}/annuler`), t("ventes.annulee")); };
actions["annuler-enc"] = async (el) => { if (!(await confirmer(t("ventes.annuler_enc_confirm"), { danger: true }))) return; agir(el, () => api.del(`/pieces/${det.p.id}/encaissements/${el.dataset.id}`).then(() => api.get(`/pieces/${det.p.id}`))); };
actions["piece-supprimer"] = async (el) => { if (!(await confirmer(t("ventes.supprimer_confirm"), { danger: true }))) return; run(async () => { await api.del(`/pieces/${det.p.id}`); det.d.close(); bus.emit("piece-maj"); toast(t("commun.supprime")); }, { btn: el }); };
actions["piece-modifier"] = () => { const p = det.p; det.d.close(); ouvrirComposeur({ piece: p }); };

/* ---- encaisser ---- */
actions["piece-encaisser"] = () => {
  const p = det.p, modes = ["especes", "mobile_money", "carte", "virement", "cheque", "autre"];
  const m = modal({ title: t("ventes.encaisser"), body: html`<form class="stack" data-form="enc" id="f-enc">
    <label class="field"><span>${t("ventes.montant")}</span><input name="montant" inputmode="decimal" value="${arrondi(p.solde, 3)}" required autofocus></label>
    <div class="field"><span>${t("ventes.mode")}</span><div class="puces">${modes.map((k, i) => html`<button type="button" class="puce-choix" data-act="enc-mode" data-v="${k}" aria-pressed="${String(i === 0)}">${t(`mode.${k}`)}</button>`)}</div><input type="hidden" name="mode" value="especes"></div>
    <div class="grid2"><label class="field"><span>${t("ventes.date")}</span><input type="date" name="date_paiement" value="${iso()}"></label><label class="field"><span>${t("ventes.reference")}</span><input name="reference" maxlength="120" placeholder="${t("ventes.reference_ph")}"></label></div>
  </form>`, actionsHtml: html`<button class="btn" data-act="fermer">${t("commun.annuler")}</button><button class="btn primary" type="submit" form="f-enc">${t("ventes.encaisser")}</button>` });
  det.modale = m;
};
actions["enc-mode"] = (el) => { const f = el.closest("form"); f.elements.mode.value = el.dataset.v; f.querySelectorAll(".puce-choix").forEach((b) => b.setAttribute("aria-pressed", String(b === el))); };
formulaires.enc = (f) => run(async () => {
  const d = donnees(f);
  const p = await api.post(`/pieces/${det.p.id}/encaissements`, { montant: nombreSaisi(d.montant), mode: d.mode, date_paiement: d.date_paiement || undefined, reference: d.reference || undefined });
  det.modale?.close();
  apresAction(p);
  toast(p.statut === "paye" ? t("ventes.solde_ok") : t("ventes.encaisse_ok"));
}, { btn: f.querySelector("[type=submit]") || document.querySelector('[form="f-enc"]') });

/* ---- partager / relancer ---- */
actions["piece-partager"] = (el) => run(async () => {
  const genre = el.dataset.genre, p = det.p;
  const msg = await api.get(`/pieces/${p.id}/message`, { genre });
  const dernier = msg.whatsapp_api ? (await api.get(`/pieces/${p.id}/messages-whatsapp`).catch(() => []))[0] : null;
  const m = modal({ title: genre === "relance" ? t("ventes.relancer") : t("ventes.envoyer"), body: html`<div class="stack s">
    <label class="field"><span>${t("ventes.message")}</span><textarea id="msg-texte" rows="6" ${msg.whatsapp_modele ? "readonly" : ""}>${msg.texte}</textarea></label>
    ${msg.telephone ? "" : html`<small class="muted">${t("ventes.pas_de_tel")}</small>`}
    <small class="muted">${t(msg.whatsapp_api ? (msg.whatsapp_modele ? "ventes.wa_modele_aide" : "ventes.wa_api_aide") : "ventes.wa_lien_aide")}</small>
    ${dernier ? html`<small class="muted">${t("ventes.wa_dernier", { s: t(`ventes.wa_st_${dernier.statut}`), d: quand(dernier.date) })}${dernier.statut === "echec" && dernier.erreur ? ` (${dernier.erreur})` : ""}</small>` : ""}</div>`,
  actionsHtml: html`<button class="btn" data-act="partage-lien">${ico("link", "s")}${t("ventes.copier_lien")}</button><button class="btn" data-act="partage-email" data-genre="${genre}">${ico("mail", "s")}${t("ventes.email")}</button><button class="btn primary" data-act="partage-wa" data-genre="${genre}">${ico("chat", "s")}WhatsApp</button>` });
  det.partage = { m, msg };
}, { btn: el });
actions["partage-lien"] = async () => { try { await navigator.clipboard.writeText(det.partage.msg.url || $("#msg-texte").value); toast(t("ventes.lien_copie")); } catch { toast(t("err.inconnue"), "err"); } };
actions["partage-wa"] = (el) => run(async () => {
  const { msg, m } = det.partage, genre = el.dataset.genre, texte = $("#msg-texte").value;
  if (msg.whatsapp_api) {                                    // envoi direct par l'API WhatsApp Business ; sinon (ou si elle est indisponible) on ouvre WhatsApp avec le message prêt
    try {
      await api.post(`/pieces/${det.p.id}/whatsapp`, { genre, texte });
      m.close(); toast(t("ventes.wa_envoye")); bus.emit("piece-maj");
      return;
    } catch (e) {
      if (!(e instanceof ApiError && e.repli)) throw e;
      toast(t("ventes.wa_repli"));
    }
  }
  ouvrirExterne(whatsapp(msg.telephone, texte));
  if (genre === "relance") api.post(`/pieces/${det.p.id}/relance`).then(() => bus.emit("piece-maj")).catch(() => {});
  m.close();
}, { btn: el });
actions["partage-email"] = (el) => run(async () => { await api.post(`/pieces/${det.p.id}/envoyer-email`, undefined, { genre: el.dataset.genre }); det.partage.m.close(); toast(t("ventes.email_envoye")); bus.emit("piece-maj"); }, { btn: el });

/* ================================================================== composeur */
let C = null;     // état du composeur
let compo = null; // tiroir

const ligneVide = () => ({ produit_id: null, designation: "", quantite: "1", prix_unitaire: "", remise_pct: "0", tva_taux: String(S.ent.tva_defaut ?? 0), unite: null });

export function ouvrirComposeur({ type = "facture", client = null, piece = null } = {}) {
  const delai = S.ent.delai_paiement_jours ?? 30;
  const plus = (n) => { const d = new Date(); d.setDate(d.getDate() + n); return iso(d); };
  C = piece ? {
    id: piece.id, type_piece: piece.type_piece, client_id: piece.client_id, client_nom: piece.client_nom || "", devise: piece.devise, date_emission: piece.date_emission, date_echeance: piece.date_echeance || "", notes: piece.notes || "",
    lignes: piece.lignes.map((l) => ({ produit_id: l.produit_id, designation: l.designation, quantite: String(l.quantite), prix_unitaire: String(l.prix_unitaire), remise_pct: String(l.remise_pct), tva_taux: String(l.tva_taux), unite: l.unite })),
  } : {
    id: null, type_piece: type, client_id: client?.id ?? null, client_nom: client?.nom ?? "", devise: S.ent.devise, date_emission: iso(), date_echeance: plus(type === "devis" ? 30 : delai), notes: "", lignes: [ligneVide()],
  };
  compo = drawer({ title: C.id ? t("compo.modifier") : t("compo.nouvelle"), large: true, body: corpsComposeur(), foot: pieds() });
  dessinerLignes();
  majTotaux();
  const champClient = $("#compo-client", compo.el), noteClient = champClient.closest("label").querySelector("small");
  combo(champClient, {
    chercher: (q) => api.get("/clients", { q, limite: 8 }).then((r) => r.items),
    afficher: (c) => `<span>${esc(c.nom)}</span><span class="muted">${esc(c.telephone || c.ville || "")}</span>`,
    choisir: (c, input) => { C.client_id = c.id; C.client_nom = c.nom; input.value = c.nom; noteClient.textContent = t("compo.client_lie"); },
  });
  champClient.addEventListener("input", () => { if (C.client_id && champClient.value.trim() !== C.client_nom) { C.client_id = null; noteClient.textContent = t("compo.client_libre"); } });
}
const pieds = () => html`<button class="btn" data-act="compo-enregistrer" data-emettre="0">${t("compo.brouillon")}</button><button class="btn primary" data-act="compo-enregistrer" data-emettre="1">${t("compo.emettre")}</button>`;

function corpsComposeur() {
  const devises = S.meta?.devises?.map((d) => d.code) || [S.ent.devise];
  return html`<div class="stack">
    <div class="row between wrap">
      ${C.id ? html`<b>${typeLabel(C.type_piece)}</b>` : html`<div class="carbone" role="group">${["facture", "devis"].map((k) => html`<button type="button" data-act="compo-type" data-t="${k}" aria-pressed="${String(k === C.type_piece)}">${typeLabel(k)}</button>`)}</div>`}
      <label class="row"><span class="muted">${t("compo.devise")}</span><select data-change="compo-devise" style="width:auto">${devises.map((c) => html`<option ${c === C.devise ? "selected" : ""}>${c}</option>`)}</select></label>
    </div>
    <label class="field"><span>${t("compo.client")}</span><input id="compo-client" value="${C.client_nom}" placeholder="${t("compo.client_ph")}" autocomplete="off"><small>${C.client_id ? t("compo.client_lie") : t("compo.client_libre")}</small></label>
    <div class="grid2 garde"><label class="field"><span>${t("compo.date")}</span><input type="date" data-input="compo-champ" data-k="date_emission" value="${C.date_emission}"></label>
      <label class="field"><span>${C.type_piece === "devis" ? t("ventes.valable") : t("ventes.echeance_label")}</span><input type="date" data-input="compo-champ" data-k="date_echeance" value="${C.date_echeance}"></label></div>
    <div class="editeur" id="editeur"></div>
    <button class="btn block" data-act="compo-ajouter-ligne">${ico("plus", "s")}${t("compo.ajouter_ligne")}</button>
    <div class="totaux num" id="compo-totaux"></div>
    <label class="field"><span>${t("compo.notes")}</span><textarea data-input="compo-champ" data-k="notes" rows="2">${C.notes}</textarea></label>
  </div>`;
}

function dessinerLignes() {
  const cur = C.devise;
  mount($("#editeur", compo.el), html`${C.lignes.map((l, i) => html`<div class="ed-ligne" data-i="${i}">
    <div class="nom"><input data-input="compo-ligne" data-k="designation" value="${l.designation}" placeholder="${t("compo.designation_ph")}" aria-label="${t("compo.designation")}" ${i === 0 && !l.designation ? "autofocus" : ""}></div>
    <input data-input="compo-ligne" data-k="quantite" inputmode="decimal" value="${l.quantite}" aria-label="${t("compo.qte")}" placeholder="${t("compo.qte")}">
    <input data-input="compo-ligne" data-k="prix_unitaire" inputmode="decimal" value="${l.prix_unitaire}" aria-label="${t("compo.prix_ht")}" placeholder="${t("compo.prix_ht")}">
    <input data-input="compo-ligne" data-k="remise_pct" inputmode="decimal" value="${l.remise_pct}" aria-label="${t("compo.remise")}" placeholder="${t("compo.remise")}">
    <input data-input="compo-ligne" data-k="tva_taux" inputmode="decimal" value="${l.tva_taux}" aria-label="${t("compo.tva_pct")}" placeholder="${t("compo.tva_pct")}">
    <button class="btn icon sm ghost" data-act="compo-suppr-ligne" aria-label="${t("commun.supprimer")}" ${C.lignes.length === 1 ? "disabled" : ""}>${ico("x", "s")}</button>
    <span class="tot num muted" data-tot="${i}"></span></div>`)}
    <div class="row muted" style="font-size:12px;gap:6px"><span class="grow">${t("compo.legende")}</span></div>`);
  compo.el.querySelectorAll(".ed-ligne").forEach((ligneEl) => {
    const i = +ligneEl.dataset.i;
    combo($(".nom input", ligneEl), {
      chercher: (q) => (q.length < 1 ? [] : api.get("/produits", { q, limite: 8 }).then((r) => r.items)),
      afficher: (p) => `<span>${esc(p.nom)}</span><span class="muted num">${esc(money(p.prix_vente, cur))}</span>`,
      choisir: (p) => { Object.assign(C.lignes[i], { produit_id: p.id, designation: p.nom, prix_unitaire: String(p.prix_vente), tva_taux: String(p.tva ?? S.ent.tva_defaut ?? 0), unite: p.unite }); dessinerLignes(); majTotaux(); },
    });
  });
  majTotaux();
}

function calcul() {
  const cur = C.devise, d = (S.meta?.devises?.find((x) => x.code === cur)?.decimales) ?? 2;
  let ht = 0, tva = 0;
  const lignes = C.lignes.map((l) => {
    const q = nombreSaisi(l.quantite), p = nombreSaisi(l.prix_unitaire), r = nombreSaisi(l.remise_pct), tx = nombreSaisi(l.tva_taux);
    const lht = arrondi(q * p * (1 - r / 100), d), ltva = arrondi((lht * tx) / 100, d);
    ht += lht; tva += ltva;
    return lht + ltva;
  });
  return { ht: arrondi(ht, d), tva: arrondi(tva, d), ttc: arrondi(ht + tva, d), lignes };
}
function majTotaux() {
  if (!compo?.el.isConnected) return;
  const c = calcul(), cur = C.devise;
  c.lignes.forEach((v, i) => { const e = compo.el.querySelector(`[data-tot="${i}"]`); if (e) e.textContent = money(v, cur); });
  const z = $("#compo-totaux", compo.el);
  if (z) mount(z, html`<div><span class="muted">${t("compo.sous_total")}</span><span>${money(c.ht, cur)}</span></div>${c.tva > 0 ? html`<div><span class="muted">${t("compo.tva")}</span><span>${money(c.tva, cur)}</span></div>` : ""}<div class="gros"><span>${t("compo.total_ttc")}</span><span>${money(c.ttc, cur)}</span></div>`);
}
saisies["compo-champ"] = (el) => { C[el.dataset.k] = el.value; };
saisies["compo-ligne"] = (el) => { const i = +el.closest(".ed-ligne").dataset.i; C.lignes[i][el.dataset.k] = el.value; if (el.dataset.k === "designation") C.lignes[i].produit_id = null; majTotaux(); };
saisies["compo-devise"] = (el) => { C.devise = el.value; dessinerLignes(); };
actions["compo-type"] = (el) => { C.type_piece = el.dataset.t; compo.el.querySelectorAll("[data-act=compo-type]").forEach((b) => b.setAttribute("aria-pressed", String(b === el))); const d = new Date(); d.setDate(d.getDate() + (C.type_piece === "devis" ? 30 : S.ent.delai_paiement_jours ?? 30)); C.date_echeance = iso(d); const champ = compo.el.querySelector('[data-k="date_echeance"]'); if (champ) { champ.value = C.date_echeance; champ.closest("label").firstElementChild.textContent = C.type_piece === "devis" ? t("ventes.valable") : t("ventes.echeance_label"); } };
actions["compo-ajouter-ligne"] = () => { C.lignes.push(ligneVide()); dessinerLignes(); compo.el.querySelector(".ed-ligne:last-of-type .nom input")?.focus(); };
actions["compo-suppr-ligne"] = (el) => { if (C.lignes.length > 1) { C.lignes.splice(+el.closest(".ed-ligne").dataset.i, 1); dessinerLignes(); } };

actions["compo-enregistrer"] = (el) => run(async () => {
  const input = $("#compo-client", compo.el);
  const libre = input.value.trim();
  if (C.client_id && libre !== C.client_nom) C.client_id = null;           // texte modifié → plus lié au client choisi
  const lignes = C.lignes.filter((l) => l.designation.trim() || l.produit_id).map((l) => ({
    produit_id: l.produit_id || undefined, designation: l.designation.trim() || undefined, quantite: nombreSaisi(l.quantite) || 1, unite: l.unite || undefined,
    prix_unitaire: l.prix_unitaire === "" ? undefined : nombreSaisi(l.prix_unitaire), remise_pct: nombreSaisi(l.remise_pct), tva_taux: l.tva_taux === "" ? undefined : nombreSaisi(l.tva_taux),
  }));
  if (!lignes.length) throw new UserError(t("compo.aucune_ligne"));
  const base = { client_id: C.client_id || undefined, client_nom: C.client_id ? undefined : libre || undefined, devise: C.devise, date_emission: C.date_emission, date_echeance: C.date_echeance || undefined, notes: C.notes || undefined, lignes };
  const emettre = el.dataset.emettre === "1";
  let p;
  if (C.id) { p = await api.patch(`/pieces/${C.id}`, base); if (emettre) p = await api.post(`/pieces/${p.id}/emettre`); }
  else p = await api.post("/pieces", { ...base, type_piece: C.type_piece, emettre });
  compo.close();
  bus.emit("piece-maj");
  toast(emettre ? t("ventes.emise") : t("compo.brouillon_ok"));
  ouvrirPiece(p.id);
}, { btn: el });

/** Ouvre une facture et propose directement le message de relance (depuis la fiche client). */
export async function relancerPiece(id) {
  await ouvrirPiece(id);
  actions["piece-partager"]({ dataset: { genre: "relance" }, setAttribute() {}, removeAttribute() {} });
}
