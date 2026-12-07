# IAPME — gestion commerciale pour PME, partout dans le monde

Noyau commun (stock multi-entrepôts, ventes, commandes, caisse, créances, dépenses, OCR local, assistant) + **modules sectoriels activables** par entreprise (Commerce et Agriculture disponibles ; Transport, BTP, Services, Industrie prévus). Une seule base de code : API FastAPI + interface web installable (PWA, sans étape de build) + **application Android et iOS** (coque Capacitor, dossier `mobile/`).

- **Devise de référence : l'euro.** Chaque entreprise travaille dans sa propre devise (ISO 4217, décimales correctes : XAF/XOF/JPY sans centimes, KWD à 3 décimales) ; chaque pièce peut être émise dans une autre devise avec son taux de change (BCE, mis à jour chaque jour, repli hors ligne).
- **Accessible à tous :** interface **et messages d'erreur du serveur** en français, anglais, espagnol et portugais (le serveur répond dans la langue de l'interface, en-tête `Accept-Language`) ; tarifs ajustés au niveau de vie du pays ; fonctionne sur téléphone d'entrée de gamme, et la caisse continue **sans connexion**.
- **Paiements locaux :** Payunit, MTN Mobile Money, Orange Money, PayPal, Flutterwave ; les autres moyens sont affichés « Pas encore disponible ».
- **Sécurité :** mot de passe fort (8 à 16 caractères, indicateur de force), verrouillage anti-force brute, double authentification, sessions révocables, journal d'audit (voir *Sécurité*).
- **OCR intégré, zéro token par défaut :** PDF texte → Tesseract → RapidOCR → analyseur à règles. Le modèle d'IA n'est appelé que pour les champs que l'OCR n'a pas pu lire, avec cache (SHA-256) et quota par plan. L'assistant répond d'abord par des requêtes SQL locales.

## Démarrage en 1 minute

```bash
./run.sh                 # crée .venv, installe les dépendances, copie .env.example en .env, sert sur http://localhost:8000
```

Ou à la main : `python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt && uvicorn main:app --reload`.

Ouvrez http://localhost:8000, créez un compte (pays et devise se règlent à l'inscription), puis **Accueil → Voir avec des exemples** (ou Réglages → Charger des données d'exemple) pour explorer avec des produits, clients, ventes et dépenses d'exemple.

Documentation interactive de l'API : http://localhost:8000/docs (fermée en production) · Santé : `/health`.

## Ce que fait l'application

| Zone | Contenu |
|---|---|
| **Accueil** | CA, encaissements, dépenses, résultat du mois avec évolution ; courbe 30 jours ; à encaisser par ancienneté ; à faire (factures en retard, devis sans réponse, stock bas) ; top produits et clients |
| **Ventes** | Devis → facture → avoir, numérotation sans trou, remises, taxes, multi-devises, paiements partiels, PDF, lien public `/p/{jeton}`, relances (manuelles ou automatiques), **envoi par WhatsApp** (voir plus bas) |
| **Caisse** | Écran tactile, ticket thermique, espèces/carte/mobile money, vente à crédit, **file hors ligne** synchronisée à la reconnexion (idempotente : aucun doublon) |
| **Stock** | Trois onglets. *Produits* : journal de mouvements, seuils d'alerte, import Excel/CSV, stock par entrepôt. *Entrepôts* : entrepôts et établissements (agences, points de vente, dépôts), valeur du stock par site. *Approvisionnement* : commandes fournisseurs (brouillon → confirmée → réception totale ou partielle qui alimente le stock) |
| **Commandes** (Ventes → Commandes) | Commande client confirmée puis transformée en facture en un clic (stock débité à la facturation) ; numérotation sans trou CMD-/ACH- |
| **Clients** | Fiches, soldes, historique, import Excel/CSV |
| **Dépenses** | Par catégorie ; **scan d'un justificatif** (photo ou PDF) : l'OCR local pré-remplit fournisseur, date et montants, vous vérifiez avant d'enregistrer ; l'IA n'intervient que sur les champs manquants |
| **Assistant** | Questions en langage naturel sur vos données (« qui me doit de l'argent ? », « marge du mois ? ») ; palette `Ctrl K` |
| **Réglages** | Entreprise, **modules**, abonnement et paiements, équipe et rôles, **sécurité** (mot de passe, double authentification, sessions, verrouillage de l'application, suppression du compte), usage (quotas OCR/IA), **activité** (journal d'audit) |

## Modules sectoriels

Le noyau est toujours actif. Chaque module s'active par entreprise (Réglages → Modules, ou secteur choisi à l'inscription) et se désactive sans perte de données ; un module inactif répond `403 module_inactif` côté API et disparaît du menu. Le nombre de modules actifs dépend du plan (Gratuit 1 · Standard 2 · Premium illimité).

