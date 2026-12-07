// Champ « mot de passe » : règles cochées en direct, jauge de force, afficher / copier / suggérer. La logique est dans mdp.js (identique au serveur).
import { S, UserError, actions, html, ico, saisies, t, toast } from "./core.js";
import { CRITERES, MAX, criteresManquants, generer, niveau, regleOk } from "./mdp.js";

const NIVEAUX = ["vide", "faible", "correct", "fort", "tres_fort"];
let compteur = 0;

/** Copie dans le presse-papiers ; renvoie false si le navigateur refuse (l'appelant garde alors le texte visible). */
export async function copier(texte) {
  try { await navigator.clipboard.writeText(texte); return true; } catch { return false; }
}

/** E-mail et noms du compte concerné (le mot de passe ne doit pas les contenir). Lus dans le formulaire, ou dans la session pour « changer mon mot de passe ». */
function contexte(input) {
  const f = input.closest("form"), val = (n) => f?.elements?.[n]?.value || "";
  const moi = f && !f.elements.email ? S.user : null;
  return { email: val("email") || moi?.email || "", noms: [val("nom") || moi?.nom || "", val("prenom") || moi?.prenom || "", val("entreprise_nom") || S.ent?.nom || ""] };
}

export function champMdp({ nom = "mot_de_passe", libelle = t("auth.mdp"), auto = "new-password", requis = true, placeholder = "", generateur = true } = {}) {
  const id = `mdp-${++compteur}`;
  return html`<div class="field mdp" data-mdp data-niveau="0">
    <label for="${id}">${libelle}</label>
    <div class="mdp-saisie">
      <input id="${id}" type="password" name="${nom}" ${requis ? "required" : ""} autocomplete="${auto}" autocapitalize="off" spellcheck="false" placeholder="${placeholder}" data-input="mdp-live" aria-describedby="${id}-n">
      <button type="button" class="btn icon ghost" data-act="mdp-voir" aria-pressed="false" aria-label="${t("mdp.afficher")}" title="${t("mdp.afficher")}">${ico("eye")}</button>
      <button type="button" class="btn icon ghost" data-act="mdp-copier" aria-label="${t("mdp.copier")}" title="${t("mdp.copier")}">${ico("copy")}</button>
    </div>
    <div class="mdp-jauge" aria-hidden="true"><i></i><i></i><i></i><i></i></div>
    <p class="mdp-niveau" id="${id}-n" role="status" aria-live="polite"><b>${t("mdp.f_vide")}</b><span class="num">${t("mdp.longueur", { n: 0 })}</span></p>
    <p class="mdp-titre">${t("mdp.titre")}</p>
    <ul class="mdp-regles">${CRITERES.map((c) => html`<li data-r="${c}" data-etat="attente">${t(`mdp.c_${c}`)}<span class="sr"></span></li>`)}</ul>
    ${generateur ? html`<div><button type="button" class="lien" data-act="mdp-generer">${t("mdp.generer")}</button></div>` : ""}
    <small>${t("mdp.conseil")}</small>
  </div>`;
}

function maj(champ) {
  const input = champ.querySelector("input"), v = input.value, ctx = contexte(input), manque = criteresManquants(v, ctx), n = niveau(v, ctx);
  champ.dataset.niveau = String(n);
  const err = champ.closest("form")?.querySelector(".err");
  if (err) err.textContent = "";                   // l'ancien message d'erreur ne concerne plus la saisie en cours
  const nl = NIVEAUX[n], lbl = champ.querySelector(".mdp-niveau");
  lbl.querySelector("b").textContent = t(`mdp.f_${nl}`);
  const longueur = [...v].length;
  lbl.querySelector("span").textContent = t("mdp.longueur", { n: longueur });
  lbl.querySelector("span").classList.toggle("hors", longueur > MAX);
  for (const li of champ.querySelectorAll(".mdp-regles li")) {
    const etat = !v ? "attente" : regleOk(li.dataset.r, manque) ? "ok" : "ko";
    li.dataset.etat = etat;
    li.querySelector(".sr").textContent = etat === "ok" ? " ✓" : etat === "ko" ? " ✗" : "";
  }
}
saisies["mdp-live"] = (el) => maj(el.closest("[data-mdp]"));

const basculer = (champ, visible) => {
  const input = champ.querySelector("input"), b = champ.querySelector('[data-act="mdp-voir"]');
  input.type = visible ? "text" : "password";
  b.setAttribute("aria-pressed", String(visible));
  b.setAttribute("aria-label", t(visible ? "mdp.masquer" : "mdp.afficher")); b.title = t(visible ? "mdp.masquer" : "mdp.afficher");
  b.innerHTML = ico(visible ? "eyeoff" : "eye").toString();
};
actions["mdp-voir"] = (el) => { const champ = el.closest("[data-mdp]"); basculer(champ, champ.querySelector("input").type === "password"); };
actions["mdp-copier"] = async (el) => {
  const champ = el.closest("[data-mdp]"), input = champ.querySelector("input");
  if (!input.value) return;
  if (await copier(input.value)) toast(t("mdp.copie")); else { basculer(champ, true); input.select(); }
};
actions["mdp-generer"] = (el) => {
  const champ = el.closest("[data-mdp]"), input = champ.querySelector("input");
  input.value = generer(14, contexte(input));
  basculer(champ, true);                          // on montre le mot de passe suggéré : l'utilisateur doit pouvoir le noter ou le copier
  maj(champ);
  toast(t("mdp.genere"));
};

/** À appeler à la soumission : refuse un mot de passe qui ne respecte pas la politique (le serveur la vérifie aussi). */
export function exigerMdp(form, nom = "mot_de_passe") {
  const input = form.elements[nom];
  if (criteresManquants(input.value, contexte(input)).length) { input.focus(); throw new UserError(t("mdp.refuse")); }
}
