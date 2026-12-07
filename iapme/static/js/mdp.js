// Politique de mot de passe (8 à 16 caractères) : règles, niveau de force, générateur.
// Reflet exact de core/mot_de_passe.py — les vecteurs de tests/vecteurs_mdp.json sont vérifiés des deux côtés (pytest + scripts/verifier_mdp.mjs). Le serveur reste l'autorité.
export const MIN = 8;
export const MAX = 16;
export const CRITERES = ["longueur", "minuscule", "majuscule", "chiffre", "symbole", "espace", "courant", "personnel", "suite"];

const BASES = new Set(["password", "motdepasse", "passw", "azerty", "azertyuiop", "qwerty", "qwertyuiop", "iloveyou", "welcome", "bienvenue", "admin", "administrateur", "administrator",
  "letmein", "monkey", "dragon", "football", "soleil", "doudou", "chouchou", "marseille", "bonjour", "bonsoir", "abcdef", "abcdefgh", "secret", "master",
  "iapme", "cameroun", "cameroon", "douala", "yaounde", "afrique", "africa", "senegal", "abidjan", "dakar", "changeme", "default", "login", "test", "motdepass"]);
const SUITES = ["0123456789", "abcdefghijklmnopqrstuvwxyz", "azertyuiop", "qsdfghjklm", "wxcvbn", "qwertyuiop", "asdfghjkl", "zxcvbnm"];
const inverse = (s) => [...s].reverse().join("");

function suiteEvidente(bas) {
  const c = [...bas];
  for (let i = 0; i + 4 <= c.length; i++) {
    const f = c.slice(i, i + 4).join(""), r = inverse(f);
    if (SUITES.some((s) => s.includes(f) || s.includes(r))) return true;
  }
  return false;
}

/** Codes des règles non respectées (« longueur_min », « longueur_max », « minuscule »…). Liste vide = accepté. */
export function criteresManquants(mdp, { email = "", noms = [] } = {}) {
  const c = [...mdp], n = c.length, manque = [];
  if (n < MIN) manque.push("longueur_min");
  if (n > MAX) manque.push("longueur_max");
  if (!c.some((x) => /\p{Ll}/u.test(x))) manque.push("minuscule");
  if (!c.some((x) => /\p{Lu}/u.test(x))) manque.push("majuscule");
  if (!c.some((x) => x >= "0" && x <= "9")) manque.push("chiffre");
  if (!c.some((x) => !/[\p{L}\p{N}]/u.test(x) && !/\s/u.test(x))) manque.push("symbole");
  if (c.some((x) => /\s/u.test(x))) manque.push("espace");
  const bas = mdp.toLowerCase();
  if (BASES.has(bas.replace(/[^a-z]+/g, ""))) manque.push("courant");
  const local = String(email || "").split("@")[0].toLowerCase();
  const morceaux = [local, ...local.split(/[^a-z0-9]+/)];
  const mots = noms.flatMap((x) => String(x || "").split(/[\s\-_'’.]+/)).filter((m) => [...m].length >= 3).map((m) => m.toLowerCase());
  if (morceaux.some((m) => m.length >= 4 && bas.includes(m)) || mots.some((m) => bas.includes(m))) manque.push("personnel");
  if (/(.)\1\1/su.test(bas) || suiteEvidente(bas)) manque.push("suite");
  return manque;
}

/** Une règle d'affichage (case à cocher) est « remplie » si aucun de ses codes n'est manquant. */
export const regleOk = (regle, manque) => !manque.some((m) => m === regle || m.startsWith(`${regle}_`));

/** 0 = vide · 1 = trop faible · 2 = correct · 3 = fort · 4 = très fort. */
export function niveau(mdp, ctx) {
  if (!mdp) return 0;
  if (criteresManquants(mdp, ctx).length) return 1;
  const n = [...mdp].length, distincts = new Set(mdp).size;
  return n >= 13 && distincts >= 10 ? 4 : n >= 10 ? 3 : 2;
}

const ALPHABETS = ["abcdefghijkmnpqrstuvwxyz", "ABCDEFGHJKLMNPQRSTUVWXYZ", "23456789", "!@#$%&*?+-="];      // sans caractères ambigus (0 O 1 l I)

function alea(max) {            // entier uniforme dans [0, max[ — rejet pour éviter le biais du modulo
  const b = new Uint32Array(1), limite = Math.floor(2 ** 32 / max) * max;
  let x;
  do { crypto.getRandomValues(b); x = b[0]; } while (x >= limite);
  return x % max;
}

/** Mot de passe aléatoire conforme (cryptographiquement sûr), 14 caractères par défaut. */
export function generer(longueur = 14, ctx = {}) {
  const n = Math.max(MIN, Math.min(MAX, longueur)), tous = ALPHABETS.join("");
  for (;;) {
    const c = ALPHABETS.map((a) => a[alea(a.length)]);
    while (c.length < n) c.push(tous[alea(tous.length)]);
    for (let i = c.length - 1; i > 0; i--) { const j = alea(i + 1); [c[i], c[j]] = [c[j], c[i]]; }
    const mdp = c.join("");
    if (!criteresManquants(mdp, ctx).length) return mdp;
  }
}
