// Écran d'accès : connexion, création de compte (pays → devise, langue, TVA), mot de passe oublié / réinitialisation.
import { $, S, actions, api, donnees, esc, formulaires, html, ico, mount, nomPays, run, saisies, store, t, toast, raw } from "../core.js";
import { LANGUES, setLang, getLang } from "../i18n.js";
import { ouvrirSession } from "../main.js";
import { champMdp, exigerMdp } from "../mdp_ui.js";

let mode = "connexion";
let meta = null;
let racine = null;

function regionDuNavigateur() { try { return new Intl.Locale(navigator.language).region || null; } catch { return null; } }

export async function ecranAcces(el) {
  racine = el;
  const reset = new URLSearchParams(location.search).get("reset");
  mode = reset ? "reinit" : "connexion";
  if (!meta) { try { meta = await api.get("/meta", { pays: regionDuNavigateur() || "FR" }); S.meta = meta; } catch { meta = { pays: [], devises: [{ code: "EUR", decimales: 2 }], defauts: { code: "FR", devise: "EUR", langue: "fr" } }; } }
  dessiner();
}

function selectLangue() {
  return html`<select data-input="langue-acces" aria-label="${t("auth.langue")}" style="width:auto;min-height:34px;padding:2px 10px">${Object.entries(LANGUES).map(([c, n]) => html`<option value="${c}" ${c === getLang() ? "selected" : ""}>${n}</option>`)}</select>`;
}
saisies["langue-acces"] = async (el) => { store.set("langue", el.value); await setLang(el.value); dessiner(); };

function dessiner() {
  const titres = { connexion: t("auth.connexion"), inscription: t("auth.creer_compte"), oubli: t("auth.oubli_titre"), reinit: t("auth.reinit_titre") };
  mount(racine, html`
    <div class="acces">
      <section class="acces-gauche" aria-hidden="false">
        <span class="logo"><span class="mark"><i></i><i></i><i></i></span>iapme</span>
        <h1>${t("auth.accroche")}</h1>
        <p>${t("auth.sous_accroche")}</p>
        <ul>${["auth.pt1", "auth.pt2", "auth.pt3", "auth.pt4"].map((k) => html`<li>${ico("check", "s")}${t(k)}</li>`)}</ul>
      </section>
      <section class="acces-droite">
        <div class="acces-form">
          <div class="row between"><h2>${titres[mode]}</h2>${selectLangue()}</div>
          ${mode === "connexion" ? formConnexion() : mode === "inscription" ? formInscription() : mode === "oubli" ? formOubli() : formReinit()}
        </div>
      </section>
    </div>`);
}

// Connexion : aucune règle de longueur ici (anciens comptes) ; les règles s'appliquent à la création / au changement.
const mdpConnexion = () => html`<label class="field"><span>${t("auth.mdp")}</span><input type="password" name="mot_de_passe" required autocomplete="current-password"></label>`;

function formConnexion() {
  return html`<form class="stack" data-form="connexion">
    <label class="field"><span>${t("auth.email")}</span><input type="email" name="email" required autocomplete="email" autofocus></label>
    ${mdpConnexion()}
    <div id="bloc-2fa" class="stack s" hidden><p class="muted"><small>${t("auth.code_2fa_aide")}</small></p>
      <label class="field"><span>${t("auth.code_2fa")}</span><input name="code" inputmode="text" autocomplete="one-time-code" maxlength="20" spellcheck="false" autocapitalize="characters"></label></div>
    <p class="err" id="erreur" role="alert"></p>
    <button class="btn primary lg block" type="submit">${t("auth.se_connecter")}</button>
    <div class="row between wrap"><button type="button" class="lien" data-act="acces-oubli">${t("auth.mdp_oublie")}</button><button type="button" class="lien" data-act="acces-inscription">${t("auth.creer_compte")}</button></div>
  </form>`;
}

