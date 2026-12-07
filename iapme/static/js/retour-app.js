// Page affichée dans le navigateur du téléphone après un paiement : rouvre l'application IAPME par son lien profond (iapme://paiement?etat=…&ref=…).
// L'état vient du serveur (jamais d'une valeur forgée dans l'URL côté prestataire) ; l'application relit de toute façon l'état du paiement auprès du serveur.
const TEXTES = {
  fr: { ok: ["Paiement reçu", "Votre abonnement est en cours d'activation."], attente: ["Paiement en cours de confirmation", "Dès que votre opérateur confirme, votre plan s'active."], echec: ["Le paiement n'a pas abouti", "Vous n'avez pas été débité. Vous pouvez réessayer."], annule: ["Paiement annulé", "Aucun montant n'a été débité."], bouton: "Retourner dans IAPME", aide: "Si l'application ne s'ouvre pas, ouvrez-la manuellement : votre paiement y est suivi." },
  en: { ok: ["Payment received", "Your subscription is being activated."], attente: ["Payment awaiting confirmation", "Your plan activates as soon as your operator confirms."], echec: ["Payment did not go through", "You were not charged. You can try again."], annule: ["Payment cancelled", "Nothing was charged."], bouton: "Back to IAPME", aide: "If the app does not open, open it yourself: your payment is tracked there." },
  es: { ok: ["Pago recibido", "Tu suscripción se está activando."], attente: ["Pago pendiente de confirmación", "Tu plan se activa en cuanto tu operador lo confirme."], echec: ["El pago no se completó", "No se te cobró. Puedes intentarlo de nuevo."], annule: ["Pago cancelado", "No se cobró nada."], bouton: "Volver a IAPME", aide: "Si la app no se abre, ábrela tú: allí se sigue tu pago." },
  pt: { ok: ["Pagamento recebido", "A sua subscrição está a ser ativada."], attente: ["Pagamento a aguardar confirmação", "O seu plano ativa-se assim que o operador confirmar."], echec: ["O pagamento não foi concluído", "Não foi debitado. Pode tentar novamente."], annule: ["Pagamento cancelado", "Nada foi debitado."], bouton: "Voltar ao IAPME", aide: "Se a app não abrir, abra-a você mesmo: o seu pagamento é acompanhado lá." },
};
const p = new URLSearchParams(location.search);
const etat = ["ok", "attente", "echec", "annule"].includes(p.get("etat")) ? p.get("etat") : "attente";
const ref = /^[A-Za-z0-9]{6,40}$/.test(p.get("ref") || "") ? p.get("ref") : "";
const L = TEXTES[(navigator.language || "fr").slice(0, 2)] || TEXTES.en;
const lien = `iapme://paiement?etat=${etat}${ref ? `&ref=${ref}` : ""}`;
document.documentElement.lang = TEXTES[(navigator.language || "fr").slice(0, 2)] ? (navigator.language || "fr").slice(0, 2) : "en";
document.getElementById("titre").textContent = L[etat][0];
document.getElementById("texte").textContent = L[etat][1];
document.getElementById("aide").textContent = L.aide;
const bouton = document.getElementById("retour");
bouton.textContent = L.bouton; bouton.href = lien;
const pastille = document.getElementById("pastille");
pastille.textContent = etat === "ok" ? "✓" : etat === "echec" || etat === "annule" ? "×" : "…";
pastille.className = `pastille ${etat === "ok" ? "ok" : etat === "echec" || etat === "annule" ? "ko" : ""}`;
setTimeout(() => { location.href = lien; }, 400);        // tentative automatique ; le bouton reste disponible (certains navigateurs exigent un geste de l'utilisateur)
