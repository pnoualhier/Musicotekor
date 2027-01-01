# 🔎 Phase 2 — Audit initial

Date : 01/01/2027 — version auditée : **1.0.2** (commit `6f73ea5`, arbre propre).

Cet audit distingue ce qui a été **exécuté** pendant l'audit de ce qui a seulement été **lu dans le code**.

---

## 1. Base de référence (exécutée)

| Contrôle | Résultat |
|---|---|
| `scripts/run_tests.sh` (pytest, Python 3.13.5) | **71 passed**, 1 avertissement (dépréciation Starlette/httpx), 21,4 s |
| `npm run lint` (`tsc --noEmit`) | OK |
| `npm test` (Vitest 3.2.7, environnement node) | **8 passed** (2 fichiers) |
| SQLite | 3.46.1, `ENABLE_FTS5` présent ; tokenizers `unicode61 remove_diacritics 2` et `trigram` utilisables |
| Moteurs présents sur la machine | libVLC 3.0.24, ffplay, PySide6 6.12.1 ; **mpv absent** |
| Outils présents | Chromium (Playwright en cache), `dbus-daemon`, Docker ; absents : Xvfb, lintian, playerctl |

## 2. Fonctionnalités opérationnelles (à conserver)

- **Core** : emplacements, scan incrémental annulable, watcher, disques déconnectés, relocalisation, doublons, pochettes en cache, éditeur de tags avec confirmation, sauvegardes SQLite, migrations atomiques précédées d'une sauvegarde obligatoire (001 → 005).
- **Lecteur** : un seul `AudioPlayer` côté serveur, file, aléatoire, répétition, muet, restauration de file, sessions d'écoute, moteurs interchangeables.
- **Playlists** : création, renommage, ajout, retrait, réordonnancement, suppression.
- **Culture / Discovery** : catalogue éditorial, liens, historique, playlists intelligentes, radios, jeux.
- **Bureau** : fenêtre Qt, instance unique, zone de notification, MPRIS, notifications, paquet Debian testé en CI.

## 3. Fonctionnalités partiellement opérationnelles

| Domaine | Existant | Manque |
|---|---|---|
| Pistes manquantes | `availability` (`present`, `missing`, `inaccessible`, `disconnected`), `missing_since`, retour automatique à `present` | Vue dédiée, sélection, purge manuelle |
| MPRIS | Play, Pause, PlayPause, Stop, Next, Previous, Seek, SetPosition, Volume, PlaybackStatus, Position, Metadata, `artUrl` | `LoopStatus` et `Shuffle` en lecture seule ; `xesam:url` absent |
| Recherche | `ILIKE '%…%'` sur titre, fichier, artiste, album, genre | Plusieurs mots répartis sur plusieurs champs, accents, pertinence, recherche par champ |
| Raccourcis | `Ctrl+K`, `Échap`, raccourcis de fenêtre Qt | Aucun raccourci de lecture |
| `TrackTable` | Tri, menu contextuel, favoris | Toutes les lignes reçues sont rendues ; pas de sélection multiple |
| Tests frontend | 8 tests de fonctions pures | Composants, E2E |

## 4. Fonctionnalités absentes

Import/export M3U/M3U8 · purge des pistes manquantes · raccourcis du lecteur · images d'artistes · paroles · ReplayGain et normalisation · gapless · crossfade · index FTS5 · virtualisation · tests de composants et Playwright.

## 5. Problèmes techniques relevés

Lus dans le code ; chacun est confirmé par un test avant d'être corrigé dans la sous-phase indiquée.

