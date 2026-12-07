// Vérifie que toutes les clés utilisées dans le code existent dans fr/en/es/pt et que les {variables} concordent.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
const racine = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "static", "js");
const dicts = {};
for (const l of ["fr", "en", "es", "pt"]) dicts[l] = (await import(path.join(racine, "i18n", `${l}.js`))).default;
const fichiers = [];
(function parcourir(d) { for (const f of fs.readdirSync(d, { withFileTypes: true })) { const p = path.join(d, f.name); if (f.isDirectory()) { if (f.name !== "i18n") parcourir(p); } else if (p.endsWith(".js")) fichiers.push(p); } })(racine);
const prefixes = "abo age auth bandeau caisse clients commun compo dep err home ia imp nav pal quota reg st stock type usage ventes mode motif cat role pay mod ent etab trf cmd rea agri jour sec mdp verrou".split(" ");
const re = new RegExp(`["'\`]((?:${prefixes.join("|")})\\.[a-zA-Z0-9_.]+)["'\`]`, "g");
const cles = new Set();
const PERMISSIONS = new Set(["stock.transferer"]);          // noms de permissions serveur, pas des clés de traduction
for (const f of fichiers) { const s = fs.readFileSync(f, "utf8"); for (const m of s.matchAll(re)) cles.add(m[1]); }
// clés construites dynamiquement
const dyn = {
  "type.": ["facture", "devis", "avoir"], "mode.": ["especes", "mobile_money", "carte", "virement", "cheque", "autre"],
  "cat.": ["achats", "loyer", "energie", "telecom", "transport", "carburant", "restauration", "fournitures", "salaires", "marketing", "services", "taxes", "equipement", "autres"],
  "motif.": ["initial", "achat", "vente", "retour", "ajustement", "inventaire", "annulation"],
  "reg.": ["entreprise", "modules", "abonnement", "equipe", "usage", "activite"],
  "cmd.st_": ["brouillon", "confirmee", "partielle", "terminee", "annulee"], "agri.st_": ["planifiee", "en_cours", "recoltee", "abandonnee"],
  "agri.op_": ["semis", "fertilisation", "traitement", "irrigation", "desherbage", "main_oeuvre", "entretien", "autre"], "agri.onglet_": ["apercu", "cultures", "parcelles"],
  "etab.type_": ["siege", "agence", "point_vente", "depot"], "stock.onglet_": ["produits", "sites", "appro"], "ventes.onglet_": ["documents", "commandes"],
  "mod.secteur_": ["commerce", "agriculture", "transport", "btp", "services", "industrie", "autre"], "mod.": ["commerce", "agriculture", "transport", "btp", "services", "industrie", "commerce_desc", "agriculture_desc", "transport_desc", "btp_desc", "services_desc", "industrie_desc"],
  "cmd.sens_": ["client", "fournisseur"], "cmd.vide_": ["client", "fournisseur", "client_texte", "fournisseur_texte"], "cmd.nouvelle_": ["client", "fournisseur"],
  "jour.": ["commande.client.creee", "commande.fournisseur.creee", "commande.confirmee", "commande.modifiee", "commande.recue", "commande.facturee", "commande.annulee", "commande.supprimee", "culture.creee", "culture.modifiee", "demo.chargee", "devis.accepte", "devis.converti", "document.analyse", "encaissement.annule", "encaissement.cree", "entrepot.cree", "entrepot.modifie", "entrepot.supprime", "entreprise.modifiee", "entreprise.secteur", "equipe.ajout", "equipe.modification", "etablissement.cree", "etablissement.modifie", "etablissement.supprime", "exploitation.creee", "exploitation.modifiee", "exploitation.supprimee", "module.active", "module.desactive", "operation.creee", "operation.supprimee", "parcelle.creee", "parcelle.modifiee", "parcelle.supprimee", "piece.annulee", "piece.creee", "piece.emise", "piece.modifiee", "piece.supprimee", "recolte.creee", "recolte.supprimee", "relance.envoyee", "saison.creee", "saison.modifiee", "stock.transfert", "utilisateur.mdp_change", "auth.connexion", "auth.echec", "auth.verrouillage", "utilisateur.mdp_reinitialise", "utilisateur.deconnexion_globale", "utilisateur.2fa_active", "utilisateur.2fa_desactive", "equipe.mdp_change", "equipe.2fa_reinitialise", "import.produits", "import.clients", "abonnement.checkout"], "role.": ["owner", "admin", "manager", "employee", "owner_d", "admin_d", "manager_d", "employee_d"],
  "ventes.wa_st_": ["accepte", "envoye", "remis", "lu", "echec"], "abo.st_": ["en_attente", "reussi", "echoue", "rembourse", "annule"], "pay.": ["stripe", "paypal", "flutterwave", "sandbox", "payunit", "mtn_momo", "orange_money", "wave", "airtel_money", "mpesa", "moov_money", "cinetpay", "paystack", "virement", "m_carte", "m_apple_pay", "m_google_pay", "m_sepa", "m_wallets", "m_paypal", "m_mobile_money", "m_virement", "m_test"],
  "imp.champ.": ["nom", "reference", "code_barres", "categorie", "unite", "prix_vente", "prix_achat", "tva", "seuil_alerte", "stock", "contact", "email", "telephone", "adresse", "ville", "pays", "numero_fiscal"],
  "mdp.c_": ["longueur", "minuscule", "majuscule", "chiffre", "symbole", "espace", "courant", "personnel", "suite"], "mdp.f_": ["vide", "faible", "correct", "fort", "tres_fort"],
  "age.": ["non_echu", "j1_30", "j31_60", "j61_90", "j90_plus"],
};
for (const [p, v] of Object.entries(dyn)) for (const x of v) cles.add(p + x);
for (const k of ["home.todo_retard", "home.todo_devis", "home.todo_stock", "home.todo_brouillons", "home.todo_reappro"]) { cles.delete(k); cles.add(`${k}.1`); cles.add(`${k}.n`); }
for (const k of ["abo.mensuel", "abo.annuel"]) cles.add(k);
cles.delete("sec.codes_restants"); cles.add("sec.codes_restants.1"); cles.add("sec.codes_restants.n");
for (const k of PERMISSIONS) cles.delete(k);
for (const k of [...cles]) if (k.endsWith(".") || ["type.", "mode.", "cat.", "motif.", "imp.champ", "abo.st_"].includes(k)) cles.delete(k);
const vars = (s) => [...String(s).matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort().join(",");
let erreurs = 0;
for (const k of [...cles].sort()) {
  for (const l of Object.keys(dicts)) if (!(k in dicts[l])) { console.log(`MANQUE ${l}: ${k}`); erreurs++; }
  if (k in dicts.fr) for (const l of ["en", "es", "pt"]) if (k in dicts[l] && vars(dicts[l][k]) !== vars(dicts.fr[k])) { console.log(`VARIABLES ${l}: ${k} (${vars(dicts.fr[k])} ≠ ${vars(dicts[l][k])})`); erreurs++; }
}
for (const l of Object.keys(dicts)) for (const k of Object.keys(dicts[l])) if (!cles.has(k)) console.log(`INUTILISÉE ${l}: ${k}`);
console.log(erreurs ? `${erreurs} problème(s)` : `OK : ${cles.size} clés × 4 langues`);
process.exit(erreurs ? 1 : 0);
