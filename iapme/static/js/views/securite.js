// Sécurité du compte (Réglages › Mon compte) : changer le mot de passe, double authentification (TOTP + codes de secours), déconnexion de tous les appareils.
import { S, actions, api, confirmer, definirJeton, donnees, drawer, effacerJeton, estApp, formulaires, html, modal, mount, quand, raw, run, store, t, telecharger, tn, toast } from "../core.js";
import { deconnecter } from "../main.js";
import { activerVerrou, desactiverVerrou, verrouActive, verrouPossible } from "../verrou.js";
import { champMdp, copier, exigerMdp } from "../mdp_ui.js";
import qrcode from "../vendor/qrcode.mjs";

export async function blocSecurite(el) {
  let s;
  try { s = await api.get("/auth/securite"); } catch { return; }
  const verrou = await verrouPossible(), proprio = S.user?.role === "owner";
  mount(el, html`<div class="secu">
    <div><span class="txt"><b>${t("reg.changer_mdp")}</b><small>${s.mdp_change_le ? t("sec.mdp_change", { d: quand(s.mdp_change_le) }) : t("sec.mdp_jamais")}</small></span><button class="btn" data-act="mdp">${t("reg.changer_mdp")}</button></div>
    <div><span class="txt"><b>${t("sec.2fa")} <span class="badge ${s.totp_actif ? "ok" : "plain"}">${t(s.totp_actif ? "sec.2fa_active" : "sec.2fa_inactive")}</span></b>
      <small>${t("sec.2fa_aide")}${s.totp_actif ? ` ${tn("sec.codes_restants", s.codes_secours_restants)}.` : ""}</small></span>
      <button class="btn ${s.totp_actif ? "" : "primary"}" data-act="${s.totp_actif ? "2fa-desactiver" : "2fa-activer"}">${t(s.totp_actif ? "sec.2fa_desactiver" : "sec.2fa_activer")}</button></div>
    <div><span class="txt"><b>${t("sec.partout")}</b><small>${t("sec.partout_aide")}${s.derniere_connexion ? ` ${t("sec.derniere_connexion", { d: quand(s.derniere_connexion) })}.` : ""}</small></span><button class="btn" data-act="deco-partout">${t("sec.partout")}</button></div>
    ${verrou ? html`<div><span class="txt"><b>${t("sec.verrou")} <span class="badge ${verrouActive() ? "ok" : "plain"}">${t(verrouActive() ? "sec.2fa_active" : "sec.2fa_inactive")}</span></b><small>${t("sec.verrou_aide")}</small></span><button class="btn ${verrouActive() ? "" : "primary"}" data-act="verrou-bascule">${t(verrouActive() ? "sec.verrou_desactiver" : "sec.verrou_activer")}</button></div>` : ""}
    <div><span class="txt"><b>${t("sec.supprimer")}</b><small>${t(proprio ? "sec.supprimer_aide_proprio" : "sec.supprimer_aide_membre")}</small></span><button class="btn danger" data-act="compte-supprimer">${t("sec.supprimer")}</button></div>
  </div>`);
}
const recharger = () => { const z = document.getElementById("securite"); if (z) blocSecurite(z); };

/* ---------------------------------------------------------------- changer le mot de passe */
let mMdp = null;
actions.mdp = () => {
  mMdp = modal({ title: t("reg.changer_mdp"), body: html`<form id="f-mdp" class="stack" data-form="mdp"><label class="field"><span>${t("reg.ancien_mdp")}</span><input type="password" name="ancien" required autocomplete="current-password" autofocus></label>
    ${champMdp({ nom: "nouveau", libelle: t("reg.nouveau_mdp") })}</form>`,
  actionsHtml: html`<button class="btn" data-act="fermer">${t("commun.annuler")}</button><button class="btn primary" type="submit" form="f-mdp">${t("commun.enregistrer")}</button>` });
};
formulaires.mdp = (f) => run(async () => {
  exigerMdp(f, "nouveau");
  const r = await api.post("/auth/changer-mot-de-passe", donnees(f));
  if (r.access_token) definirJeton(r.access_token);          // les autres appareils sont déconnectés ; celui-ci garde sa session
  mMdp.close(); toast(t("reg.mdp_ok")); recharger();
}, { btn: document.querySelector('[form="f-mdp"]') });

/* ---------------------------------------------------------------- déconnexion de tous les appareils */
actions["deco-partout"] = async (el) => {
  if (!(await confirmer(t("sec.partout_confirmer"), { danger: true, ok: t("sec.partout") }))) return;
  run(async () => { const r = await api.post("/auth/deconnexion-globale"); definirJeton(r.access_token); toast(t("sec.partout_ok")); }, { btn: el });
};