function formInscription() {
  const liste = (meta.pays || []).map((p) => ({ ...p, nom: nomPays(p.code) })).sort((a, b) => a.nom.localeCompare(b.nom, getLang()));
  const pays = meta.defauts?.code || regionDuNavigateur() || "FR";
  const def = liste.find((p) => p.code === pays) || liste.find((p) => p.code === "FR") || { code: "FR", devise: "EUR" };
  return html`<form class="stack" data-form="inscription">
    <label class="field"><span>${t("auth.entreprise")}</span><input name="entreprise_nom" required minlength="2" maxlength="150" autocomplete="organization" autofocus></label>
    <label class="field"><span>${t("auth.secteur")}</span><select name="secteur">${["commerce", "agriculture", "services", "transport", "btp", "industrie", "autre"].map((k) => html`<option value="${k}">${t(`mod.secteur_${k}`)}</option>`)}</select><small>${t("auth.secteur_aide")}</small></label>
    <div class="grid2">
      <label class="field"><span>${t("auth.pays")}</span><select name="pays" data-change="pays-acces" required>${liste.map((p) => html`<option value="${p.code}" ${p.code === def.code ? "selected" : ""}>${p.nom}</option>`)}</select></label>
      <label class="field"><span>${t("auth.devise")}</span><select name="devise">${(meta.devises || []).map((d) => html`<option value="${d.code}" ${d.code === def.devise ? "selected" : ""}>${d.code}</option>`)}</select></label>
    </div>
    <div class="grid2">
      <label class="field"><span>${t("auth.nom")}</span><input name="nom" required autocomplete="family-name"></label>
      <label class="field"><span>${t("auth.prenom")}</span><input name="prenom" autocomplete="given-name"></label>
    </div>
    <label class="field"><span>${t("auth.email")}</span><input type="email" name="email" required autocomplete="email"></label>
    ${champMdp()}
    <p class="err" id="erreur" role="alert"></p>
    <button class="btn primary lg block" type="submit">${t("auth.demarrer")}</button>
    <small class="muted">${t("auth.essai_note")}</small>
    <button type="button" class="lien" data-act="acces-connexion">${t("auth.deja_compte")}</button>
  </form>`;
}
saisies["pays-acces"] = (el) => {
  const p = (meta.pays || []).find((x) => x.code === el.value);
  if (!p) return;
  const f = el.closest("form");
  f.elements.devise.value = p.devise;
};

function formOubli() {
  return html`<form class="stack" data-form="oubli">
    <p class="muted">${t("auth.oubli_aide")}</p>
    <label class="field"><span>${t("auth.email")}</span><input type="email" name="email" required autofocus></label>
    <p class="err" id="erreur" role="alert"></p><div id="info"></div>
    <button class="btn primary lg block" type="submit">${t("auth.envoyer_lien")}</button>
    <button type="button" class="lien" data-act="acces-connexion">${t("auth.retour_connexion")}</button>
  </form>`;
}
function formReinit() {
  return html`<form class="stack" data-form="reinit">${champMdp()}
    <p class="err" id="erreur" role="alert"></p><button class="btn primary lg block" type="submit">${t("auth.reinit_valider")}</button></form>`;
}

const aller = (m) => () => { mode = m; dessiner(); };
actions["acces-oubli"] = aller("oubli");
actions["acces-inscription"] = aller("inscription");
actions["acces-connexion"] = aller("connexion");

const erreur = (msg) => { const e = $("#erreur"); if (e) e.textContent = msg || ""; };

formulaires.connexion = (f) => run(async () => {
  erreur("");
  const d = donnees(f);
  try {
    const r = await api.post("/auth/login", { email: d.email, mot_de_passe: d.mot_de_passe, code: d.code || undefined });
    await ouvrirSession(r.access_token);
  } catch (e) {
    if (e.code === "2fa_requis" || e.code === "2fa_invalide") {          // le mot de passe est bon : on demande le code sans vider le formulaire
      const bloc = $("#bloc-2fa");
      bloc.hidden = false; bloc.querySelector("input").focus();
      erreur(e.code === "2fa_invalide" ? e.message : "");
    } else erreur(e.message);
  }
}, { btn: f.querySelector("[type=submit]") });

formulaires.inscription = (f) => run(async () => {
  erreur("");
  const d = donnees(f);
  try {
    exigerMdp(f);
    const r = await api.post("/auth/register", {
      entreprise_nom: d.entreprise_nom, secteur: d.secteur || undefined, pays: d.pays, devise: d.devise, langue: getLang(), nom: d.nom, prenom: d.prenom || "", email: d.email, mot_de_passe: d.mot_de_passe,
      fuseau: Intl.DateTimeFormat().resolvedOptions().timeZone,
    });
    await ouvrirSession(r.access_token);
    toast(t("auth.bienvenue"));
  } catch (e) { erreur(e.message); }
}, { btn: f.querySelector("[type=submit]") });

formulaires.oubli = (f) => run(async () => {
  erreur("");
  try {
    const r = await api.post("/auth/mot-de-passe-oublie", { email: donnees(f).email });
    mount($("#info"), html`<p class="eco">${ico("check", "s")}${t("auth.lien_envoye")}</p>${r.lien_dev ? html`<p class="muted"><small>${t("auth.lien_dev")}</small><br><a href="${r.lien_dev}">${r.lien_dev}</a></p>` : ""}`);
  } catch (e) { erreur(e.message); }
}, { btn: f.querySelector("[type=submit]") });

formulaires.reinit = (f) => run(async () => {
  erreur("");
  try {
    exigerMdp(f);
    await api.post("/auth/reinitialiser", { jeton: new URLSearchParams(location.search).get("reset"), mot_de_passe: donnees(f).mot_de_passe });
    history.replaceState(null, "", location.pathname);
    toast(t("auth.reinit_ok"));
    mode = "connexion"; dessiner();
  } catch (e) { erreur(e.message); }
}, { btn: f.querySelector("[type=submit]") });
