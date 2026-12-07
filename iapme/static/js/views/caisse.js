// Caisse : catalogue tactile + scan, ticket qui se remplit, encaissement en deux gestes. Fonctionne hors ligne (file + clé d'idempotence).
import { $, S, actions, ouvrirExterne, api, ApiError, arrondi, bus, combo, dec, esc, formulaires, html, ico, iso, money, mount, nombreSaisi, num, ouvrirPdf, raw, run, saisies, store, t, toast, uid, whatsapp, UserError, vide } from "../core.js";
import { empiler, synchroniser } from "../offline.js";

const P = { produits: [], total: 0, vue: [], q: "", cat: "", panier: [], mode: "especes", recu: "", client: null, credit: false, ouvert: false, dernier: null, cle: null, hors: false, clientTexte: "", entrepots: [], entrepot: null };
let racine = null, clavier = null;
const sans = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
const tvaDe = (p) => Number(p.tva ?? S.ent.tva_defaut ?? 0);

/* ------------------------------------------------------------------ calculs (mêmes règles que le serveur : arrondi par ligne) */
function calcul() {
  const d = dec();
  let ht = 0, tva = 0, articles = 0;
  const lignes = P.panier.map((l) => {
    const lht = arrondi(l.qte * l.pu, d), ltva = arrondi((lht * l.tva) / 100, d);
    ht += lht; tva += ltva; articles += l.qte;
    return { ...l, ht: lht, ttc: lht + ltva };
  });
  return { lignes, ht: arrondi(ht, d), tva: arrondi(tva, d), total: arrondi(ht + tva, d), articles };
}
const montantRecu = () => (P.recu === "" ? null : nombreSaisi(P.recu));

/* ------------------------------------------------------------------ catalogue */
/** Entrepôts / points de vente : le choix n'apparaît qu'avec plusieurs sites ; la liste est gardée pour l'usage hors ligne. */
async function chargerEntrepots() {
  try { P.entrepots = (await api.get("/entrepots")).items.map(({ id, nom, principal }) => ({ id, nom, principal })); store.set("entrepots", P.entrepots); }
  catch { P.entrepots = store.get("entrepots", []); }
  const memo = store.get("pos_entrepot");
  P.entrepot = P.entrepots.find((e) => e.id === memo)?.id ?? P.entrepots.find((e) => e.principal)?.id ?? null;
}
async function chargerCatalogue() {
  try {
    const r = await api.get("/produits", { limite: 500 });
    P.produits = r.items; P.total = r.total; P.hors = false;
    store.set("catalogue", r.items.slice(0, 1500).map(({ id, nom, prix_vente, tva, stock, code_barres, categorie, unite, suivi_stock, reference, type_produit }) => ({ id, nom, prix_vente, tva, stock, code_barres, categorie, unite, suivi_stock, reference, type_produit })));
  } catch (e) {
    if (e instanceof ApiError && e.status !== 0) throw e;
    P.produits = store.get("catalogue", []); P.total = P.produits.length; P.hors = true;
  }
}
async function filtrer() {
  const q = sans(P.q.trim());
  let liste = P.produits.filter((p) => (!P.cat || p.categorie === P.cat) && (!q || sans(`${p.nom} ${p.reference || ""} ${p.code_barres || ""}`).includes(q)));
  if (q.length >= 2 && P.total > P.produits.length && navigator.onLine) {
    try { const r = await api.get("/produits", { q: P.q.trim(), limite: 60 }); const vus = new Set(liste.map((p) => p.id)); liste = [...liste, ...r.items.filter((p) => !vus.has(p.id))]; } catch { /* catalogue local suffit */ }
  }
  P.vue = liste;
  dessinerTuiles();
}
function dessinerTuiles() {
  const z = $("#tuiles", racine);
  if (!z) return;
  if (!P.vue.length) { mount(z, html`<div style="grid-column:1/-1">${vide(P.produits.length ? t("caisse.aucun_resultat") : t("caisse.catalogue_vide"), P.produits.length ? "" : t("caisse.catalogue_vide_d"), P.produits.length ? "" : html`<a class="btn primary" href="#/stock">${t("caisse.ajouter_produits")}</a>`)}</div>`); return; }
  mount(z, html`${P.vue.slice(0, 120).map((p) => {
    const bas = p.suivi_stock && p.type_produit !== "service" && p.stock <= 0, epuise = bas && !S.ent.stock_negatif;
    const ttc = arrondi(p.prix_vente * (1 + tvaDe(p) / 100));
    return html`<button class="tuile ${bas ? "bas" : ""}" data-act="ajouter" data-id="${p.id}" ${epuise ? "disabled" : ""}><span class="n">${p.nom}</span><span><span class="p num">${money(ttc)}</span><br><span class="s">${p.suivi_stock && p.type_produit !== "service" ? (p.stock <= 0 ? t("caisse.epuise") : t("caisse.en_stock", { n: num(p.stock, 3) })) : t("caisse.service")}</span></span></button>`;
  })}`);
}
function dessinerCategories() {
  const cats = [...new Set(P.produits.map((p) => p.categorie).filter(Boolean))].sort();
  mount($("#cats", racine), cats.length ? html`<button class="puce-choix" data-act="cat" data-v="" aria-pressed="${String(P.cat === "")}">${t("caisse.tout")}</button>${cats.map((c) => html`<button class="puce-choix" data-act="cat" data-v="${c}" aria-pressed="${String(P.cat === c)}">${c}</button>`)}` : "");
}