| Module | Ce qu'il apporte |
|---|---|
| **Commerce et distribution** | Ventes par site (entrepôt / point de vente), transferts de stock entre entrepôts, **prévision de rupture** (vitesse de vente → jours restants → quantité à commander, avec création de la commande fournisseur en un clic), point de vente choisi à la caisse |
| **Agriculture** | Exploitation → parcelle → culture par saison ; opérations (semis, fertilisation, traitement…) dont les **intrants sont prélevés du stock** et comptés dans le coût ; récoltes avec **numéro de lot**, pertes, entrée au stock ; bilan (coût, rendement/ha, coût unitaire, % de pertes), estimation de production, classement des parcelles, **traçabilité d'un lot** (parcelle, intrants, opérations) |

**Permissions** (matrice dans `core/permissions.py`, reprise par l'interface via `/auth/me`) : *owner* tout ; *admin* tout sauf l'abonnement ; *manager* commandes, transferts, Commerce, Agriculture (lecture/écriture) ; *employee* lecture seule. Chaque création, modification, suppression ou changement de module est inscrit au journal (`GET /api/v1/entreprise/journal`).

## Sécurité

| Protection | Détail |
|---|---|
| **Mot de passe fort** | 8 à 16 caractères avec minuscule, majuscule, chiffre et symbole ; sans espace, sans mot de passe courant, sans votre nom/e-mail, sans suite évidente (`1234`, `aaa`, `azer`). Indicateur de force en direct (4 niveaux) avec la liste des règles, et **générateur** de mot de passe. Mêmes règles dans le navigateur (`static/js/mdp.js`) et sur le serveur (`core/mot_de_passe.py`, autorité) : 36 vecteurs communs + 500 mots de passe générés vérifiés des deux côtés. Les anciens comptes se connectent encore ; la règle s'applique au prochain changement. |
| **Anti-force brute** | Verrouillage temporaire après `LOGIN_MAX_ECHECS` échecs (durée doublée à chaque série, plafond 24 h), identique pour un e-mail inconnu (pas d'énumération de comptes) ; limitation de débit par IP ; bcrypt. |
| **Double authentification** | TOTP (Google Authenticator, Authy…), 8 codes de secours à usage unique, secret chiffré au repos. |
| **Sessions** | Jeton JWT de 12 h ; « Déconnecter partout » et tout changement de mot de passe révoquent les sessions existantes. |
| **Comptes** | Le propriétaire ne peut être ni rétrogradé ni désactivé ; seul le propriétaire modifie son compte ; suppression du compte par l'utilisateur lui-même (mot de passe + code de double authentification si actif ; **le propriétaire qui supprime son compte supprime aussi l'entreprise et toutes ses données**, un membre ne supprime que son accès). |
| **Web** | CSP stricte sans `unsafe-eval`, `X-Frame-Options: DENY`, HSTS en production, CORS fermé par défaut, `X-Forwarded-For` ignoré hors `TRUSTED_PROXIES`. |
| **Paiements et webhooks** | Signatures vérifiées (Stripe, PayPal, Flutterwave, WhatsApp) ; Payunit et Orange : URL de notification signée par référence ; **l'état d'un paiement est toujours relu auprès du prestataire**, jamais pris de l'URL de retour ni du corps de la notification ; idempotence. |
| **Application mobile** | Jeton dans le Trousseau iOS / Keystore Android, verrouillage par empreinte ou visage, HTTPS obligatoire vers le serveur, aucun HTTP clair en version de production. |

## Abonnements et paiements

Plans (prix de référence en EUR/mois) : **Gratuit** 0 · **Standard** 9 · **Premium** 24 ; annuel = 10 mois payés. Essai Premium à l'inscription (`TRIAL_DAYS`).

**Tarification par pays (PPP)** : le prix est multiplié par un coefficient selon le palier du pays (1 / 0,75 / 0,5 / 0,35, jamais moins), puis converti en devise locale pour l'affichage. Les paliers sont **indicatifs** (`services/billing/plans.py`) : ajustez-les selon vos tests de conversion.

Le client choisit son moyen de paiement dans une fenêtre qui liste **ce qui est disponible pour son pays**, puis, **en gris avec la mention « Pas encore disponible »**, ce qui ne l'est pas encore. Un moyen implémenté mais sans identifiants sur votre serveur est traité comme « pas encore disponible » (il n'apparaît jamais comme cliquable).

