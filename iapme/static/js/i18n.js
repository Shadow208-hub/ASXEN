// Traductions : fr (référence, toujours chargé) + en / es / pt à la demande. Clé absente → français → clé.
import fr from "./i18n/fr.js";

export const LANGUES = { fr: "Français", en: "English", es: "Español", pt: "Português" };
let dict = fr;
let lang = "fr";

export async function setLang(code) {
  const l = LANGUES[code] ? code : "en";
  dict = l === "fr" ? fr : (await import(`./i18n/${l}.js`)).default;
  lang = l;
  document.documentElement.lang = l;
  return l;
}
export const getLang = () => lang;
export function t(key, vars) {
  let s = dict[key] ?? fr[key] ?? key;
  if (vars) s = s.replace(/\{(\w+)\}/g, (_, n) => (vars[n] ?? ""));
  return s;
}
/** Pluriel simple : clés « k.1 » (n = 1) et « k.n » (autres). */
export const tn = (key, n, vars = {}) => t(n === 1 ? `${key}.1` : `${key}.n`, { n, ...vars });