/* ------------------------------------------------------------------ panier */
function ajouter(p, qte = 1) {
  nouvelleVenteSiBesoin();
  const l = P.panier.find((x) => x.id === p.id);
  if (l) l.qte = arrondi(l.qte + qte, 3);
  else P.panier.push({ id: p.id, nom: p.nom, pu: Number(p.prix_vente), tva: tvaDe(p), qte, unite: p.unite, stock: p.suivi_stock && p.type_produit !== "service" ? Number(p.stock) : null });
  dessinerTicket();
}
function nouvelleVenteSiBesoin() { if (P.dernier) { reinit(); } if (!P.cle) P.cle = uid(); }
function reinit() { Object.assign(P, { panier: [], recu: "", client: null, clientTexte: "", credit: false, dernier: null, cle: null, mode: "especes" }); }
actions.ajouter = (el) => { const p = P.produits.find((x) => x.id === +el.dataset.id) || P.vue.find((x) => x.id === +el.dataset.id); if (p) ajouter(p); };
actions.cat = (el) => { P.cat = el.dataset.v; dessinerCategories(); filtrer(); };
actions["caisse-plus"] = (el) => { const l = P.panier[+el.dataset.i]; l.qte = arrondi(l.qte + 1, 3); dessinerTicket(); };
actions["caisse-moins"] = (el) => { const i = +el.dataset.i, l = P.panier[i]; if (l.qte <= 1) P.panier.splice(i, 1); else l.qte = arrondi(l.qte - 1, 3); dessinerTicket(); };
actions["caisse-sup"] = (el) => { P.panier.splice(+el.dataset.i, 1); dessinerTicket(); };
actions["caisse-vider"] = () => { reinit(); dessinerTicket(); };
saisies["caisse-qte"] = (el) => { const l = P.panier[+el.dataset.i]; const v = nombreSaisi(el.value); if (v > 0) { l.qte = v; majTotaux(); } };
saisies["caisse-recu"] = (el) => { P.recu = el.value; majPaiement(); };
actions["caisse-mode"] = (el) => { P.mode = el.dataset.v; if (P.mode !== "especes") P.recu = ""; dessinerTicket(); };
actions["caisse-credit"] = (el) => { P.credit = !P.credit; if (P.credit) P.recu = ""; dessinerTicket(); };
actions["caisse-exact"] = () => { P.recu = ""; const i = $("#recu", racine); if (i) i.value = ""; majPaiement(); };
actions["ticket-ouvrir"] = () => { P.ouvert = true; $("#ticket-col", racine)?.classList.add("ouvert"); };
actions["ticket-fermer"] = () => { P.ouvert = false; $("#ticket-col", racine)?.classList.remove("ouvert"); };
actions["caisse-nouvelle"] = () => { reinit(); P.ouvert = false; dessinerTicket(); $("#scan", racine)?.focus(); };

/* ------------------------------------------------------------------ ticket */
const heure = () => new Intl.DateTimeFormat(undefined, { dateStyle: "short", timeStyle: "short" }).format(new Date());

