# IAPME mobile — Android et iOS

Coque native [Capacitor](https://capacitorjs.com) autour de la même interface que le site (`../static`), **avec les fichiers embarqués dans l'application** : elle s'ouvre instantanément, et seules les données passent par votre serveur IAPME (HTTPS obligatoire en production).

Ce qui est propre à l'application (le reste est le code web, sans doublon) :

| Besoin | Réalisation |
|---|---|
| Jeton de session | Trousseau iOS / Keystore Android (`@aparajita/capacitor-secure-storage`), jamais `localStorage` |
| Verrouillage | Empreinte / visage à la réouverture (Réglages → Sécurité), code de l'appareil en secours |
| Paiement | Page du prestataire dans le navigateur du système → retour par `iapme://paiement?etat=…&ref=…` ; **l'état réel est toujours relu auprès du serveur** (le lien ne valide rien) |
| PDF (factures, devis) | Fichier dans le cache de l'application + feuille de partage du système |
| Bouton retour Android | Ferme la fenêtre ouverte, remonte d'un écran, puis quitte |
| Encoche / barres système | `viewport-fit=cover` + zones sûres (`html[data-app]`) |
| Suppression du compte | Dans l'application (Réglages → Sécurité) : exigée par Apple et Google. Pour le propriétaire, elle supprime aussi l'entreprise et toutes ses données |

## Prérequis

- Node ≥ 22 ; pour Android : JDK 21 + Android Studio ; pour iOS : un Mac avec Xcode (les dépendances passent par Swift Package Manager, pas de CocoaPods).
- Un serveur IAPME **en HTTPS** avec `MOBILE_APP_ENABLED=true` (autorise les origines `https://localhost`, `capacitor://localhost`, `http://localhost` dans CORS).
- `PUBLIC_URL` du serveur = l'adresse publique (la page `/billing/retour-app/…` et les liens de paiement en dépendent).

## Construire

```bash
cd mobile
npm ci                                              # une fois
IAPME_API_BASE=https://app.votre-domaine.com npm run sync   # copie l'interface dans www/ puis dans les projets natifs
npm run android      # ouvre Android Studio  → Run ▶ (émulateur ou téléphone)
npm run ios          # ouvre Xcode           → Run ▶
```

`IAPME_API_BASE` : origine seule (`https://…`, sans chemin). Le build refuse `http://` hors `--dev` et la CSP de l'application n'autorise que cette adresse pour les appels d'API.

### Essai local (émulateur Android → serveur sur votre machine)

```bash
uvicorn main:app --host 0.0.0.0 --port 8000          # à la racine du projet, avec MOBILE_APP_ENABLED=true
cd mobile && node build_web.mjs --dev && npx cap sync android
```

`--dev` vise `http://10.0.2.2:8000` (l'hôte vu depuis l'émulateur ; `--api http://192.168.x.x:8000` pour un vrai téléphone sur le même Wi-Fi). Le HTTP clair n'est autorisé **que** par `android/app/src/debug/…` (variante *debug* uniquement) ; une compilation *release* le refuse. Repassez à la configuration de production avec `IAPME_API_BASE=… npm run sync` (cela retire aussi `server.androidScheme` de `capacitor.config.json`).

### Icônes et écran de démarrage

`npm run assets` régénère toutes les tailles depuis `assets/icon.png` et `assets/splash.png` (générés par `make_icons.mjs` ; remplacez-les par votre logo carré 1024 px).

## Signer et publier

### Android (Google Play)

```bash
export IAPME_KEYSTORE=/chemin/vers/iapme-release.jks
export IAPME_KEYSTORE_PASSWORD=…  IAPME_KEY_ALIAS=…  IAPME_KEY_PASSWORD=…
export IAPME_VERSION_CODE=2  IAPME_VERSION_NAME=4.0.1          # versionCode DOIT augmenter à chaque envoi
cd android && ./gradlew bundleRelease                           # app/build/outputs/bundle/release/app-release.aab
```

Créez la clé une seule fois (`keytool -genkeypair -v -keystore iapme-release.jks -alias iapme -keyalg RSA -keysize 4096 -validity 10000`) et **sauvegardez-la** (Play App Signing la protège, mais la clé d'envoi reste à vous). Elle n'est jamais dans le dépôt (`.gitignore`).

### iOS (App Store)

Xcode → cible *App* → *Signing & Capabilities* : votre équipe Apple Developer ; le *Bundle Identifier* est `com.iapme.app` (changez-le ici **et** dans `capacitor.config.json` / `build.gradle` si vous prenez un autre). *Product → Archive → Distribute App*.

## Check-list avant soumission aux boutiques

- [ ] **Politique de confidentialité** publiée (URL demandée par les deux boutiques) : données traitées = compte, entreprise, pièces comptables, téléphone des clients saisi par l'utilisateur ; hébergement ; suppression sur demande (déjà possible dans l'application).
- [ ] **Google Play — Sécurité des données** : e-mail, nom, téléphone, données financières saisies par l'utilisateur ; chiffrées en transit (HTTPS) ; suppression possible dans l'application *et* à indiquer sur une page web (Play l'exige aussi).
- [ ] **Apple — Étiquettes de confidentialité** : mêmes catégories ; pas de pistage (aucune publicité, aucun SDK d'analyse). `ITSAppUsesNonExemptEncryption=false` est déjà posé (HTTPS standard uniquement).
- [ ] Textes d'autorisation (`NSCameraUsageDescription`, `NSFaceIDUsageDescription`) : en français dans `Info.plist` — traduisez-les (`InfoPlist.strings`) si vous publiez hors zone francophone.
- [ ] Compte de démonstration pour les relecteurs (identifiant + mot de passe dans les notes de soumission ; l'essai Premium de 30 jours suffit).
- [ ] Captures d'écran : générez-les depuis l'émulateur en téléphone et tablette.
- [ ] Paiement d'abonnement : il s'agit d'un **abonnement à un service B2B** réglé sur la page du prestataire (Mobile Money / carte). Les règles Apple 3.1.1 sur l'achat intégré s'appliquent aux contenus numériques consommés dans l'application ; si le relecteur Apple l'exige, désactivez l'abonnement dans la variante iOS (`estApp()` → masquer « Changer d'offre ») et gérez-le depuis le site.

## Limites connues (à lire avant de promettre quoi que ce soit)

- **Non compilé ici** : l'environnement de développement n'avait ni Android SDK (dl.google.com refusé) ni Xcode. Le code natif est le gabarit officiel Capacitor + des correctifs de manifeste ; la couche JavaScript est testée avec des greffons simulés (E2E Playwright), mais **la première compilation sur votre poste est à vérifier** (ouverture, empreinte, partage PDF, retour de paiement).
- Pas de notifications push (relances en WhatsApp/e-mail depuis le serveur uniquement), pas de « certificate pinning », pas de liens HTTPS universels (`https://…` ouvrant l'application) : seul le schéma `iapme://` est utilisé pour le retour de paiement.
- Mode hors ligne : l'interface est locale, mais les données demandent le réseau (pas de file d'attente d'écritures hors ligne).
- Appareil rooté / jailbreaké : non détecté (le jeton reste protégé par le Keystore/Trousseau, pas par une attestation d'intégrité).

## Contrôles automatiques

```bash
node build_web.mjs --check     # www cohérent : fichiers référencés, imports, CSP = adresse du serveur
```

Les tests fonctionnels (`tests/`, `scripts/verifier_*.mjs`) sont à la racine du projet ; le workflow `.github/workflows/mobile.yml` compile l'APK *debug* et l'archive iOS non signée à chaque modification de `mobile/` ou `static/`.
