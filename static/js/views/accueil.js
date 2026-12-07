// Accueil : l'essentiel du mois en un coup d'œil, puis ce qu'il y a à faire.
import { S, actions, api, html, ico, moduleActif, money, moneyCompact, mount, pct, peut, raw, run, t, tn, dateCourte, num, peutGerer, can } from "../core.js";
import { rafraichirVue } from "../main.js";

const COULEURS_AGE = { non_echu: "var(--bleu)", j1_30: "var(--jaune)", j31_60: "color-mix(in srgb, var(--jaune) 50%, var(--tampon))", j61_90: "color-mix(in srgb, var(--jaune) 20%, var(--tampon))", j90_plus: "var(--tampon)" };

function kpi(libelle, valeur, evolution, { couleur = true, sous = "" } = {}) {
  const cls = evolution == null ? "flat" : !couleur ? "flat" : evolution >= 0 ? "up" : "down";
  const m = money(valeur), taille = m.length > 15 ? "xl" : m.length > 12 ? "l" : "";
  return html`<div class="kpi"><span class="lbl">${libelle}</span><span class="val num ${taille}">${m}</span>
    <span class="sub">${evolution == null ? sous || t("home.pas_de_reference") : html`<span class="delta ${cls}">${pct(evolution)}</span> ${t("home.vs_precedent")}`}</span></div>`;
}

function graphique(serie) {
  const W = 600, H = 190, bas = 22, haut = 10, n = serie.length, pas = W / n, bw = Math.max(4, pas - 4);
  const max = Math.max(1, ...serie.map((p) => p.ca));
  const y = (v) => H - bas - ((Math.max(0, v) / max) * (H - bas - haut));
  const barres = serie.map((p, i) => {
    const h = Math.max(p.ca > 0 ? 2 : 0, H - bas - y(p.ca));
    return `<rect class="barre${i === n - 1 ? "" : ""}" x="${(i * pas + (pas - bw) / 2).toFixed(1)}" y="${(H - bas - h).toFixed(1)}" width="${bw.toFixed(1)}" height="${h.toFixed(1)}" rx="2"><title>${dateCourte(p.date)} · ${money(p.ca)}</title></rect>`;
  }).join("");
  return html`<svg class="graphe" viewBox="0 0 ${W} ${H}" role="img" aria-label="${t("home.graphe_aria")}" preserveAspectRatio="none">
    <line class="axe" x1="0" x2="${W}" y1="${H - bas}" y2="${H - bas}"/>
    ${raw(barres)}
    <text x="0" y="${H - 5}">${dateCourte(serie[0].date)}</text><text x="${W / 2}" y="${H - 5}" text-anchor="middle">${dateCourte(serie[Math.floor(n / 2)].date)}</text><text x="${W}" y="${H - 5}" text-anchor="end">${dateCourte(serie[n - 1].date)}</text>
    <text x="0" y="${haut + 2}">${moneyCompact(max)}</text></svg>`;
}

function classement(liste, vide) {
  if (!liste.length) return html`<p class="muted" style="padding:14px 0">${vide}</p>`;
  const max = Math.max(...liste.map((x) => x.montant), 1);
  return html`<div class="rang">${liste.map((x) => html`<div class="r"><span class="titre" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${x.nom}</span><span class="num" style="font-weight:600">${money(x.montant)}</span><div class="jauge"><i style="width:${Math.max(3, (x.montant / max) * 100)}%"></i></div></div>`)}</div>`;
}