function dessinerTicket() {
  const z = $("#ticket", racine);
  if (!z) return;
  const c = calcul(), fait = P.dernier;
  const ouvert = P.ouvert;
  $("#ticket-col", racine).classList.toggle("ouvert", ouvert);
  mount(z, html`<div class="ticket-cadre"><div class="ticket ${fait ? "imprime" : ""}">
    ${fait ? html`<span class="tampon ${fait.solde > 0 ? "rouge" : ""}" style="top:74px;right:14px;font-size:18px">${fait.solde > 0 ? t("caisse.a_credit") : t("st.paye")}</span>` : ""}
    <h2>${S.ent.nom}</h2><div class="centre">${fait ? `${fait.numero} · ` : ""}${heure()}</div><hr>
    ${c.lignes.length ? html`<ul class="t-lignes">${c.lignes.map((l, i) => html`<li>
      <span>${l.nom}</span><span class="num right">${money(l.ttc)}</span>
      <span class="qte">${fait ? html`<span class="pu">${num(l.qte, 3)} × ${money(arrondi(l.pu * (1 + l.tva / 100)))}</span>` : html`<button data-act="caisse-moins" data-i="${i}" aria-label="${t("caisse.moins")}">−</button><input data-input="caisse-qte" data-i="${i}" value="${num(l.qte, 3).replace(/\s/g, "")}" inputmode="decimal" aria-label="${t("compo.qte")}" style="width:52px;min-height:26px;padding:0 4px;text-align:center"><button data-act="caisse-plus" data-i="${i}" aria-label="${t("caisse.plus")}">+</button><span class="pu"> × ${money(arrondi(l.pu * (1 + l.tva / 100)))}</span>`}</span>
      ${fait ? "" : html`<button class="sup right" data-act="caisse-sup" data-i="${i}" aria-label="${t("commun.supprimer")}">✕</button>`}</li>`)}</ul>`
      : html`<div class="t-vide">${t("caisse.ticket_vide")}</div>`}
    <hr>
    ${c.tva > 0 ? html`<div class="t-total" style="font-weight:400;font-size:13px"><span>${t("compo.sous_total")}</span><span class="num" data-ht>${money(c.ht)}</span></div><div class="t-total" style="font-weight:400;font-size:13px"><span>${t("compo.tva")}</span><span class="num" data-tva>${money(c.tva)}</span></div>` : ""}
    <div class="t-total"><span>${t("caisse.total")}</span><span class="gros num" data-total>${money(fait ? fait.total : c.total)}</span></div>
    ${fait ? confirmation(fait) : paiement(c)}
  </div></div>`);
  majBarre(c);
}
function paiement(c) {
  const cash = P.mode === "especes";
  const modes = ["especes", "mobile_money", "carte", "virement"];
  return html`<hr><div class="stack s">
    <div class="puces">${modes.map((k) => html`<button class="puce-choix" data-act="caisse-mode" data-v="${k}" aria-pressed="${String(P.mode === k && !P.credit)}" ${P.credit ? "disabled" : ""}>${t(`mode.${k}`)}</button>`)}</div>
    ${cash && !P.credit ? html`<div class="row"><label class="field grow"><span>${t("caisse.recu")}</span><input id="recu" data-input="caisse-recu" inputmode="decimal" value="${P.recu}" placeholder="${num(c.total, dec())}" autocomplete="off"></label><button class="btn sm" data-act="caisse-exact" style="align-self:end">${t("caisse.exact")}</button></div>` : ""}
    <div id="info-paiement"></div>
    <label class="check" style="font-family:var(--police);font-size:14px"><input type="checkbox" data-act="caisse-credit" ${P.credit ? "checked" : ""}>${t("caisse.a_credit_option")}</label>
    <div id="zone-client"><label class="field"><span>${t("caisse.client")}${needClient(c) ? ` ${t("caisse.client_requis")}` : ` ${t("commun.facultatif")}`}</span><input id="caisse-client" data-input="caisse-client-txt" value="${P.client?.nom || P.clientTexte || ""}" placeholder="${t("compo.client_ph")}" autocomplete="off"></label></div>
    ${P.entrepots.length > 1 ? html`<label class="field"><span>${t("caisse.point_de_vente")}</span><select data-change="caisse-entrepot">${P.entrepots.map((e) => html`<option value="${e.id}" ${e.id === P.entrepot ? "selected" : ""}>${e.nom}</option>`)}</select></label>` : ""}
    <button class="btn primary lg block" data-act="caisse-valider" ${c.lignes.length ? "" : "disabled"} id="valider">${ico("check")}${t("caisse.encaisser")} <span class="num" data-total2>${money(c.total)}</span></button>
    ${c.lignes.length ? html`<button class="btn ghost sm block" data-act="caisse-vider">${t("caisse.vider")}</button>` : ""}
  </div>`;
}
function needClient(c = calcul()) { const r = montantRecu(); return P.credit || (P.mode === "especes" && r !== null && r < c.total); }
function confirmation(f) {
  return html`<hr><div class="stack s">${f.rendu > 0 ? html`<div class="rendu"><span>${t("caisse.rendu")}</span><span class="num">${money(f.rendu)}</span></div>` : ""}
    ${f.solde > 0 ? html`<div class="rendu manque"><span>${t("caisse.reste")}</span><span class="num">${money(f.solde)}</span></div>` : ""}
    ${f.hors ? html`<p class="centre" style="color:#7A5A00">${t("caisse.hors_ligne_ok")}</p>` : ""}
    <button class="btn primary lg block" data-act="caisse-nouvelle" autofocus>${ico("plus")}${t("caisse.nouvelle")}</button>
    ${f.id ? html`<div class="row"><button class="btn grow" data-act="caisse-recu-wa">${ico("chat", "s")}${t("caisse.partager")}</button><button class="btn grow" data-act="caisse-pdf">${ico("file", "s")}${t("ventes.pdf")}</button></div>` : ""}</div>`;
}
function majTotaux() { const c = calcul(), z = racine; z.querySelectorAll("[data-total],[data-total2]").forEach((e) => (e.textContent = money(c.total))); const h = $("[data-ht]", z), v = $("[data-tva]", z); if (h) h.textContent = money(c.ht); if (v) v.textContent = money(c.tva); const lignes = $$lignes(); c.lignes.forEach((l, i) => { if (lignes[i]) lignes[i].textContent = money(l.ttc); }); majPaiement(); majBarre(c); }
const $$lignes = () => [...racine.querySelectorAll(".t-lignes li > .num.right")];
function majPaiement() {
  const c = calcul(), r = montantRecu(), info = $("#info-paiement", racine);
  if (!info) return;
  if (P.mode === "especes" && !P.credit && r !== null && r > 0) {
    info.className = r < c.total ? "rendu manque" : "rendu";
    info.innerHTML = r < c.total ? `<span>${esc(t("caisse.reste"))}</span><span class="num">${esc(money(arrondi(c.total - r)))}</span>` : `<span>${esc(t("caisse.rendu"))}</span><span class="num">${esc(money(arrondi(r - c.total)))}</span>`;
  } else { info.className = ""; info.innerHTML = ""; }
  const lab = $("#zone-client .field > span", racine);
  if (lab) lab.textContent = `${t("caisse.client")}${needClient(c) ? ` ${t("caisse.client_requis")}` : ` ${t("commun.facultatif")}`}`;
}
function majBarre(c = calcul()) {
  const b = $("#barre", racine);
  if (!b) return;
  b.hidden = !c.lignes.length;
  mount(b, html`<span>${t("caisse.articles", { n: num(c.articles, 3) })}</span><span class="tot num">${money(c.total)}</span><span>${t("caisse.voir_ticket")}</span>`);
}

