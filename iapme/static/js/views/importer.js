// Import Excel / CSV (produits, clients) : aperçu avec correspondance des colonnes détectée automatiquement, puis import.
import { $, actions, api, drawer, formulaires, html, ico, mount, run, saisies, t, toast, bus } from "../core.js";

const CHAMPS = {
  produits: ["nom", "reference", "code_barres", "categorie", "unite", "prix_vente", "prix_achat", "tva", "seuil_alerte", "stock"],
  clients: ["nom", "contact", "email", "telephone", "adresse", "ville", "pays", "numero_fiscal"],
};
let E = null;   // { entite, fichier, apercu, d, fini }

export function ouvrirImport(entite, apres) {
  E = { entite, fichier: null, apercu: null, apres, resultat: null };
  E.d = drawer({ title: entite === "produits" ? t("imp.titre_produits") : t("imp.titre_clients"), large: true, body: accueil(), foot: "" });
}
const accueil = () => html`<div class="stack">
  <p class="muted">${t("imp.aide")}</p>
  <label class="depot" id="depot-imp">${ico("upload")}<h3>${t("imp.deposer")}</h3><span class="muted">${t("imp.formats")}</span>
    <input type="file" id="fichier-imp" accept=".xlsx,.xlsm,.csv,.txt" data-change="imp-fichier" class="sr"></label></div>`;

saisies["imp-fichier"] = (el) => { const f = el.files?.[0]; if (f) { E.fichier = f; previsualiser(null); } };
document.addEventListener("dragover", (e) => { if (e.target.closest?.("#depot-imp")) { e.preventDefault(); e.target.closest("#depot-imp").classList.add("survol"); } });
document.addEventListener("dragleave", (e) => e.target.closest?.("#depot-imp")?.classList.remove("survol"));
document.addEventListener("drop", (e) => { const z = e.target.closest?.("#depot-imp"); if (!z) return; e.preventDefault(); z.classList.remove("survol"); const f = e.dataTransfer.files?.[0]; if (f) { E.fichier = f; previsualiser(null); } });

function formImport(simulation, mapping) {
  const f = new FormData();
  f.append("fichier", E.fichier); f.append("simulation", String(simulation));
  if (mapping) f.append("mapping", JSON.stringify(mapping));
  return f;
}
async function previsualiser(mapping) {
  mount(E.d.$(".corps"), html`<div class="vide"><p>${t("imp.lecture")}</p></div>`);
  try { E.apercu = await api.upload(`/imports/${E.entite}`, formImport(true, mapping)); } catch (e) { toast(e.message, "err"); E.d.set(accueil(), ""); return; }
  dessiner();
}
function dessiner() {
  const a = E.apercu, champs = CHAMPS[E.entite], manque = a.champs_obligatoires_manquants.length > 0;
  const ligne = (c) => html`<label class="field"><span>${t(`imp.champ.${c}`)}${c === "nom" ? " *" : ""}</span><select data-change="imp-mapping" data-champ="${c}"><option value="">${t("imp.ignorer")}</option>${a.colonnes.map((col) => html`<option value="${col}" ${a.mapping[c] === col ? "selected" : ""}>${col}</option>`)}</select></label>`;
  E.d.set(html`<div class="stack">
    <p><b>${E.fichier.name}</b> · ${t("imp.lignes", { n: a.total })}</p>
    <div class="grid2 garde">${champs.map(ligne)}</div>
    ${manque ? html`<p class="err">${t("imp.nom_manquant")}</p>` : ""}
    <h3 style="font-size:15px">${t("imp.apercu")}</h3>
    <div style="overflow-x:auto"><table class="lignes-doc"><thead><tr>${champs.filter((c) => a.mapping[c]).map((c) => html`<th>${t(`imp.champ.${c}`)}</th>`)}</tr></thead>
      <tbody>${a.apercu.map((l) => html`<tr>${champs.filter((c) => a.mapping[c]).map((c) => html`<td>${l[c] ?? ""}</td>`)}</tr>`)}</tbody></table></div></div>`,
  html`<button class="btn" data-act="imp-autre">${t("imp.autre_fichier")}</button><button class="btn primary" data-act="imp-lancer" ${manque ? "disabled" : ""}>${t("imp.importer", { n: a.total })}</button>`);
}
saisies["imp-mapping"] = (el) => { E.apercu.mapping[el.dataset.champ] = el.value || null; previsualiser(E.apercu.mapping); };
actions["imp-autre"] = () => { E.d.set(accueil(), ""); };
actions["imp-lancer"] = (el) => run(async () => {
  const r = await api.upload(`/imports/${E.entite}`, formImport(false, E.apercu.mapping));
  bus.emit("donnees-maj");
  E.d.set(html`<div class="stack"><div class="eco" style="justify-self:start">${ico("check", "s")}${t("imp.ok", { n: r.crees })}</div>
    ${r.ignores ? html`<p class="muted">${t("imp.ignores", { n: r.ignores })}</p>` : ""}
    ${r.limite_plan_atteinte ? html`<p class="err">${t("imp.limite_plan")}</p><a class="btn primary" href="#/reglages/abonnement" data-act="fermer">${t("quota.voir_plans")}</a>` : ""}
    ${r.erreurs.length ? html`<details><summary>${t("imp.erreurs", { n: r.erreurs.length })}</summary><ul>${r.erreurs.map((x) => html`<li class="muted">${x}</li>`)}</ul></details>` : ""}</div>`,
  html`<button class="btn primary" data-act="fermer">${t("commun.terminer")}</button>`);
  E.apres?.();
}, { btn: el });
