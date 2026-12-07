// Assistant : répond d'abord depuis vos données (0 token) ; l'IA n'intervient que pour les questions ouvertes.
import { $, S, api, drawer, esc, formulaires, html, ico, mount, run, t, actions, donnees } from "../core.js";

let messages = [];      // { role: "user" | "assistant", content, source, tokens }
let tiroir = null;

const SUGGESTIONS = ["ia.s1", "ia.s2", "ia.s3", "ia.s4"];

function fil() {
  if (!messages.length) return html`<div class="stack"><p class="muted">${t("ia.intro")}</p><div class="puces">${SUGGESTIONS.map((k) => html`<button class="puce-choix" data-act="ia-suggestion" data-q="${t(k)}">${t(k)}</button>`)}</div></div>`;
  return html`<div class="fil" aria-live="polite">${messages.map((m) => m.role === "user" ? html`<div class="msg q">${m.content}</div>`
    : html`<div class="msg r">${m.content}${m.source ? html`<small>${m.source === "ia" ? t("ia.source_ia", { n: m.tokens }) : m.source === "cache" ? t("ia.source_cache") : t("ia.source_local")}</small>` : ""}</div>`)}</div>`;
}
function redessiner() {
  if (!tiroir?.el.isConnected) return;
  mount($(".corps", tiroir.el), fil());
  const c = $(".corps", tiroir.el); c.scrollTop = c.scrollHeight;
}

export function ouvrirAssistant() {
  tiroir = drawer({
    title: t("nav.assistant"), body: fil(),
    foot: html`<form class="row grow" data-form="ia" style="width:100%"><input name="question" class="grow" maxlength="500" placeholder="${t("ia.placeholder")}" autocomplete="off" autofocus aria-label="${t("ia.placeholder")}"><button class="btn primary icon" type="submit" aria-label="${t("ia.envoyer")}">${ico("send")}</button></form>`,
  });
  redessiner();
}

async function poser(question) {
  if (!question.trim()) return;
  const historique = messages.slice(-6).map((m) => ({ role: m.role, content: String(m.content).slice(0, 500) }));
  messages.push({ role: "user", content: question });
  redessiner();
  const r = await run(() => api.post("/assistant", { question, historique }));
  messages.push({ role: "assistant", content: r ? r.reponse : t("err.inconnue"), source: r?.source, tokens: r?.tokens });
  redessiner();
}
formulaires.ia = async (f) => { const q = f.elements.question.value; f.reset(); await poser(q); f.elements.question.focus(); };
actions["ia-suggestion"] = (el) => poser(el.dataset.q);
