// Vérifie que la politique de mot de passe du navigateur (static/js/mdp.js) donne exactement les mêmes résultats que le serveur
// (vecteurs générés par core/mot_de_passe.py dans tests/vecteurs_mdp.json), puis que le générateur ne produit que des mots de passe conformes.
import { readFileSync } from "node:fs";
import { criteresManquants, generer, niveau } from "../static/js/mdp.js";

const vecteurs = JSON.parse(readFileSync(new URL("../tests/vecteurs_mdp.json", import.meta.url), "utf8"));
let erreurs = 0;
for (const v of vecteurs) {
  const obtenu = criteresManquants(v.mdp, { email: v.email, noms: v.noms });
  if (JSON.stringify(obtenu) !== JSON.stringify(v.manque)) { erreurs++; console.error(`✗ « ${v.mdp} » : attendu ${JSON.stringify(v.manque)}, obtenu ${JSON.stringify(obtenu)}`); }
}
for (let i = 0; i < 500; i++) {
  const longueur = 8 + (i % 9), m = generer(longueur);
  if ([...m].length !== longueur || criteresManquants(m).length) { erreurs++; console.error(`✗ générateur : « ${m} »`); }
}
if (niveau("") !== 0 || niveau("abc") !== 1 || niveau("Zx9$kLm2") !== 2 || niveau("Zx9$kLm2Qw") !== 3 || niveau("Kiwi#Rapide42") !== 4) { erreurs++; console.error("✗ niveaux de force"); }
if (erreurs) { console.error(`${erreurs} erreur(s)`); process.exit(1); }
console.log(`Politique de mot de passe : ${vecteurs.length} vecteurs + 500 mots de passe générés — identiques au serveur.`);
