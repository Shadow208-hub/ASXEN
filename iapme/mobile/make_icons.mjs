// Dessine les sources d'icône et d'écran de démarrage (assets/*.png) à partir du logo IAPME, puis `capacitor-assets generate` produit toutes les tailles Android et iOS.
import sharp from "sharp";
import { mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const dossier = join(dirname(fileURLToPath(import.meta.url)), "assets");
mkdirSync(dossier, { recursive: true });
const BLEU = "#1B3FD1", NUIT = "#0E1330";
// Le logo est dessiné dans un repère 512×512 (centre 256,256 ; empreinte ≈ 108–434 × 96–420) puis agrandi/centré selon l'usage.
const logo = (taille, echelle, fond) => {
  const t = (taille / 512) * echelle, dx = taille / 2 - 271 * t, dy = taille / 2 - 258 * t;
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${taille}" height="${taille}" viewBox="0 0 ${taille} ${taille}">${fond ? `<rect width="${taille}" height="${taille}" fill="${fond}"/>` : ""}
  <g transform="translate(${dx} ${dy}) scale(${t})"><g stroke="#11183C" stroke-width="14" stroke-linejoin="round"><rect x="108" y="96" width="206" height="236" rx="26" fill="#F2C94C"/><rect x="168" y="140" width="206" height="236" rx="26" fill="#EE97AE"/><rect x="228" y="184" width="206" height="236" rx="26" fill="#F1F3F8"/></g>
  <g stroke="#11183C" stroke-width="12" stroke-linecap="round"><path d="M266 252h120M266 296h120M266 340h72"/></g></g></svg>`;
};
const png = (nom, svg) => sharp(Buffer.from(svg)).png().toFile(join(dossier, nom));
await png("icon-only.png", logo(1024, 1.0, BLEU));                  // iOS : carré plein sans transparence (le système arrondit les angles)
await png("icon-foreground.png", logo(1024, 0.78, null));           // Android adaptatif : le logo reste dans la zone centrale visible (66 %)
await png("icon-background.png", `<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024"><rect width="1024" height="1024" fill="${BLEU}"/></svg>`);
await png("splash.png", logo(2732, 0.42, BLEU));
await png("splash-dark.png", logo(2732, 0.42, NUIT));
console.log("✓ assets/ : icon-only, icon-foreground, icon-background, splash, splash-dark");
