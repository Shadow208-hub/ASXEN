// Point d'entrée du pont natif : réunit les plugins Capacitor utilisés par l'interface (static/js/native.js) et les expose dans `window.IAPME_NATIVE`.
// Compilé en un seul fichier (www/static/js/pont-natif.js) par build_web.mjs : l'interface web elle-même reste sans outil de compilation.
import { SystemBars } from "@capacitor/core";
import { App } from "@capacitor/app";
import { Browser } from "@capacitor/browser";
import { Filesystem } from "@capacitor/filesystem";
import { Share } from "@capacitor/share";
import { SplashScreen } from "@capacitor/splash-screen";
import { SecureStorage } from "@aparajita/capacitor-secure-storage";
import { BiometricAuth } from "@aparajita/capacitor-biometric-auth";

window.IAPME_NATIVE = { App, Browser, Filesystem, Share, SplashScreen, SystemBars, SecureStorage, BiometricAuth };