| Moyen | Fonctionnement | Variables (`.env.example`) | Notification |
|---|---|---|---|
| **Payunit** (MTN, Orange, cartes — Cameroun) | page de paiement hébergée | `PAYUNIT_API_USER/PASSWORD/KEY`, `PAYUNIT_MODE` | URL signée générée par transaction (rien à déclarer) |
| **MTN Mobile Money** | demande poussée sur le téléphone du client (Collection API) ; l'interface attend la saisie du PIN | `MTN_MOMO_SUBSCRIPTION_KEY/API_USER/API_KEY`, `MTN_MOMO_ENV` | interrogation du statut (pas de webhook) |
| **Orange Money** | Web Payment : redirection vers la page Orange | `OM_CLIENT_ID/SECRET` (ou `OM_AUTH_HEADER`), `OM_MERCHANT_KEY`, `OM_COUNTRY` | URL signée générée par transaction |
| **PayPal** | comptes PayPal et cartes, 20+ devises | `PAYPAL_CLIENT_ID/SECRET/WEBHOOK_ID`, `PAYPAL_ENV` | `{PUBLIC_URL}/api/v1/billing/webhooks/paypal` — `PAYMENT.CAPTURE.COMPLETED/DENIED/DECLINED` |
| **Flutterwave** | mobile money et cartes en Afrique | `FLW_SECRET_KEY`, `FLW_SECRET_HASH` | `{PUBLIC_URL}/api/v1/billing/webhooks/flutterwave` — `charge.completed`, « Secret hash » identique à `FLW_SECRET_HASH` |
| **Sandbox** | tests, démonstrations | `SANDBOX_PAYMENTS_ENABLED=true` | coupée automatiquement si `ENV=production` |
| *Stripe* | codé et testé mais **masqué** | `STRIPE_ENABLED=true` + clés pour l'activer | `{PUBLIC_URL}/api/v1/billing/webhooks/stripe` |
| Wave, Airtel Money, M-Pesa, Moov Money, CinetPay, Paystack, virement | **affichés « Pas encore disponible »** | — | — |

