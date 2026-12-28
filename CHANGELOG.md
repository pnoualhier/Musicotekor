# 📝 Changelog

Toutes les modifications notables de ce projet sont documentées ici.

Format inspiré de [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/), versionnage [SemVer](https://semver.org/lang/fr/).

---

## [Non publié]

### 📚 Documentation
- 🎨 Nouveau `README.md` racine avec badges, icônes et sommaire : présentation, état d'avancement, interface, structure, stack, installation, lancement, API, événements WebSocket, moteurs audio, XDG et sauvegarde, sécurité, tests, dépannage, feuille de route. Il remplace le README générique Google AI Studio.
- 🧭 Ajout de `CONTEXT.md` : contraintes, historique, travail des Missions 1 et 2, décisions techniques, dette connue et liste exhaustive des travaux restants.
- 📝 Ajout de ce `CHANGELOG.md`.

### ✅ Vérifié (28/12/2026)
- 🧪 `pytest` : **16 passed** avec `frontend/dist` compilé (15 passed, 1 skipped sans build), Python 3.13.5.
- ⚛️ `npm run build` (TypeScript + Vite) : réussi.

---

## [1.0.0] — 2026-12-28 — 🎨 Mission 2 : interface, desktop, favoris, pochettes

### ✨ Ajouté
- ⚛️ **Frontend** React 19 + TypeScript + Tailwind 4 + Vite 6 dans `Musicotheque/frontend/` :
  - Vues Accueil, Toute la musique, Artistes, Albums, Genres, Playlists, Favoris, Paramètres.
  - Barre de lecture permanente, file d'attente en tiroir, tableau de pistes avec menu contextuel, pochettes avec visuel de repli.
  - Recherche globale `Ctrl+K`, notifications toast, thèmes sombre/clair persistants.
  - Client REST centralisé et client WebSocket avec reconnexion automatique.
  - Dev server sur `127.0.0.1:5173` avec proxy `/api` et `/ws`.
- 🖥️ **Application desktop** PySide6 + Qt WebEngine (`desktop/main.py`) : démarrage/arrêt du backend, attente de `/api/health`, menus natifs (ajout de dossier, actualiser, plein écran, zoom), navigation limitée au local, repli navigateur ; options `--browser`, `--backend-only`, `--no-spawn`, `--host`, `--port`, `--timeout`.
- ❤️ **Favoris** : migration `002_favorites` (`tracks.is_favorite` + index), `GET /api/library/favorites`, `POST /api/library/tracks/{id}/favorite`, filtre `favorite_only`, événement `favorite_updated`.
- 🖼️ **Pochettes intégrées** (FLAC, MP3 `APIC`, MP4 `covr`, OGG/Opus) : `GET /api/library/albums/{id}/cover`.
- 💿 `GET /api/library/albums/{id}` (détail avec pistes ordonnées).
- 📋 File d'attente hydratée (`tracks` dans les réponses) et `DELETE /api/player/queue/{index}`.
- 🔎 Recherche de pistes étendue aux genres ; filtre `played_only` ; tri par `last_played_at`.
- 📊 Stats : `total_favorites`, `total_playlists` ; artistes : `album_count`.
- 🌐 Service du frontend compilé (`frontend/dist`) par le backend, avec fallback SPA et protection anti path traversal.
- 🛠️ Scripts `install.sh` (`--with-desktop`, `--with-vlc`, `--all`, `--install-desktop-entry`), `launch.sh`, modèle `musicotheque.desktop`.
- 🧪 `tests/test_mission2_integration.py` (3 tests).
- 📄 `Musicotheque/README.md` réécrit (installation, lancement, sauvegarde, dépannage).

### 🔄 Modifié
- Racine : `src/App.tsx` et `src/index.css` réexportent désormais `Musicotheque/frontend/src` (aperçu AI Studio) ; `index.html` en français, thème sombre.

---

## [0.1.0] — 2026-12-28 — 🏗️ Mission 1 : fondations techniques & backend

### ✨ Ajouté
- **Backend FastAPI** (`Musicotheque/backend/`) sur `127.0.0.1:8765`, OpenAPI `/docs`, `GET /api/health`.
- **SQLite** WAL + clés étrangères, SQLAlchemy 2.x, migrations ; schéma `001` (9 tables) et index.
- **Scanner** récursif sécurisé : 9 formats, exclusions, cachés ignorés, symlinks non suivis, permissions, annulation.
- **Métadonnées** en lecture seule (Mutagen), tolérantes aux tags manquants.
- **Indexation** incrémentale (taille + mtime), reconstruction complète, déplacements, manquants, historique.
- **Watcher** watchdog : debounce, stabilité d'écriture, resync périodique, déconnexion/reconnexion de disques, backoff, limite inotify.
- **Doublons** par métadonnées ou SHA-256.
- **Lecteur** : file d'attente, aléatoire, répétition off/one/all, seek, volume, compteur de lectures.
- **Moteurs audio** : VLC, Qt Multimedia, mpv, ffplay, null.
- **API REST** : bibliothèque (filtres, tri, pagination, stats, doublons, streaming HTTP Range), scanner, emplacements, lecteur, playlists, paramètres.
- **WebSocket** `/ws` : `scan_progress`, `scan_completed`, `watcher_event`, `player_state`, `library_notification`.
- **Configuration** atomique, conventions **XDG**, journaux rotatifs.
- **Sécurité** : loopback, `Host`/`Origin`, pas de CORS `*`, dossiers système refusés, confinement des chemins, lecture seule, SQL paramétré.
- **Tests** pytest (13) ; scripts `run_backend.sh`, `run_tests.sh`.
- Squelette Vite/React Google AI Studio à la racine.

---

## [0.0.0] — 2026-12-28 — 🌱 Initial commit
- README générique Google AI Studio.

[Non publié]: https://github.com/pnoualhier/Musicotekor/compare/3f9a447...HEAD
[1.0.0]: https://github.com/pnoualhier/Musicotekor/compare/b3e95d4...3f9a447
[0.1.0]: https://github.com/pnoualhier/Musicotekor/compare/9fd24e4...b3e95d4
[0.0.0]: https://github.com/pnoualhier/Musicotekor/commit/9fd24e4
