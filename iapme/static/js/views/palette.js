// Palette de commandes (Ctrl/Cmd + K) : aller quelque part, créer, retrouver une vente / un client / un produit.
import { api, calque, debounce, esc, html, ico, money, moduleActif, mount, peut, raw, t, can, peutGerer } from "../core.js";
import { ouvrirAssistant } from "./assistant.js";

const sans = (s) => String(s).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

function commandes() {
  const aller = (h) => () => { location.hash = h; };
  const ventes = () => import("./ventes.js");
  const l = [
    [t("pal.nouvelle_vente"), "caisse", aller("#/caisse"), "caisse vente encaisser pos"],
    [t("pal.nouvelle_facture"), "receipt", async () => (await ventes()).ouvrirComposeur({ type: "facture" }), "facture invoice"],
    [t("pal.nouveau_devis"), "receipt", async () => (await ventes()).ouvrirComposeur({ type: "devis" }), "devis quote presupuesto orcamento"],
    [t("pal.scanner_ticket"), "camera", aller("#/depenses/scan"), "ticket scan ocr depense recu"],
    [t("pal.nouveau_client"), "users", async () => (await import("./clients.js")).ouvrirClient(), "client customer cliente"],
    [t("pal.nouveau_produit"), "box", async () => (await import("./stock.js")).ouvrirProduit(), "produit product stock article"],
    [t("nav.accueil"), "home", aller("#/accueil"), "accueil home dashboard"], [t("nav.ventes"), "receipt", aller("#/ventes"), "ventes sales"],
    [t("nav.stock"), "box", aller("#/stock"), "stock produits inventory"], [t("nav.clients"), "users", aller("#/clients"), "clients creances"],
    [t("nav.depenses"), "wallet", aller("#/depenses"), "depenses expenses"], [t("nav.reglages"), "sliders", aller("#/reglages"), "reglages settings"],
    [t("stock.onglet_sites"), "warehouse", aller("#/stock/sites"), "entrepots warehouse sites depots transfert"], [t("stock.onglet_appro"), "truck", aller("#/stock/appro"), "approvisionnement reappro commande fournisseur purchase"],
    [t("ventes.onglet_commandes"), "clipboard", aller("#/ventes/commandes"), "commandes orders pedidos"], [t("reg.modules"), "grid", aller("#/reglages/modules"), "modules secteur sector"],
    ...(moduleActif("agriculture") && peut("agriculture.lire") ? [[t("nav.agriculture"), "leaf", aller("#/agriculture"), "agriculture cultures parcelles recolte farm"]] : []),
    [t("nav.abonnement"), "card", aller("#/reglages/abonnement"), "abonnement plan paiement subscription"], [t("nav.assistant"), "spark", () => ouvrirAssistant(), "assistant ia"],
  ];
  return l.map(([label, icon, run, mots]) => ({ label, icon, run, mots: sans(label + " " + mots) }));
}

export function ouvrirPalette() {
  const el = document.createElement("div");
  el.className = "palette"; el.setAttribute("role", "dialog"); el.setAttribute("aria-modal", "true"); el.setAttribute("aria-label", t("pal.ouvrir"));
  el.innerHTML = `<input type="text" placeholder="${esc(t("pal.placeholder"))}" aria-label="${esc(t("pal.placeholder"))}" autocomplete="off" role="combobox" aria-expanded="true"><ul role="listbox"></ul>`;
  const ferme = calque(el);
  const input = el.querySelector("input"), ul = el.querySelector("ul");
  input.focus({ preventScroll: true });
  const base = commandes();
  let items = [], idx = 0, seq = 0;

  const dessiner = () => {
    let groupe = null;
    ul.innerHTML = items.map((it, i) => {
      const g = it.groupe && it.groupe !== groupe ? `<li class="grp">${esc((groupe = it.groupe))}</li>` : "";
      return `${g}<li><button type="button" role="option" data-i="${i}" aria-selected="${String(i === idx)}"><span class="faint">${ico(it.icon, "s").s}</span><span class="grow">${esc(it.label)}</span>${it.detail ? `<span class="muted num">${esc(it.detail)}</span>` : ""}</button></li>`;
    }).join("") || `<li class="grp">${esc(t("pal.rien"))}</li>`;
    ul.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: "nearest" });
  };
  const chercher = async () => {
    const n = ++seq, q = sans(input.value.trim());
    const locales = (q ? base.filter((c) => q.split(/\s+/).every((m) => c.mots.includes(m))) : base.slice(0, 8)).map((c) => ({ ...c, groupe: t("pal.actions") }));
    items = locales; idx = 0; dessiner();
    if (q.length < 2) return;
    const brut = input.value.trim();
    const [pcs, cls, prs] = await Promise.all([api.get("/pieces", { q: brut, limite: 5 }), api.get("/clients", { q: brut, limite: 5 }), api.get("/produits", { q: brut, limite: 5 })].map((p) => p.catch(() => ({ items: [] }))));
    if (n !== seq) return;
    const ventes = () => import("./ventes.js");
    items = [
      ...locales,
      ...pcs.items.map((p) => ({ label: `${p.numero || t("st.brouillon")} · ${p.client_nom || "—"}`, detail: money(p.total, p.devise), icon: "receipt", groupe: t("nav.ventes"), run: async () => (await ventes()).ouvrirPiece(p.id) })),
      ...cls.items.map((c) => ({ label: c.nom, detail: c.solde > 0 ? money(c.solde) : "", icon: "users", groupe: t("nav.clients"), run: async () => (await import("./clients.js")).ouvrirClient(c.id) })),
      ...prs.items.map((p) => ({ label: p.nom, detail: money(p.prix_vente), icon: "box", groupe: t("nav.stock"), run: async () => (await import("./stock.js")).ouvrirProduit(p.id) })),
    ];
    dessiner();
  };
  const choisir = (i) => { const it = items[i]; if (!it) return; ferme(); setTimeout(() => it.run(), 0); };
  input.addEventListener("input", debounce(chercher, 160));
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); idx = Math.min(items.length - 1, idx + 1); dessiner(); } else if (e.key === "ArrowUp") { e.preventDefault(); idx = Math.max(0, idx - 1); dessiner(); } else if (e.key === "Enter") { e.preventDefault(); choisir(idx); }
  });
  ul.addEventListener("mousedown", (e) => { const b = e.target.closest("[data-i]"); if (b) { e.preventDefault(); choisir(+b.dataset.i); } });
  chercher();
}
