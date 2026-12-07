// Dépenses : photographiez ou déposez un ticket / une facture. Lecture OCR sur votre serveur (0 token IA) ; l'IA ne complète que les champs manquants.
import { $, S, actions, api, bus, confirmer, dateCourte, debounce, donnees, drawer, formulaires, html, ico, iso, mount, money, nettoyer, nombreSaisi, num, raw, run, saisies, squelettes, t, toast, vide, UserError, ApiError, arrondi } from "../core.js";

const F = { q: "", cat: "" };
let decalage = 0, total = 0, zone = null, actif = false, categories = [];
const CACHE = new Map();
const LIMITE = 50;
const MODES = ["especes", "mobile_money", "carte", "virement", "cheque"];

const ligne = (d) => html`<button class="ligne depenses" data-act="depense" data-id="${d.id}">
  <span class="a-date muted num">${dateCourte(d.date_depense)}</span>
  <span class="a-nom"><span class="titre">${d.fournisseur_nom || d.description || t("dep.sans_nom")}</span><span class="sous">${d.reference || d.description || ""}</span></span>
  <span class="a-cat"><span class="badge plain">${t(`cat.${d.categorie}`)}</span></span>
  <span class="a-montant montant num">${money(d.montant_ttc, d.devise)}</span>
  <span class="a-ocr faint" title="${d.source && d.source !== "manuelle" ? t("dep.lu_auto") : ""}">${d.source && d.source !== "manuelle" ? ico("camera", "s") : ""}</span></button>`;

async function charger(ajout = false) {
  if (!ajout) { decalage = 0; mount($("#liste-depenses", zone), squelettes(4)); }
  const r = await api.get("/depenses", { q: F.q, categorie: F.cat, limite: LIMITE, decalage });
  total = r.total;
  r.items.forEach((d) => CACHE.set(d.id, d));
  const cible = $("#liste-depenses", zone);
  if (!cible) return;
  if (!ajout && !r.items.length) { mount(cible, vide(F.q || F.cat ? t("dep.vide_filtre") : t("dep.vide_titre"), F.q || F.cat ? "" : t("dep.vide_texte"))); $("#plus-depenses", zone).hidden = true; return; }
  const rows = r.items.map(ligne).map((x) => x.s).join("");
  if (ajout) cible.insertAdjacentHTML("beforeend", rows);
  else mount(cible, html`<div class="ligne depenses tete" aria-hidden="true"><span>${t("ventes.col_date")}</span><span>${t("dep.col_fournisseur")}</span><span>${t("dep.col_cat")}</span><span class="right">${t("dep.col_montant")}</span><span></span></div>${raw(rows)}`);
  decalage += r.items.length;
  $("#plus-depenses", zone).hidden = decalage >= total;
}
async function chargerBilan() {
  const debut = new Date(); debut.setDate(1);
  const [stats, usage] = await Promise.all([api.get("/depenses/stats/categories", { du: iso(debut) }).catch(() => []), api.get("/entreprise/usage").catch(() => null)]);
  const z = $("#bilan-dep", zone);
  if (!z) return;
  const max = Math.max(1, ...stats.map((s) => s.montant)), ia = usage?.ia;
  mount(z, html`${ia && ia.documents_ocr > 0 ? html`<p class="eco">${ico("bolt", "s")}${t("dep.tokens_evites", { n: num(ia.tokens_evites_estimes, 0), d: ia.documents_ocr })}</p>` : ""}
    ${stats.length ? html`<section class="bloc"><h2>${t("dep.ce_mois")}<small>${t("home.hors_taxes")}</small></h2><div class="rang">${stats.slice(0, 6).map((s) => html`<div class="r"><span>${t(`cat.${s.categorie}`)}</span><span class="num" style="font-weight:600">${money(s.montant)}</span><div class="jauge"><i style="width:${Math.max(3, (s.montant / max) * 100)}%"></i></div></div>`)}</div></section>` : ""}`);
}