Après le paiement, le serveur relit le statut chez le prestataire (page de retour, notification, interrogation toutes les 3 s dans l'interface, et rapprochement horaire des paiements restés en attente) : un paiement validé n'est jamais perdu si le client ferme son navigateur.

## WhatsApp

WhatsApp sert à **envoyer** factures, devis et relances (ce n'est pas un moyen de paiement) :

- **Sans configuration :** bouton « Envoyer par WhatsApp » → ouvre `wa.me` avec le message prêt, le client l'envoie depuis son propre WhatsApp. Numéros normalisés au format international (E.164, indicatif du pays de l'entreprise si absent).
- **Avec l'API Cloud de Meta** (`WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`…) : envoi direct depuis le serveur, suivi des statuts (envoyé → remis → lu) par webhook `{PUBLIC_URL}/api/v1/whatsapp/webhook` (signature `X-Hub-Signature-256`), plafond quotidien par entreprise (`WHATSAPP_MAX_PAR_JOUR`). Hors de la fenêtre de 24 h après un message du client, Meta exige un **modèle approuvé** (`WHATSAPP_TEMPLATE_FACTURE` / `_RELANCE`) ; sans modèle, l'application bascule sur le lien `wa.me`.
- Le numéro d'envoi est **celui de la plateforme** (partagé entre les entreprises) : à vous de voir si ce modèle convient à votre activité.

## Application mobile (Android et iOS)

Dossier `mobile/` : coque Capacitor qui embarque l'interface web et parle à votre serveur en HTTPS. Elle ajoute : stockage sécurisé du jeton, verrouillage biométrique, retour de paiement par lien profond (`iapme://paiement`), partage des PDF par la feuille de partage du système, bouton retour Android, zones sûres (encoche), suppression de compte dans l'application. **Construction, signature et publication : voir `mobile/README.md`** (check-list Google Play / App Store incluse). Un workflow GitHub Actions (`.github/workflows/mobile.yml`) compile l'APK de débogage et le projet iOS.

## Mise en production

1. `ENV=production`, `SECRET_KEY` aléatoire de 32+ caractères (l'application refuse de démarrer sinon), `PUBLIC_URL` = l'URL HTTPS réelle (retours de paiement, webhooks, application mobile). Derrière un proxy, `TRUSTED_PROXIES=1`.
2. PostgreSQL recommandé : `DATABASE_URL=postgresql+psycopg://…` et `pip install "psycopg[binary]"` (inclus dans l'image Docker).
3. **Migrations de schéma : Alembic** (`alembic.ini`, `migrations/`). `alembic upgrade head` avant chaque démarrage (déjà dans le `CMD` du Dockerfile) ; après un changement des modèles : `alembic revision --autogenerate -m "…"`, relire le fichier, committer. Une base créée avant Alembic est reconnue sans rien recréer. Un test (`tests/test_migrations.py`) échoue si les modèles et les migrations divergent. Le démarrage ajoute encore les colonnes nullables manquantes (`core/migrations.py`) pour les bases SQLite de développement. **Faites une sauvegarde avant chaque mise à jour.**
4. `docker compose up -d --build` (Tesseract + PostgreSQL inclus), ou `uvicorn main:app --host 0.0.0.0 --port 8000 --workers 1` derrière un proxy HTTPS (Caddy, Nginx…).
5. Déclarez les webhooks du tableau *Abonnements et paiements* (PayPal, Flutterwave, WhatsApp) chez chaque prestataire, puis testez avec leurs outils de simulation.
6. Sauvegardez la base et le dossier `data/` (justificatifs importés).

## Points d'attention (à lire)

- **Non éprouvé avec de vraies clés.** Les passerelles (Payunit, MTN, Orange, PayPal, Flutterwave) et l'API WhatsApp sont testées contre des réponses simulées conformes à leurs documentations, **pas contre leurs serveurs** : faites un paiement et un envoi de test en bac à sable avant d'ouvrir au public. Orange Money : la documentation officielle n'était pas consultable, les points d'accès viennent des SDK publics (`OM_TOKEN_URL` permet de les corriger). Payunit : le contenu de ses notifications n'est pas documenté ; l'application ne s'y fie pas et relit le statut.
- **Application mobile non compilée ici** : voir `mobile/README.md` § *Limites connues*. La couche JavaScript est testée avec des greffons simulés ; la première compilation sur Android Studio / Xcode reste à faire de votre côté. Pas de notifications push, pas de *certificate pinning*.
- **Un seul worker** : la limitation de débit et la tâche de maintenance (taux de change, relances automatiques, rapprochement des paiements) vivent en mémoire dans le processus. Pour plusieurs instances, la limitation devra passer par Redis (`REDIS_URL` est prévu dans la configuration mais **non branché**).
- **Messages d'erreur traduits** : catalogue `core/messages_i18n.py` (fr/en/es/pt) ; un test lit le code source et échoue si un message levé n'y figure pas. Les messages bruts de bibliothèques tierces (ex. validation Pydantic) restent en anglais.
- **Proxy** : l'adresse IP du client n'est lue dans `X-Forwarded-For` que si `TRUSTED_PROXIES` ≥ 1 ; placez l'application derrière un proxy qui **écrase** cet en-tête.
- **Tickets de caisse** : les ventes en caisse (canal `caisse` / `hors_ligne`) ne comptent pas dans le quota mensuel de documents du plan Gratuit ; seuls les devis et factures y entrent.
- **Hors ligne** : le catalogue est mis en cache et les ventes encaissées sans réseau sont envoyées à la reconnexion ; l'ouverture à froid hors ligne nécessite une première session déjà ouverte sur l'appareil.
- **Entrepôts** : le stock total d'un produit reste porté par le produit ; seuls les entrepôts secondaires ont leurs lignes, le principal est déduit. Les ajustements manuels (entrée, inventaire, perte) s'appliquent à l'entrepôt principal ; ailleurs, passez par un transfert, une réception de commande ou une vente depuis ce site.
- **Pas encore là (cahier des charges, phases suivantes) :** moteur d'automatisation, clés d'API publiques, modules Transport / BTP / Services / Industrie, RH et projets, permissions par établissement, transformations agro-industrielles, Wave / Airtel Money / M-Pesa / Moov / CinetPay / Paystack. Le client n'est pas en Flutter : l'application mobile réutilise l'interface web (Capacitor).
- **OCR** : la qualité dépend des photos (cadrage, lumière). Le formulaire de dépense montre toujours les champs extraits pour correction avant enregistrement.
- **Tarifs PPP et taxes** : paliers indicatifs ; la TVA/les taxes sont celles que l'entreprise configure, l'application ne remplace pas un conseil comptable local.

## Tests

```bash
pip install pytest && python -m pytest -q          # 207 tests : pièces, stock, billing, passerelles, WhatsApp, OCR, import, sécurité, modules, migrations, erreurs traduites…
node scripts/verifier_i18n.mjs                     # 986 clés identiques dans les 4 langues
node scripts/verifier_imports.mjs                  # imports/exports JS cohérents
node scripts/verifier_mdp.mjs                      # politique de mot de passe : navigateur = serveur
node scripts/verifier_tel.mjs                      # normalisation des numéros : navigateur = serveur
cd mobile && node build_web.mjs --check            # contenu embarqué de l'application cohérent
```

## Structure

```
main.py            application FastAPI (API /api/v1, interface statique, /health, /p/{jeton}) ; traduit les erreurs selon Accept-Language
api/               routes : auth, entreprise, produits, pièces, dépenses, documents (OCR), billing, whatsapp, assistant, modules, sites, commandes, commerce, agriculture…
services/          métier : pièces, stock, FX, OCR (services/ocr), IA économe (services/ia), facturation et passerelles (services/billing), WhatsApp
core/              configuration, base, sécurité (mot de passe, 2FA, verrouillage), limitation de débit, monnaie (Decimal), téléphone, permissions, modules, messages_i18n
migrations/        Alembic (socle v4) ; alembic.ini à la racine
static/            interface : index.html, js/ (modules ES, vues, i18n, native.js), css/app.css, sw.js, manifest, retour-app.html
mobile/            application Android et iOS (Capacitor) + README de construction et de publication
tests/             suite pytest
scripts/           vérifications JavaScript (i18n, imports, mot de passe, téléphone)
```

## Licences des polices

Bricolage Grotesque et IBM Plex Mono (SIL OFL) : voir `static/fonts/`.