/* ---------------------------------------------------------------- activer la double authentification */
let tiroir = null;
const groupes = (cle) => cle.match(/.{1,4}/g).join(" ");
actions["2fa-activer"] = (el) => run(async () => {
  const p = await api.post("/auth/2fa/preparer");
  const qr = qrcode(0, "M");
  qr.addData(p.uri); qr.make();
  const svg = qr.createSvgTag({ cellSize: 4, margin: 4, scalable: true, title: t("sec.2fa"), alt: t("sec.2fa_etape2") });
  tiroir = drawer({ title: t("sec.2fa"), body: html`<form id="f-2fa" class="stack l" data-form="2fa-activer">
    <p class="etape"><b>1</b><span>${t("sec.2fa_etape1")}</span></p>
    <p class="etape"><b>2</b><span>${t("sec.2fa_etape2")}</span></p>
    <div class="qr">${raw(svg)}</div>
    <div class="stack s"><small class="muted">${t("sec.cle")}</small><div class="cle-2fa">${groupes(p.secret)}</div>
      <div class="row wrap"><a class="btn" href="${p.uri}">${t("sec.ouvrir_app")}</a><button type="button" class="btn" data-act="2fa-copier-cle" data-cle="${p.secret}">${t("sec.copier_cle")}</button></div></div>
    <p class="etape"><b>3</b><span>${t("sec.2fa_etape3")}</span></p>
    <label class="field"><span>${t("sec.code")}</span><input name="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9 ]{6,7}" maxlength="7" required placeholder="123 456"></label></form>`,
  foot: html`<button class="btn primary" type="submit" form="f-2fa">${t("sec.verifier_activer")}</button>`, onClose: recharger });
}, { btn: el });
actions["2fa-copier-cle"] = async (el) => { if (await copier(el.dataset.cle)) toast(t("mdp.copie")); };

formulaires["2fa-activer"] = (f) => run(async () => {
  const r = await api.post("/auth/2fa/activer", { code: donnees(f).code });
  toast(t("sec.2fa_ok"));
  const texte = r.codes_secours.join("\n");
  tiroir.title(t("sec.codes_titre"));
  tiroir.set(html`<div class="stack l"><p class="muted">${t("sec.codes_aide")}</p><ul class="codes-secours">${r.codes_secours.map((c) => html`<li>${c}</li>`)}</ul>
    <div class="row wrap"><button class="btn" data-act="2fa-copier-codes" data-codes="${texte}">${t("sec.copier_codes")}</button>${estApp() ? "" : html`<button class="btn" data-act="2fa-telecharger-codes" data-codes="${texte}">${t("sec.telecharger_codes")}</button>`}</div></div>`,
  html`<button class="btn primary" data-act="fermer">${t("sec.termine")}</button>`);
}, { btn: document.querySelector('[form="f-2fa"]') });
actions["2fa-copier-codes"] = async (el) => { if (await copier(el.dataset.codes)) toast(t("mdp.copie")); };
actions["2fa-telecharger-codes"] = (el) => telecharger(new Blob([`IAPME — ${t("sec.codes_titre")}\n\n${el.dataset.codes}\n`], { type: "text/plain" }), "iapme-codes-secours.txt");

/* ---------------------------------------------------------------- désactiver */
let mOff = null;
actions["2fa-desactiver"] = () => {
  mOff = modal({ title: t("sec.desactiver_titre"), body: html`<form id="f-2fa-off" class="stack" data-form="2fa-desactiver"><p class="muted">${t("sec.desactiver_aide")}</p>
    <label class="field"><span>${t("auth.mdp")}</span><input type="password" name="mot_de_passe" required autocomplete="current-password" autofocus></label>
    <label class="field"><span>${t("auth.code_2fa")}</span><input name="code" required autocomplete="one-time-code" maxlength="20"></label></form>`,
  actionsHtml: html`<button class="btn" data-act="fermer">${t("commun.annuler")}</button><button class="btn danger" type="submit" form="f-2fa-off">${t("sec.2fa_desactiver")}</button>` });
};
formulaires["2fa-desactiver"] = (f) => run(async () => {
  await api.post("/auth/2fa/desactiver", donnees(f));
  mOff.close(); toast(t("sec.2fa_off_ok")); recharger();
}, { btn: document.querySelector('[form="f-2fa-off"]') });

/* ---------------------------------------------------------------- verrouillage de l'application (mobile) */
actions["verrou-bascule"] = () => run(async () => {
  if (verrouActive()) desactiverVerrou();
  else if (!(await activerVerrou())) return toast(t("sec.verrou_echec"), "err");
  toast(t(verrouActive() ? "sec.verrou_ok" : "sec.verrou_off_ok")); recharger();
});

/* ---------------------------------------------------------------- suppression définitive du compte */
let mSup = null;
actions["compte-supprimer"] = async () => {
  const proprio = S.user?.role === "owner", s = await api.get("/auth/securite").catch(() => ({}));
  mSup = modal({ title: t("sec.supprimer"), body: html`<form id="f-sup" class="stack" data-form="compte-supprimer"><p class="muted">${t(proprio ? "sec.supprimer_detail_proprio" : "sec.supprimer_detail_membre")}</p>
    <label class="field"><span>${t("auth.mdp")}</span><input type="password" name="mot_de_passe" required autocomplete="current-password" autofocus></label>
    ${s.totp_actif ? html`<label class="field"><span>${t("auth.code_2fa")}</span><input name="code" required autocomplete="one-time-code" maxlength="20"></label>` : ""}
    <label class="check"><input type="checkbox" name="confirmer" required>${t("sec.supprimer_confirmer")}</label></form>`,
  actionsHtml: html`<button class="btn" data-act="fermer">${t("commun.annuler")}</button><button class="btn danger" type="submit" form="f-sup">${t("sec.supprimer_def")}</button>` });
};
formulaires["compte-supprimer"] = (f) => run(async () => {
  const d = donnees(f);
  await api.post("/auth/compte/supprimer", { mot_de_passe: d.mot_de_passe, code: d.code || undefined, confirmer: f.elements.confirmer.checked });
  mSup.close(); store.del("verrou"); await effacerJeton(); deconnecter(); toast(t("sec.supprimer_ok"));
}, { btn: document.querySelector('[form="f-sup"]') });
