// Vérifie que static/js/telephone.js donne les mêmes résultats que core/telephone.py (vecteurs partagés tests/vecteurs_tel.json).
import { readFileSync } from "node:fs";
import { e164 } from "../static/js/telephone.js";
const vecteurs = JSON.parse(readFileSync(new URL("../tests/vecteurs_tel.json", import.meta.url), "utf8"));
let ko = 0;
for (const [numero, pays, attendu] of vecteurs) {
  const r = e164(numero, pays);
  if (r !== attendu) { ko++; console.error(`ÉCHEC e164(${JSON.stringify(numero)}, ${JSON.stringify(pays)}) = ${r} ; attendu ${attendu}`); }
}
if (ko) process.exit(1);
console.log(`OK : ${vecteurs.length} vecteurs de téléphone`);
