# 📝 Changelog

Toutes les modifications notables de ce projet sont documentées ici.

Format inspiré de [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/), versionnage [SemVer](https://semver.org/lang/fr/).

---

## [Non publié]

### ✨ Ajouté — 🧭 Musicotekor Discovery
- 🗄️ **Migration `004_discovery.py`** (+7 tables SQLite) : `listening_history`, `smart_playlists`, `track_discovery_prefs`, `radio_sessions`, `discovery_cache`, `game_sessions`, `discovery_goals` + modèles SQLAlchemy associés.
- 🐍 **Backend Discovery** (`Musicotheque/backend/discovery/`) :
  - `history.py` : enregistrement fiable des sessions d'écoute (hors pauses), distinction écoute significative (≥ 30 s ou ≥ 50 % du titre) vs skip, exclusion des statistiques propagée, notes 1–5 et étiquettes d'ambiance.
  - `stats.py` : statistiques générales, d'écoute et de couverture d'exploration réelles avec cache SQLite (TTL 30 s) invalidé automatiquement à chaque écriture.
  - `smart_playlists.py` : 12 présélections dynamiques + CRUD et évaluateur de règles combinables (aucune copie physique des fichiers audio).
  - `radios.py` : radios locales (`artist` enrichie par Culture, `style`, `decade`, `period`, `mood`, `smart`), mélange anti-répétition, persistance de la session active et exclusion définitive par titre.
  - `recommendations.py` : moteur déterministe explicable (raison + confiance `fort`/`modéré`/`exploration`) + découvertes d'artistes Culture absents localement.
  - `games.py` : Blind test local (flux audio `/api/library/tracks/{id}/stream`, réponse masquée avant soumission), jeu des pochettes, jeu des années, Quiz Culture strictement factuel, score/niveau et 5 objectifs personnels.
- 🔌 **API REST `/api/discovery/*`** (`backend/api/routes/discovery.py`) et hook `on_session_finished` + paramètre `source` dans `AudioPlayer` / `POST /api/player/play`.
- ⚛️ **Interface Discovery** (`Musicotheque/frontend/src/views/DiscoveryView.tsx` et `views/discovery/`) : 7 vues (Accueil, Radios, Playlists intelligentes, Recommandations, Statistiques, Historique, Jeux musicaux), client `discoveryApi.ts`, types `types/discovery.ts`, entrée `Discovery` dans `Sidebar.tsx` et câblage dans `App.tsx`.
- 🧪 **Tests** : `Musicotheque/tests/test_discovery_module.py` couvrant migration idempotente, bibliothèque vide, règles de significativité, historique/stats/exclusions, playlists intelligentes dynamiques, radios + Culture + persistance, recommandations et jeux sans fuite de réponse.

### ✨ Ajouté — 📖 Musicotekor Culture (Chansonor)
- 🗃️ **Snapshot éditorial hors ligne** `Musicotheque/backend/culture/data/chansonor_catalog.json` (1,75 Mo) : 577 artistes, 397 albums, 870 chansons (53 analyses), 13 articles, 27 termes de glossaire, 4 parcours guidés, 21 événements chronologiques, 5 collections et 617 métadonnées de portraits (609 Wikimedia réutilisables). Zéro parole protégée, zéro téléchargement automatique d'image.
- 🗄️ **Migration `003_culture.py`** (+12 tables `culture_*` dans SQLite) et modèles SQLAlchemy associés.
- 🐍 **Backend Culture** (`Musicotheque/backend/culture/`) : `normalization.py`, `importer.py` (idempotent par hash SHA-256, rapport d'import persisté), `matcher.py` (certain / probable / ambigu, multi-versions, liens manuels préservés), `service.py`, routes REST `/api/culture/*` et script CLI `Musicotheque/scripts/import_chansonor.py`.
- ⚛️ **Interface Culture** (`Musicotheque/frontend/src/views/CultureView.tsx` et `views/culture/`) : onglets Accueil, Artistes, Albums, Chansons (avec lecture locale directe et revue des liens ambigus), Chronologie, Encyclopédie, Glossaire, Parcours, Collections, Correspondances ; `CultureMediaFrame` (hors ligne par défaut, opt-in portraits Wikimedia) ; navigation `Sidebar` et recherche transversale `GlobalSearchBar`.
- 🧪 **Tests** : `Musicotheque/tests/test_culture_module.py` couvrant import réel, idempotence, mises à jour, rejets, droits médias, absence de paroles, matching multi-versions, ambiguïté, décisions manuelles et lecture locale.

### 📚 Documentation
- 🎨 `README.md` racine enrichi avec badges (hors ligne, lecture seule), icônes, raccourcis clavier réels (`Ctrl+K`, `Échap`, menus Qt) et liens vers les guides des sous-modules.
- 🔧 `Musicotheque/README.md` enrichi avec badges/icônes et aligné sur le code réel (`sort_by`/`sort_dir`, `is_favorite`, `queue_ids`, `items`+`tracks`, raccourcis clavier exacts).
- ⚛️ `Musicotheque/frontend/README.md` et 🖥️ `Musicotheque/desktop/README.md` mis à jour (remplacent les textes temporaires de la Mission 1).
- 🧭 `CONTEXT.md` complété : contrats d'API exacts, état vérifié sur Python 3.11.2 et 3.13.5, audit statique rapide, liste exhaustive des travaux restants et note sur la synchronisation GitHub depuis AI Studio.
- 📝 Mise à jour de ce `CHANGELOG.md`.

### 🧹 Maintenance
- 🗑️ `Musicotheque/.pytest_cache/` retiré de l'index Git (cache local qui n'aurait jamais dû être versionné).
- 🙈 `.gitignore` racine complété : `__pycache__`, `*.py[cod]`, `.venv`/`venv`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`, couverture, bases SQLite (`*.db`, `-wal`, `-shm`), fichiers d'IDE.
- 📁 `Musicotheque/data/.gitkeep` ajouté : le dossier documenté existe désormais dans tout clone.

### 🐛 Corrigé
- 🧪 `Musicotheque/tests/test_mission2_integration.py` : utilisation stricte de `is_favorite`, `sort_by` et `sort_dir` (remplace `favorite`, `sort` et `order` qui étaient ignorés par FastAPI/Pydantic).

### ✅ Vérifié (28/12/2026)
- 🧪 `pytest` : **16 passed** avec `frontend/dist` compilé (15 passed, 1 skipped sans build) — vérifié sous Python 3.13.5 et dans `.venv` Python 3.11.2.
- ⚛️ `npm run build` / `tsc --noEmit` + Vite : réussi.
- 🐚 `bash -n` sur `install.sh` et `launch.sh` + `launch.sh --help` : réussi.

### ✅ Vérifié (29/12/2026)
- 🧪 `pytest` après intégration de `8799b3e` : **15 passed, 1 skipped** sans build du frontend (Python 3.13.5).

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