export default {
  titre: () => t("nav.depenses"),
  actions: () => html`<button class="btn" data-act="depense-manuelle">${ico("plus", "s")}<span>${t("dep.saisir")}</span></button>`,
  async monter(el, params) {
    zone = el; actif = true; Object.assign(F, { q: "", cat: "" });
    categories = await api.get("/depenses/categories").catch(() => ["autres"]);
    mount(el, html`
      <section class="depot" id="depot" aria-label="${t("dep.deposer")}">${ico("camera")}<h3>${t("dep.deposer")}</h3>
        <p class="muted">${t("dep.deposer_aide")}</p>
        <div class="row wrap" style="justify-content:center"><label class="btn primary" tabindex="0">${ico("camera", "s")}${t("dep.photographier")}<input class="sr" type="file" accept="image/*" capture="environment" data-change="dep-fichiers" id="in-photo"></label>
          <label class="btn" tabindex="0">${ico("upload", "s")}${t("dep.choisir")}<input class="sr" type="file" multiple accept="image/*,application/pdf" data-change="dep-fichiers"></label></div></section>
      <div class="cols" style="margin-top:22px;grid-template-columns:minmax(0,1.6fr) minmax(0,1fr)">
        <div><div class="outils"><select data-change="dep-cat" aria-label="${t("dep.col_cat")}" style="width:auto"><option value="">${t("dep.toutes_cat")}</option>${categories.map((c) => html`<option value="${c}">${t(`cat.${c}`)}</option>`)}</select>
          <label class="cherche">${ico("search", "s")}<input type="search" data-input="dep-q" placeholder="${t("dep.chercher")}" aria-label="${t("dep.chercher")}"></label></div>
          <div class="liste" id="liste-depenses"></div><div class="plus" id="plus-depenses" hidden><button class="btn" data-act="plus-depenses">${t("commun.voir_plus")}</button></div></div>
        <div class="stack l" id="bilan-dep"></div></div>`);
    await Promise.all([charger(), chargerBilan()]);
    if (params[0] === "scan") $("#in-photo", el)?.closest("label")?.focus();
  },
  detruire() { actif = false; },
};
saisies["dep-cat"] = (el) => { F.cat = el.value; charger(); };
saisies["dep-q"] = debounce((el) => { F.q = el.value.trim(); charger(); }, 280);
actions["plus-depenses"] = (el) => run(() => charger(true), { btn: el });
bus.on("donnees-maj", () => { if (actif && zone?.isConnected) { charger(); chargerBilan(); } });

/* glisser-déposer */
document.addEventListener("dragover", (e) => { const z = e.target.closest?.("#depot"); if (z) { e.preventDefault(); z.classList.add("survol"); } });
document.addEventListener("dragleave", (e) => e.target.closest?.("#depot")?.classList.remove("survol"));
document.addEventListener("drop", (e) => { const z = e.target.closest?.("#depot"); if (!z) return; e.preventDefault(); z.classList.remove("survol"); traiter([...e.dataTransfer.files]); });
document.addEventListener("keydown", (e) => { if ((e.key === "Enter" || e.key === " ") && e.target.matches?.("label.btn[tabindex]")) { e.preventDefault(); e.target.querySelector("input")?.click(); } });
saisies["dep-fichiers"] = (el) => { const f = [...el.files]; el.value = ""; traiter(f); };

/* ================================================================== lecture des fichiers puis relecture humaine */
let file = [];       // [{ doc, apercu, nom }]
let relecture = null;

async function traiter(fichiers) {
  fichiers = fichiers.filter((f) => /^(image\/|application\/pdf)/.test(f.type) || /\.(pdf|png|jpe?g|webp|tiff?|bmp)$/i.test(f.name)).slice(0, 10);
  if (!fichiers.length) return toast(t("dep.format_refuse"), "err");
  const suivi = drawer({ title: t("dep.lecture_titre"), body: html`<div class="stack" id="suivi"></div>`, foot: "" });
  const etat = fichiers.map((f) => ({ nom: f.name, etat: "attente" }));
  const dessiner = () => mount($("#suivi", suivi.el), html`${etat.map((e) => html`<div class="enc"><span class="grow">${e.nom}</span>${e.etat === "ok" ? html`<span class="badge ok">${t("dep.lu")}</span>` : e.etat === "erreur" ? html`<span class="badge late" title="${e.msg}">${t("dep.echec")}</span>` : e.etat === "cours" ? html`<span class="badge info">${t("dep.lecture")}</span>` : html`<span class="badge plain">${t("dep.attente")}</span>`}</div>${e.msg ? html`<p class="err">${e.msg}</p>` : ""}`)}`);
  file = [];
  for (let i = 0; i < fichiers.length; i++) {
    etat[i].etat = "cours"; dessiner();
    const f = new FormData(); f.append("fichier", fichiers[i]);
    try {
      const doc = await api.upload("/documents", f);
      file.push({ doc, apercu: fichiers[i].type.startsWith("image/") ? URL.createObjectURL(fichiers[i]) : null, nom: fichiers[i].name });
      etat[i].etat = "ok";
    } catch (e) {
      etat[i].etat = "erreur"; etat[i].msg = e.message;
      if (e instanceof ApiError && e.status === 402) { suivi.close(); return run(() => { throw e; }); }
    }
    dessiner();
  }
  suivi.close();
  if (file.length) { relecture = { n: file.length, i: 0 }; ouvrirRelecture(); }
}