export default {
  titre: () => t("nav.accueil"),
  actions: () => html`<a class="btn primary" href="#/caisse">${ico("caisse")}${t("home.vendre")}</a>`,
  async monter(el) {
    const [d, commerce, agri] = await Promise.all([api.get("/dashboard"),
      moduleActif("commerce") && peut("commerce.lire") ? api.get("/commerce/apercu").catch(() => null) : null,
      moduleActif("agriculture") && peut("agriculture.lire") ? api.get("/agriculture/apercu").catch(() => null) : null]);
    const sites = (commerce?.ventes_par_site.sites || []).filter((x) => x.ca_ht > 0);
    const neuf = d.ca.mois === 0 && d.ca.precedent === 0 && d.creances.total === 0 && d.stock.valeur === 0 && d.top_produits.length === 0 && d.depenses.mois === 0;
    const a = d.a_faire;
    const taches = [
      [a.factures_en_retard, "late", tn("home.todo_retard", a.factures_en_retard), "#/ventes/en_retard"],
      [a.devis_en_attente, "", tn("home.todo_devis", a.devis_en_attente), "#/ventes/devis"],
      [commerce ? 0 : a.stock_bas, "", tn("home.todo_stock", a.stock_bas), "#/stock/bas"],           // avec le module Commerce, la prévision (rupture + stock bas) prend le relais
      [a.brouillons, "", tn("home.todo_brouillons", a.brouillons), "#/ventes/brouillon"],
      [commerce?.a_reapprovisionner || 0, commerce?.en_rupture ? "late" : "", tn("home.todo_reappro", commerce?.a_reapprovisionner || 0), "#/stock/appro"],
    ].filter((x) => x[0] > 0);
    const age = d.creances.age, totalAge = Object.values(age).reduce((s, v) => s + v, 0);

    mount(el, html`
      ${neuf ? html`<section class="bloc" style="margin:10px 0 28px"><h2>${t("home.demarrer")}</h2>
        <div class="grid3" style="margin-top:14px">
          <a class="plan" href="#/stock" style="text-decoration:none;color:inherit"><b>${t("home.etape_produits")}</b><span class="muted">${t("home.etape_produits_d")}</span></a>
          <a class="plan" href="#/caisse" style="text-decoration:none;color:inherit"><b>${t("home.etape_vente")}</b><span class="muted">${t("home.etape_vente_d")}</span></a>
          ${can("owner", "admin") ? html`<button class="plan" data-act="demo" style="text-align:left;border:0;font:inherit;color:inherit;cursor:pointer"><b>${t("home.etape_demo")}</b><span class="muted">${t("home.etape_demo_d")}</span></button>` : ""}
        </div></section>` : ""}
      <section class="kpis" aria-label="${t("home.ce_mois")}">
        ${kpi(t("home.ca"), d.ca.mois, d.ca.evolution)}
        ${kpi(t("home.encaisse"), d.encaisse.mois, d.encaisse.evolution)}
        ${kpi(t("home.depenses"), d.depenses.mois, d.depenses.evolution, { couleur: false })}
        ${kpi(t("home.resultat"), d.resultat.mois, null, { sous: d.marge.pct != null ? t("home.marge", { n: num(d.marge.pct, 1) }) : t("home.indicatif") })}
      </section>
      <div class="cols">
        <div class="stack l">
          <section class="bloc"><h2>${t("home.ventes_30j")}<small>${t("home.hors_taxes")}</small></h2>${graphique(d.serie_30j)}</section>
          <section class="bloc"><h2>${t("home.creances")}<small class="num">${money(d.creances.total)}</small></h2>
            ${totalAge > 0 ? html`<div class="age" style="margin-top:14px" role="img" aria-label="${t("home.creances_age")}">${Object.entries(age).filter(([, v]) => v > 0).map(([k, v]) => html`<i style="flex:${v};background:${COULEURS_AGE[k]}" title="${t("age." + k)} · ${money(v)}"></i>`)}</div>
              <div class="legende">${Object.entries(age).filter(([, v]) => v > 0).map(([k, v]) => html`<span><b style="background:${COULEURS_AGE[k]}"></b>${t("age." + k)} <span class="num">${money(v)}</span></span>`)}</div>`
              : html`<p class="muted" style="padding:14px 0">${t("home.aucune_creance")}</p>`}
          </section>
        </div>
        <div class="stack l">
          <section class="bloc"><h2>${t("home.a_faire")}</h2>
            ${taches.length ? html`<div class="todo">${taches.map(([n, cls, texte, lien]) => html`<button class="${cls}" data-act="aller" data-href="${lien}"><span class="n num">${n}</span><span class="t">${texte}</span></button>`)}</div>` : html`<p class="muted" style="padding:14px 0">${t("home.rien_a_faire")}</p>`}
          </section>
          ${sites.length > 1 ? html`<section class="bloc"><h2>${t("home.ventes_site")}<small>${t("home.30j")}</small></h2>${classement(sites.map((x) => ({ nom: x.nom, montant: x.ca_ht })), t("home.pas_de_ventes"))}</section>` : ""}
          ${agri && (agri.parcelles > 0) ? html`<section class="bloc"><h2>${t("home.cultures")}<small><button class="btn ghost sm" data-act="aller" data-href="#/agriculture">${t("home.ouvrir")}</button></small></h2>
            <div class="todo"><button data-act="aller" data-href="#/agriculture/cultures"><span class="n num">${agri.cultures_en_cours}</span><span class="t">${t("home.cultures_en_cours", { ha: num(agri.superficie_en_culture_ha, 1) })}</span></button></div></section>` : ""}
          <section class="bloc"><h2>${t("home.top_produits")}<small>${t("home.30j")}</small></h2>${classement(d.top_produits, t("home.pas_de_ventes"))}</section>
          <section class="bloc"><h2>${t("home.top_clients")}<small>${t("home.30j")}</small></h2>${classement(d.top_clients, t("home.pas_de_ventes"))}</section>
        </div>
      </div>`);
  },
};

actions.aller = (el) => { location.hash = el.dataset.href; };
actions.demo = (el) => run(async () => { await api.post("/entreprise/demo"); rafraichirVue(); }, { btn: el, ok: t("home.demo_ok") });
