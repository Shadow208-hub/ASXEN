// File d'attente des ventes de caisse hors ligne. Chaque vente porte une clé d'idempotence : rejouer ne duplique jamais.
import { api, ApiError, S, bus, store } from "./core.js";

const CLE = "file_ventes";
const REJETS = "ventes_rejetees";
export const enAttente = () => store.get(CLE, []);
export const rejetees = () => store.get(REJETS, []);
export const effacerRejets = () => { store.del(REJETS); bus.emit("file"); };

export function empiler(vente) {
  const f = enAttente();
  f.push(vente);
  if (!store.set(CLE, f)) throw new Error("storage");
  bus.emit("file");
}

let enCours = false;
export async function synchroniser() {
  if (enCours || !S.token || !navigator.onLine) return 0;
  enCours = true;
  let envoyees = 0;
  try {
    for (;;) {
      const f = enAttente();
      if (!f.length) break;
      try {
        await api.post("/pieces/vente-rapide", f[0]);
      } catch (e) {
        if (!(e instanceof ApiError) || e.status === 0 || e.status === 401 || e.status >= 500) break;     // réseau / session / serveur : on réessaiera
        store.set(REJETS, [...rejetees(), { vente: f[0], raison: e.message, le: new Date().toISOString() }]);   // refus définitif (stock, quota…)
      }
      store.set(CLE, enAttente().slice(1));
      envoyees += 1;
    }
  } finally { enCours = false; bus.emit("file"); }
  return envoyees;
}

addEventListener("online", () => { S.online = true; bus.emit("reseau"); synchroniser(); });
addEventListener("offline", () => { S.online = false; bus.emit("reseau"); });