/* ------------------------------------------------------------------ valider la vente */
actions["caisse-valider"] = (el) => run(async () => {
  const c = calcul();
  if (!c.lignes.length) return;
  const recu = montantRecu();
  const champ = $("#caisse-client", racine);
  if (P.client && champ && champ.value.trim() !== P.client.nom) P.client = null;          // texte modifié : le client choisi n'est plus lié
  if (needClient(c) && !P.client) throw new UserError(t("caisse.client_obligatoire"));
  const paiements = P.credit ? [] : P.mode === "especes" && recu !== null && recu > 0 && recu < c.total ? [{ montant: recu, mode: "especes" }] : [];
  const charge = {
    lignes: P.panier.map((l) => ({ produit_id: l.id, quantite: l.qte, prix_unitaire: l.pu, tva_taux: l.tva })),
    client_id: P.client?.id, client_nom: !P.client && champ?.value.trim() ? champ.value.trim() : undefined, paiements, mode: P.mode === "especes" ? "especes" : P.mode, a_credit: P.credit,
    cle_idempotence: P.cle || uid(), entrepot_id: P.entrepots.length > 1 ? P.entrepot : undefined,
  };
  const rendu = P.mode === "especes" && !P.credit && recu !== null && recu > c.total ? arrondi(recu - c.total) : 0;
  const recap = (piece, hors) => ({ id: piece?.id, numero: piece?.numero || t("caisse.hors_ligne_num"), total: piece?.total ?? c.total, solde: piece ? piece.solde : (P.credit ? c.total : recu !== null && recu < c.total && P.mode === "especes" ? arrondi(c.total - recu) : 0), rendu, hors, client: P.client });
  let piece = null, hors = false;
  try {
    if (!navigator.onLine) throw new ApiError(0, "");
    piece = await api.post("/pieces/vente-rapide", charge);
  } catch (e) {
    if (!(e instanceof ApiError) || e.status !== 0) throw e;
    empiler({ ...charge, date_emission: iso() });                // vente conservée sur l'appareil, envoyée au retour du réseau
    hors = true;
  }
  for (const l of P.panier) { const p = P.produits.find((x) => x.id === l.id); if (p && l.stock !== null) p.stock = arrondi(Number(p.stock) - l.qte, 3); }
  P.dernier = recap(piece, hors);
  dessinerTicket(); filtrer();
  if (!hors) bus.emit("piece-maj");
}, { btn: el });
actions["caisse-pdf"] = (el) => run(() => ouvrirPdf({ id: P.dernier.id }), { btn: el });
actions["caisse-recu-wa"] = (el) => run(async () => {
  const m = await api.get(`/pieces/${P.dernier.id}/message`, { genre: "envoi" });
  ouvrirExterne(whatsapp(m.telephone || P.dernier.client?.telephone, m.texte));
}, { btn: el });

