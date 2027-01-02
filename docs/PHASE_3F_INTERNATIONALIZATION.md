# Phase 3F — Français et anglais

## Ce que voit l'utilisateur

**Paramètres → Apparence → Langue** : Français (par défaut), English, ou « Comme le système ». Le choix est gardé
par le serveur, donc après un redémarrage et dans toutes les fenêtres. « Comme le système » prend la première langue
du système que Musicotekor connaît, et l'anglais s'il n'en connaît aucune.

Changer de langue recharge la page. La musique continue : c'est le serveur qui la joue. (Seule exception : si le son sort
dans cette page, voir la phase 3G, il se met en pause et reprend d'un clic.)

| Traduit | Laissé tel quel |
| --- | --- |
| Navigation, lecteur, bibliothèque, playlists, réglages, Culture, Discovery, dialogues, notifications, états vides, infobulles, textes lus par les lecteurs d'écran | Titres, artistes, albums, genres, chemins, tags et notes personnels, noms des playlists créées |
| Messages du serveur : erreurs, raisons des recommandations, noms des playlists automatiques et des radios, descriptions des moteurs | Contenu éditorial de Chansonor : biographies, analyses, articles, glossaire, ambiances et styles du catalogue |
| Dates, nombres, pourcentages, unités | Journaux techniques, messages du terminal |
| En-têtes des exports CSV, menus et dialogues de la fenêtre de bureau | Clés des exports JSON (elles ne changent jamais) |

## Organisation

- `frontend/src/i18n/index.ts` : `tr(texte, valeurs)`, `trn(nombre, singulier, pluriel, valeurs)`, `trServer(texte)`,
  `locale()`. **Le texte français est la clé** : le code reste lisible et un oubli affiche du français, pas un code.
- `frontend/src/i18n/en/*.json` : l'anglais, un fichier par partie. Il n'est chargé que si l'anglais est choisi.
- `frontend/src/i18n/en/server.json` : les textes du serveur, avec leurs valeurs (`Playlist introuvable : {path}`).
  Le serveur continue d'écrire en français ; l'interface traduit à l'affichage. Les noms cités dans un message ne
  sont jamais traduits, seule une erreur placée dans une autre (`{exc}`) l'est.
- `desktop/texts.py` : les textes de la fenêtre Qt, réécrits quand la langue change.
- Réglage `general.language` (`fr`, `en`, `system`) ; toute autre valeur revient à `fr`. Aucune migration.

Aucune bibliothèque ajoutée : le besoin (deux langues, valeurs, un pluriel) tient dans un fichier.

## Ajouter un texte

Écrire `tr('Mon texte')` dans le composant et l'anglais dans le fichier JSON de la partie. Un texte oublié, une entrée
inutilisée, une valeur `{x}` manquante ou un texte français hors de `tr` font échouer `src/i18n/__tests__/catalogue.test.ts`.
Un message ajouté au serveur sans anglais fait échouer `tests/test_phase3f_languages.py`.

## Défaut trouvé pendant les tests

Le parcours « volume » échouait 7 fois sur 12. À l'ouverture, une réponse lente sur l'état du lecteur pouvait arriver
après un changement de volume et rétablir l'ancienne valeur à l'écran. Le défaut existait déjà ; le nouveau démarrage
l'a rendu fréquent. Chaque état porte maintenant un numéro croissant (`revision`) et l'interface ignore un état plus
ancien que celui affiché. Ensuite : 15 réussites sur 15.

## Vérifications

- Vitest : catalogue complet, pluriels (zéro est singulier en français, pluriel en anglais), langue du système,
  noms jamais traduits, ordre des états.
- pytest : réglage gardé et valeurs fausses, messages du serveur, exports, textes du bureau.
- Playwright : passage en anglais, seconde fenêtre sans stockage, 17 écrans sans mot français de l'interface et sans
  débordement à 1360 et 1000 px, retour au français.
- Fenêtre Qt réelle, sans écran (`offscreen`) : menus français → anglais → français, export CSV et JSON enregistrés.

## Limites

- Les tags personnels proposés sont traduits, mais un tag déjà posé garde sa langue. Les radios d'ambiance
  reconnaissent les deux (`calm` et `calme`).
- Les messages affichés avant l'ouverture de la fenêtre (serveur impossible à démarrer) et la raison du refus d'un
  dossier ajouté depuis le menu de la fenêtre restent en français.
- La traduction anglaise n'a pas été relue par une personne de langue maternelle anglaise.