| # | Problème | Fichier | Traité en |
|---|---|---|---|
| 1 | Retirer une piste d'une playlist retire **toutes** ses occurrences (gênant dès qu'un M3U contient des doublons voulus) | `api/routes/playlists.py` | 2A |
| 2 | `mpv` est lancé sans `--keep-open` : il passe en veille en fin de fichier, et `eof-reached` n'est plus lisible ; l'enchaînement automatique peut ne jamais se déclencher | `player/engine_factory.py` | 2C |
| 3 | `next()` / `previous()` relancent la lecture avec la source `library` : la source d'écoute (radio, playlist…) est perdue dès la 2ᵉ piste | `player/audio_player.py` | 2C |
| 4 | En fin de file, l'état diffusé est émis sous verrou et la session n'est pas close par `next()` manuel | `player/audio_player.py` | 2C |
| 5 | Le moteur `qt` utilise `QMediaPlayer` dans un processus sans boucle d'événements Qt | `player/engine_factory.py` | 2C (à vérifier) |
| 6 | La barre de progression ignore les déplacements au clavier (validation uniquement sur `mouseup`/`touchend`) | `components/PlayerBar.tsx` | 2A / 2E |
| 7 | `list_playlists` charge toutes les entrées pour les compter | `api/routes/playlists.py` | 2D |
| 8 | Chaque événement `player_state` fait recharger l'état **et** toute la file | `App.tsx` | 2D |
| 9 | Le scan fait une requête par piste, et une transaction par piste revenue | `core/indexer.py` | 2D |
| 10 | Modales sans rôle `dialog`, bouton de retrait de la file invisible au clavier | `components/*` | 2E |

## 6. Capacités réelles des moteurs (gapless, crossfade, ReplayGain)

| Moteur | Gapless | Crossfade | Gain par piste |
|---|---|---|---|
| `vlc` (par défaut) | libVLC 3 n'a pas d'enchaînement sans coupure garanti entre deux médias | Possible avec deux lecteurs internes **au même moteur** | À mesurer |
| `mpv` | Natif (`--gapless-audio`) avec sa liste interne | Non natif | Natif |
| `ffplay` | Impossible (un processus par piste) | Impossible | Filtre `volume` |
| `qt` | Non fourni par `QMediaPlayer` | Non fourni | Atténuation par le volume de sortie |
| `null` | Simulé, pour les tests | Simulé, pour les tests | Sans effet audible |

Conséquence : l'interface doit annoncer les capacités **du moteur actif** au lieu de promettre la même chose partout. Les valeurs réelles sont mesurées en 2C dans un conteneur isolé (puits PulseAudio nul), pas supposées.

## 7. Risques de régression

| Risque | Précaution |
|---|---|
| La purge supprime en cascade entrées de playlist, historique, préférences Discovery et liens Culture | Conséquences chiffrées avant confirmation, sauvegarde SQLite préalable, exclusion des pistes en playlist par défaut |
| Une absence temporaire (disque débranché) prise pour une suppression | Seul l'état `missing` est purgeable, fichier revérifié au moment de la purge |
| Double comptage d'écoute avec gapless/crossfade | Un seul point de passage d'une piste à la suivante, testé |
| Divergence entre FTS5 et la base | Triggers SQLite, contrôle au démarrage, reconstruction possible |
| Installation sans FTS5 | Repli sur la recherche actuelle |
| Chemins hostiles dans un M3U | Le contenu ne sert qu'à une comparaison avec la base ; aucun fichier cité n'est ouvert |
| Virtualisation et accessibilité | Nombre réel de lignes exposé (`aria-rowcount`), navigation clavier testée |

## 8. Dépendances nécessaires

- **Exécution : aucune nouvelle dépendance obligatoire.** mpv reste facultatif (déjà en `Suggests` du paquet).
- **Développement** : `@testing-library/react`, `@testing-library/user-event`, `@testing-library/jest-dom`, `jsdom`, `@playwright/test`, `@axe-core/playwright`.

## 9. Tests disponibles

| Suite | Contenu |
|---|---|
| pytest | 14 fichiers : base, migrations, scan, watcher, lecteur (moteur `null`), API, Culture, Discovery, tags, MPRIS sur un bus D-Bus privé |
| Vitest | Calcul des changements de tags, écran Système |
| CI | Frontend, backend 3.11 et 3.13, construction du `.deb`, installation/mise à jour/purge, test graphique sous Xvfb |

Non couvert au départ : sortie audio réelle, composants React, parcours E2E, charge, accessibilité.