/* ------------------------------------------------------------------ scan / recherche */
async function entreeScan(e) {
  if (e.key !== "Enter") return;
  e.preventDefault();
  const v = e.target.value.trim();
  if (!v) return;
  let p = P.produits.find((x) => x.code_barres === v || x.reference === v);
  if (!p && navigator.onLine) { try { p = await api.get(`/produits/code/${encodeURIComponent(v)}`); } catch { /* inconnu */ } }
  if (!p && P.vue.length === 1) p = P.vue[0];
  if (p) { ajouter(p); e.target.value = ""; P.q = ""; filtrer(); toast(`${p.nom} +1`); } else toast(t("caisse.introuvable", { c: v }), "err");
}

export default {
  titre: () => t("nav.caisse"),
  actions: () => html``,
  async monter(el) {
    racine = el;
    P.q = ""; P.cat = "";
    await Promise.all([chargerCatalogue(), chargerEntrepots()]);
    mount(el, html`<div class="caisse">
      <section class="catalogue"><label class="scan">${ico("barcode")}<input id="scan" placeholder="${t("caisse.scan_ph")}" autocomplete="off" aria-label="${t("caisse.scan_ph")}" autofocus></label>
        ${P.hors ? html`<p class="muted">${ico("wifioff", "s")} ${t("caisse.catalogue_local")}</p>` : ""}
        <div class="puces" id="cats"></div><div class="tuiles" id="tuiles"></div></section>
      <aside class="ticket-col" id="ticket-col" aria-label="${t("caisse.ticket")}"><div class="row" style="padding:12px 4px 0;justify-content:flex-end"><button class="btn sm ghost mobile-seul" data-act="ticket-fermer" style="display:none">${ico("down", "s")}${t("commun.fermer")}</button></div><div id="ticket"></div></aside>
    </div><button class="mobile-barre" id="barre" data-act="ticket-ouvrir" hidden></button>`);
    const mobile = matchMedia("(max-width: 760px)").matches;
    if (mobile) $(".mobile-seul", el).style.display = "inline-flex";
    dessinerCategories(); await filtrer(); dessinerTicket();
    const scan = $("#scan", el);
    scan.addEventListener("keydown", entreeScan);
    scan.addEventListener("input", () => { P.q = scan.value; filtrer(); });
    if (!mobile) scan.focus();
    clavier = (e) => {
      if (e.key === "F2") { e.preventDefault(); $("#scan", el)?.focus(); }
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); $("#valider", el)?.click(); }
    };
    addEventListener("keydown", clavier);
    synchroniser();
  },
  detruire() { removeEventListener("keydown", clavier); racine = null; },
};

/* Le champ client du ticket est recréé à chaque rendu : on délègue la recherche au focus. */
document.addEventListener("focusin", (e) => {
  const i = e.target;
  if (!(i instanceof HTMLInputElement) || i.id !== "caisse-client" || i.dataset.combo) return;
  i.dataset.combo = "1";
  const aFocus = document.activeElement === i;
  combo(i, {
    chercher: (q) => api.get("/clients", { q, limite: 6 }).then((r) => r.items),
    afficher: (c) => `<span>${esc(c.nom)}</span>${c.solde > 0 ? `<span class="solde-du num">${esc(money(c.solde))}</span>` : ""}`,
    choisir: (c, input) => { P.client = c; P.clientTexte = c.nom; input.value = c.nom; majPaiement(); },
  });
  if (aFocus) i.focus();          // le déplacement dans la liste déroulante a fait perdre le focus
});
saisies["caisse-entrepot"] = (el) => { P.entrepot = +el.value; store.set("pos_entrepot", P.entrepot); };
saisies["caisse-client-txt"] = (el) => { P.clientTexte = el.value; if (P.client && el.value.trim() !== P.client.nom) P.client = null; };
