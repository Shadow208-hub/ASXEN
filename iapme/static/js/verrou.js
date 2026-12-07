// Verrouillage de l'application par empreinte, visage ou code du téléphone (application mobile uniquement, au choix de l'utilisateur).
// Protège les données affichées si le téléphone est prêté ou perdu déverrouillé ; la session reste protégée côté serveur (jeton révocable, 2FA).
import { actions, esc, store, t } from "./core.js";
import { authentifier, biometrieDisponible, ecouter, estApp } from "./native.js";
import { deconnecter } from "./main.js";

const DELAI_MS = 30_000;                      // temps passé en arrière-plan au-delà duquel le code est redemandé
let ecoute = false, verrouille = false, quitteLe = 0, enCours = false;

export const verrouActive = () => estApp() && store.get("verrou", false) === true;
export const verrouPossible = () => (estApp() ? biometrieDisponible() : Promise.resolve(false));

/** Active le verrou après une première authentification réussie (on ne verrouille pas quelqu'un qui ne saurait pas déverrouiller). */
export async function activerVerrou() {
  if (!(await authentifier(t("verrou.raison"), { annuler: t("commun.annuler") }))) return false;
  store.set("verrou", true);
  armerVerrou(false);
  return true;
}
export function desactiverVerrou() { store.del("verrou"); decouvrir(); verrouille = false; }

function couvrir() {
  let el = document.getElementById("verrou");
  if (el) return el;
  el = document.createElement("div");
  el.id = "verrou"; el.setAttribute("role", "dialog"); el.setAttribute("aria-modal", "true"); el.setAttribute("aria-label", t("verrou.titre"));
  el.innerHTML = `<div class="verrou-carte"><span class="mark" aria-hidden="true"><i></i><i></i><i></i></span><h1>${esc(t("verrou.titre"))}</h1><p>${esc(t("verrou.aide"))}</p>
    <button class="btn primary block" data-act="verrou-ouvrir">${esc(t("verrou.deverrouiller"))}</button><button class="btn ghost block" data-act="verrou-quitter">${esc(t("auth.deconnexion"))}</button></div>`;
  document.body.append(el);
  return el;
}
function decouvrir() { document.getElementById("verrou")?.remove(); }

async function demander() {
  if (enCours) return;
  enCours = true;
  couvrir();
  const ok = await authentifier(t("verrou.raison"), { annuler: t("commun.annuler") });
  enCours = false;
  if (ok) { verrouille = false; decouvrir(); }
}
actions["verrou-ouvrir"] = () => demander();
actions["verrou-quitter"] = () => { verrouille = false; decouvrir(); deconnecter(); };

/** À appeler quand la session est ouverte. `demarrage` : à l'ouverture de l'application, le code est demandé tout de suite. */
export function armerVerrou(demarrage = true) {
  if (!verrouActive()) return;
  if (demarrage) { verrouille = true; demander(); }
  if (ecoute) return;
  ecoute = true;
  ecouter("appStateChange", ({ isActive }) => {
    if (!verrouActive() || enCours) return;       // pendant l'invite biométrique, l'application passe brièvement en arrière-plan : on l'ignore
    if (!isActive) { quitteLe = Date.now(); couvrir(); return; }       // le sélecteur d'applications ne doit pas montrer les données
    if (verrouille || Date.now() - quitteLe > DELAI_MS) { verrouille = true; demander(); } else decouvrir();
  });
}
/** Vrai tant que l'écran de verrouillage est affiché (le bouton « retour » d'Android ne doit alors rien faire). */
export const estVerrouille = () => !!document.getElementById("verrou");