const CHAMPS_REQUIS = ["fournisseur", "date", "total_ttc"];
function ouvrirRelecture() {
  const it = file[0];
  if (!it) { relecture = null; return; }
  const d = it.doc.donnees_extraites || {};
  ouvrirFormDepense({ doc: it.doc, apercu: it.apercu, donnees: d, position: relecture ? `${relecture.i + 1}/${relecture.n}` : "", apres: () => { file.shift(); if (relecture) relecture.i += 1; ouvrirRelecture(); } });
}

/* ---- formulaire (relecture d'un ticket, saisie manuelle ou modification) ---- */
let FD = null;
function ouvrirFormDepense({ doc = null, apercu = null, donnees: d = {}, depense = null, position = "", apres = null }) {
  const manquants = new Set(d.champs_manquants || []);
  const conf = doc ? Math.round((doc.confiance ?? 0) * 100) : null;
  const niveau = conf === null ? "" : conf >= 75 ? "" : conf >= 50 ? "moyen" : "bas";
  const v = depense ? { fournisseur: depense.fournisseur_nom, date: depense.date_depense, total_ttc: depense.montant_ttc, total_ht: depense.montant_ht, tva_montant: depense.montant_tva, devise: depense.devise, categorie: depense.categorie, mode_paiement: depense.mode_paiement, numero: depense.reference, description: depense.description } : { ...d };
  FD = { doc, depense, apres };
  const devises = S.meta?.devises?.map((x) => x.code) || [S.ent.devise];
  const champ = (cle, label, valeur, extra = "") => html`<label class="field ${doc && manquants.has(cle) ? "maquant" : ""}" style="${doc && manquants.has(cle) ? "padding:6px" : ""}"><span>${label}</span><input name="${cle}" value="${valeur ?? ""}" ${raw(extra)}></label>`;
  const dr = drawer({ title: depense ? t("dep.modifier") : doc ? `${t("dep.verifier")}${position && relecture?.n > 1 ? ` (${position})` : ""}` : t("dep.saisir"), large: true, onClose: () => { if (apres && FD?.dr === dr && !FD.fini) { file = []; relecture = null; } },
    body: html`
    ${doc ? html`<div class="lecture" style="margin-bottom:20px">${apercu ? html`<img src="${apercu}" alt="${t("dep.apercu")}">` : html`<div class="plan" style="min-height:120px;place-items:center">${ico("file")}<small>PDF</small></div>`}
      <div class="stack s"><p class="eco" style="justify-self:start">${ico("bolt", "s")}${doc.ia_utilisee ? t("dep.lu_ia", { n: doc.tokens_ia }) : t("dep.lu_local")}</p>
        <div class="conf ${niveau}"><span>${t("dep.confiance")}</span><span class="jauge"><i style="width:${conf}%"></i></span><b class="num">${conf} %</b></div>
        ${doc.deja_traite ? html`<small class="muted">${t("dep.deja_traite")}</small>` : ""}
        ${d.avertissement ? html`<small class="err">${d.avertissement}</small>` : manquants.size ? html`<small class="muted">${t("dep.a_completer")}</small>` : html`<small class="muted">${t("dep.tout_lu")}</small>`}
        ${S.meta?.ia_activee && manquants.size && !doc.ia_utilisee ? html`<button type="button" class="btn sm" data-act="dep-ia" style="justify-self:start">${ico("spark", "s")}${t("dep.completer_ia")}</button>` : ""}</div></div>` : ""}
    <form id="f-depense" class="stack" data-form="depense">
      ${champ("fournisseur", t("dep.f_fournisseur"), v.fournisseur, "maxlength=150")}
      <div class="grid2 garde">${champ("date", t("ventes.date"), v.date || iso(), 'type="date"')}
        <label class="field"><span>${t("dep.f_categorie")}</span><select name="categorie">${categories.map((c) => html`<option value="${c}" ${c === (v.categorie || "autres") ? "selected" : ""}>${t(`cat.${c}`)}</option>`)}</select></label></div>
      <div class="grid3 garde">${champ("total_ttc", t("dep.f_ttc"), v.total_ttc, 'inputmode="decimal" required')}${champ("total_ht", t("dep.f_ht"), v.total_ht, 'inputmode="decimal"')}${champ("tva_montant", t("dep.f_tva"), v.tva_montant, 'inputmode="decimal"')}</div>
      <div class="grid2 garde"><label class="field"><span>${t("compo.devise")}</span><select name="devise">${devises.map((c) => html`<option ${c === (v.devise || S.ent.devise) ? "selected" : ""}>${c}</option>`)}</select></label>
        <label class="field"><span>${t("ventes.mode")}</span><select name="mode_paiement"><option value=""></option>${MODES.map((m) => html`<option value="${m}" ${m === v.mode_paiement ? "selected" : ""}>${t(`mode.${m}`)}</option>`)}</select></label></div>
      ${champ("numero", t("dep.f_reference"), v.numero, "maxlength=80")}
      <label class="field"><span>${t("dep.f_description")}</span><input name="description" value="${v.description ?? ""}" maxlength="255"></label>
    </form>`,
    foot: html`${depense ? html`<button class="btn danger" data-act="depense-suppr">${t("commun.supprimer")}</button>` : doc ? html`<button class="btn" data-act="dep-passer">${t("dep.passer")}</button>` : ""}<button class="btn primary" type="submit" form="f-depense">${doc && !depense && relecture && relecture.n > 1 ? t("dep.enregistrer") : t("commun.enregistrer")}</button>` });
  FD.dr = dr;
}
formulaires.depense = (f) => run(async () => {
  const x = nettoyer(donnees(f));
  const corps = { fournisseur_nom: x.fournisseur, date_depense: x.date || iso(), categorie: x.categorie, description: x.description, devise: x.devise, montant_ttc: nombreSaisi(x.total_ttc), montant_ht: nombreSaisi(x.total_ht), montant_tva: nombreSaisi(x.tva_montant), mode_paiement: x.mode_paiement, reference: x.numero, statut: "payee" };
  if (!(corps.montant_ttc > 0 || corps.montant_ht > 0)) throw new UserError(t("dep.montant_requis"));
  if (FD.depense) await api.patch(`/depenses/${FD.depense.id}`, corps);
  else if (FD.doc) await api.post(`/documents/${FD.doc.id}/depense`, corps);
  else await api.post("/depenses", corps);
  FD.fini = true;
  const suite = FD.apres;
  FD.dr.close();
  toast(t("dep.enregistree"));
  bus.emit("donnees-maj");
  suite?.();
}, { btn: document.querySelector('[form="f-depense"]') });
actions["dep-passer"] = () => { FD.fini = true; const s = FD.apres; FD.dr.close(); s?.(); };
actions["depense-manuelle"] = () => ouvrirFormDepense({});
actions.depense = (el) => { const d = CACHE.get(+el.dataset.id); if (d) ouvrirFormDepense({ depense: d }); };
actions["depense-suppr"] = async (el) => { if (!(await confirmer(t("dep.suppr_confirm"), { danger: true }))) return; run(async () => { await api.del(`/depenses/${FD.depense.id}`); FD.fini = true; FD.dr.close(); bus.emit("donnees-maj"); toast(t("commun.supprime")); }, { btn: el }); };
actions["dep-ia"] = (el) => run(async () => {
  const doc = await api.post(`/documents/${FD.doc.id}/ia`);
  const it = file.find((x) => x.doc.id === doc.id); if (it) it.doc = doc;
  const apercu = it?.apercu, suite = FD.apres, position = relecture ? `${relecture.i + 1}/${relecture.n}` : "";
  FD.fini = true; FD.dr.close();
  ouvrirFormDepense({ doc, apercu, donnees: doc.donnees_extraites || {}, position, apres: suite });
}, { btn: el });
