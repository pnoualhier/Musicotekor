# 🧭 CONTEXT — Musicotekor / Musicothèque

> Document de référence pour reprendre le projet à tout moment (humain ou IA).
> Il décrit **ce qui a été fait**, **les décisions prises**, **l'état vérifié** et **tout ce qu'il reste à faire**.
> Dernière mise à jour : **30/12/2026** — après la consolidation **Musicotekor Core** (faisant suite à **Culture (Chansonor)** et **Discovery**).

---

## 1. 🎯 Vision et contraintes non négociables

**Musicothèque** est une application musicale **locale et hors ligne** pour **Debian Linux** qui indexe et lit une collection audio répartie sur disques internes, disques externes et montages.

| # | Contrainte | Conséquence concrète |
|---|---|---|
| 1 | 🔐 **Lecture seule absolue sur les fichiers audio** | Jamais de déplacement, copie, renommage, suppression ni écriture de tags/pochettes. Ouverture en `rb` uniquement. Aucune route d'écriture fichier. Toute donnée nouvelle (favoris, notes, pochettes en cache, tags corrigés…) va **dans la base ou en XDG**, jamais à côté des fichiers musicaux. |
| 2 | 🏠 **Local uniquement** | Backend sur `127.0.0.1:8765`, dev Vite sur `127.0.0.1:5173`. Pas d'exposition réseau. |
| 3 | 🌐 **100 % hors ligne** | Aucune police, image, pochette ou script téléchargé. Pas de télémétrie, pas de cloud. |
| 4 | 🐧 **Debian Linux** comme cible | Conventions XDG, inotify, paquets `apt`, moteurs audio Debian, fichier `.desktop`. |
| 5 | 💽 **Disques amovibles** | Une piste sur un disque absent est marquée `missing` (avec `missing_since`), **jamais supprimée** ; elle redevient `present` à la reconnexion. |
| 6 | 🇫🇷 **Langue** | Interface, messages d'erreur API et documentation en français. Code et identifiants en anglais. |
| 7 | 🚫 **Pas de données fictives** | Aucune donnée de démonstration ; les tests génèrent leurs fichiers audio avec `ffmpeg`. |

---

## 2. 🕰️ Historique du dépôt

| Commit | Contenu |
|---|---|
| `9fd24e4` | *Initial commit* — README générique Google AI Studio. |
| `b3e95d4` | **Mission 1** — backend FastAPI, base, scanner, watcher, lecteur, API, 13 tests ; squelette Vite/React AI Studio à la racine. |
| `3f9a447` | **Mission 2** — favoris (migration 002), pochettes intégrées, file d'attente hydratée, service du frontend compilé, frontend React complet, application desktop PySide6, scripts d'installation/lancement, 3 tests d'intégration. |
| `8799b3e` | Documentation & alignement : README racine enrichi (badges, icônes, raccourcis), `Musicotheque/README.md` + `frontend/README.md` + `desktop/README.md` mis à jour et alignés sur le code, `CONTEXT.md` exhaustif, `CHANGELOG.md` à jour, correction stricte des paramètres `is_favorite` / `sort_by` / `sort_dir` dans `test_mission2_integration.py`. |
| `bda19a7` | Documentation : README racine (badges & icônes), `CONTEXT.md`, `CHANGELOG.md`. |
| *(ce commit)* | Hygiène : `Musicotheque/.pytest_cache/` retiré de l'index Git, `.gitignore` racine complété (Python, venv, caches, bases SQLite, IDE), `Musicotheque/data/.gitkeep` ajouté. |

- 🌐 Dépôt : `https://github.com/pnoualhier/Musicotekor`, branche `main`.
- 🤖 Le projet est développé en partie dans **Google AI Studio** : les fichiers racine (`index.html`, `src/`, `package.json` « react-example », `vite.config.ts`, `tsconfig.json`, `metadata.json`, `.env.example`) servent à l'**aperçu AI Studio**. Depuis la Mission 2, `src/App.tsx` et `src/index.css` **réexportent** `Musicotheque/frontend/src`. Ils ne sont **pas** utilisés par l'application locale.
- ⚠️ L'environnement conteneur AI Studio n'embarque pas `.git` en local : la synchronisation avec GitHub se fait via le panneau **GitHub** d'AI Studio. Depuis un clone local Debian, **toujours faire `git pull --rebase` avant de travailler/pousser**.

---

## 3. ✅ Ce qui a été fait

Tout le code de l'application est dans **`Musicotheque/`**. Version : backend `1.0.0` (`backend/__init__.py`), frontend `1.0.0` (`frontend/package.json`).

### 3.1 🏗️ Mission 1 — Backend (`Musicotheque/backend/`)

| Module | Rôle |
|---|---|
| `main.py` | App FastAPI, câblage des services, middleware `Host`/`Origin`, `GET /api/health`, WebSocket `/ws`, cycle de vie, choix du moteur (`MUSICOTHEQUE_AUDIO_ENGINE` > config), **service SPA de `frontend/dist`** (Mission 2), `uvicorn.run`. |
| `api/dependencies.py` | Conteneur de services partagé. |
| `api/websocket.py` | Hub WebSocket ; `broadcast_threadsafe` pour les threads scanner/watcher/lecteur. |
| `api/routes/library.py` | Pistes (recherche titre/fichier/artiste/album/genre, filtres, tri, pagination), favoris, artistes, albums + détail + pochette, genres, stats, doublons, streaming HTTP Range (206/416). |
| `api/routes/scanner.py` | Scanner (start/stop/status/history) + CRUD emplacements. |
| `api/routes/player.py` | Lecteur, file d'attente hydratée (`tracks`), suppression par index, moteurs. |
| `api/routes/playlists.py` | CRUD playlists, ajout/retrait, réorganisation. |
| `api/routes/settings.py` | Lecture / mise à jour persistante des paramètres. |
| `core/scanner.py` | Parcours récursif, filtre d'extensions, exclusions, cachés exclus, **symlinks non suivis**, erreurs de permission gérées, **annulable**. |
| `core/metadata.py` | `extract_metadata` (Mutagen, lecture seule, tolérant aux tags absents) + `extract_embedded_cover` (FLAC pictures, MP3 `APIC`, MP4 `covr`, OGG/Opus `metadata_block_picture`). |
| `core/indexer.py` | Indexation **incrémentale** (taille + mtime), **reconstruction complète**, déduplication artistes/albums/genres par clés normalisées, manquants, déplacements, statut des emplacements, historique. |
| `core/watcher.py` | watchdog : debounce, **stabilité d'écriture**, create/modify/move/delete, resync périodique, santé des emplacements (déconnexion/reconnexion), redémarrage avec backoff, détection **limite inotify**. |
| `core/duplicate_detector.py` | Doublons par métadonnées ou **SHA-256** exact à la demande (persisté dans `tracks.content_hash`). |
| `core/library_manager.py` | Façade : sync config ↔ base, scans en thread, requêtes, sérialisation, stats (dont favoris/playlists), `record_play`, `set_track_favorite`, `get_tracks_by_ids`, `get_album_detail`, `get_album_cover`, événements. |
| `database/` | SQLite **WAL** + clés étrangères ; modèles SQLAlchemy 2.x ; `migrator.py` + `001_initial.py` + `002_favorites.py`. |
| `player/audio_player.py` | `AudioEngine` abstrait + `AudioPlayer` (play/pause/stop/next/previous/seek/volume/shuffle/repeat, changement de moteur à chaud, fin de piste, callbacks). |
| `player/playback_queue.py` | File : navigation, aléatoire, répétition `off`/`one`/`all`, `remove_at`. |
| `player/engine_factory.py` | `vlc`, `qt`, `mpv` (IPC), `ffplay`, `null` ; détection et sélection auto. |
| `utils/` | `paths.py` (XDG + overrides), `config.py` (écriture atomique), `security.py` (emplacements interdits, confinement, `Origin`/`Host`), `logger.py` (rotatif). |

### 3.2 🗄️ Base de données (9 tables)

| Table | Contenu clé |
|---|---|
| `artists` | `name`, `normalized_name` (unique) |
| `albums` | `title`, `normalized_title`, `artist_id`, `year` — unique (`normalized_title`, `artist_id`) |
| `genres` | `name`, `normalized_name` (unique) |
| `scan_locations` | `path` (unique), `label`, `enabled`, `watch_enabled`, `status`, `mount_point`, `device_id`… |
| `tracks` | chemin, nom, format, taille, mtime, `content_hash`, titre, artiste, artiste d'album, album, genre, année, n° piste/disque, durée, bitrate, fréquence, canaux, `metadata_error`, `availability`, **`is_favorite`** (002), `play_count`, `last_played_at`, `indexed_at`, `updated_at`, `missing_since` |
| `playlists` | `name` (unique), `description` |
| `playlist_tracks` | `playlist_id`, `track_id`, `position` — unique (`playlist_id`, `position`) |
| `scan_history` | type, statut, dates, compteurs, résumé d'erreurs |
| `application_settings` | `key`, `value_json`, `description` |

Migrations : **001** schéma initial + index ; **002** colonne `tracks.is_favorite` + index `ix_tracks_is_favorite` (idempotente via `PRAGMA table_info`).

### 3.3 🎨 Mission 2 — Frontend (`Musicotheque/frontend/`)

React 19 · TypeScript 5 · Vite 6 · Tailwind 4 · lucide-react. Dev sur `127.0.0.1:5173` avec proxy `/api` et `/ws` → `127.0.0.1:8765`. Build → `frontend/dist` servi par le backend.

| Élément | Fichier | Rôle |
|---|---|---|
| Shell | `App.tsx` | Navigation, état global, synchronisation WebSocket, thème sombre/clair (persisté en `localStorage`) |
| Services | `services/api.ts`, `services/websocket.ts` | Client REST centralisé ; WebSocket avec reconnexion auto |
| Types | `types/musicotheque.ts` | Types alignés sur les réponses FastAPI |
| Utilitaires | `utils/format.ts` | Formatage durées, tailles, dates |
| Composants | `Sidebar`, `PlayerBar`, `QueueDrawer`, `TrackTable`, `AlbumArtwork`, `GlobalSearchBar`, `PlaylistPickerModal`, `ToastContainer` | Barre latérale, lecteur permanent, file d'attente, tableau de pistes + menu contextuel, pochette avec repli, recherche `Ctrl+K`, choix de playlist, notifications |
| Vues | `HomeView`, `AllMusicView`, `ArtistsView`, `AlbumsView`, `GenresView`, `PlaylistsView`, `FavoritesView`, `SettingsView` | Accueil (stats, derniers ajouts, récemment écoutés, playlists récentes), toute la musique, artistes, albums, genres, playlists, favoris, paramètres (emplacements, scan, historique, moteur audio, options) |

✅ `npm run build` (`tsc --noEmit && vite build`) réussit : ~351 kB JS (96 kB gzip), 42 kB CSS.

### 3.4 🖥️ Mission 2 — Desktop (`Musicotheque/desktop/main.py`)

- Démarre le backend en sous-processus (ou réutilise une instance active), attend `/api/health`, ouvre une fenêtre **PySide6 + Qt WebEngine**, arrête proprement le backend à la fermeture.
- Navigation WebEngine **limitée au serveur local** (`acceptNavigationRequest`).
- Menus natifs : `Fichier → Ajouter un dossier musical…` (`QFileDialog` → `POST /api/locations`), `Affichage → Actualiser / Plein écran / Zoom`.
- **Repli navigateur** automatique si PySide6/WebEngine absent.
- Options CLI : `--host`, `--port` (env `MUSICOTHEQUE_HOST` / `MUSICOTHEQUE_PORT`), `--browser`, `--backend-only`, `--no-spawn`, `--timeout`.
- `desktop/requirements.txt` : `PySide6>=6.7.0`.

### 3.5 🛠️ Scripts (`Musicotheque/scripts/`)

| Script | Rôle |
|---|---|
| `install.sh` | `.venv`, dépendances backend, `npm install && npm run build` ; options `--with-desktop`, `--with-vlc`, `--all`, `--install-desktop-entry` |
| `launch.sh` | `python -m desktop.main "$@"` |
| `run_backend.sh` | `python -m backend.main` |
| `run_tests.sh` | `pytest -v tests/` |
| `musicotheque.desktop` | Modèle de raccourci (`@MUSICOTHEQUE_ROOT@` remplacé par `install.sh`) |

### 3.6 🔌 API, contrats exacts & temps réel

- REST complète (liste dans le [README](README.md#-api-rest--websocket)) ; OpenAPI sur `/docs`.
- Ajouts Mission 2 : `GET /api/library/favorites`, `POST /api/library/tracks/{id}/favorite`, `GET /api/library/albums/{id}`, `GET /api/library/albums/{id}/cover`, `DELETE /api/player/queue/{index}`, filtres `favorite_only` / `played_only`, tri `last_played_at`, recherche par genre, `album_count` sur les artistes, `total_favorites` / `total_playlists` dans les stats, file d'attente avec `tracks`.
- **Contrats sensibles (à ne pas deviner)** :
  - `GET /api/library/tracks` : tri via **`sort_by`** et **`sort_dir`** (`asc`/`desc`), **pas** `sort`/`order`.
  - `POST /api/library/tracks/{id}/favorite` : corps JSON optionnel **`{"is_favorite": bool}`** (pas `favorite`) ; omis = bascule.
  - `POST /api/player/play` : corps JSON `{"track_id"?: int, "queue_ids"?: int[], "start_index"?: int}` (pas `queue_track_ids`).
  - `GET/PUT /api/player/queue`, `POST /queue/add`, `DELETE /queue/{index}`, `POST /queue/clear` : la réponse retourne **`items`** (liste d'IDs) et **`tracks`** (pistes hydratées), **pas** `track_ids`.
- WebSocket : `scan_progress`, `scan_completed`, `watcher_event` (`created`, `modified`, `moved`, `deleted`, `location_disconnected`, `location_reconnected`, `location_unavailable`, `watcher_started`, `inotify_limit`, `watcher_error`), `player_state`, `library_notification` (`action`: `location_added`, `location_updated`, `location_removed`, `scan_completed`, `added`, `updated`, `missing`, `unavailable`, `reconnected`, `favorite_updated`).

### 3.7 ⚙️ Configuration (`config/config.json` → `~/.config/musicotheque/`)

- `locations`, `supported_extensions` (9 formats), `excluded_directories`, `exclude_hidden_files: true`, `follow_symlinks: false`.
- `watcher` : debounce 1 s, stabilité 0,4 s × 2 (timeout 30 s), resync 300 s, check déconnexion 10 s, 5 redémarrages max, backoff 5 s.
- `player` : `preferred_engine: auto`, volume 80, `repeat_mode: off`, `shuffle: false`, `restore_queue: false`.
- `server` : `127.0.0.1:8765`, `allowed_origins` (5173, 3000, 8765 sur `127.0.0.1` et `localhost`).
- `general` : `fr`, log `INFO`, pagination 50 / max 500.

### 3.8 🔒 Sécurité implémentée

Loopback · `Host` + `Origin` (HTTP & WS) · pas de CORS `*` · emplacements système refusés · confinement `realpath` (audio, pochettes, `frontend/dist`, routes `api/`, `ws`, `docs`, `openapi.json`, `redoc` exclues du fallback SPA) · lecture seule `rb` · SQL paramétré · WebEngine restreint au local · pochette servie avec `X-Content-Type-Options: nosniff`.

### 3.9 🧪 Tests — état vérifié le 28/12/2026

- Vérifié sous **Python 3.13.5** (session externe) et dans `Musicotheque/.venv` **Python 3.11.2** (conteneur AI Studio), `ffmpeg` présent :
  - Sans `frontend/dist` : **15 passed, 1 skipped**.
  - Avec `frontend/dist` compilé : **16 passed** (`test_mission2_integration.py` vérifie désormais strictement `is_favorite`, `sort_by` et `sort_dir`).
  - Frontend : build Vite (`Musicotheque/frontend/dist`) réussi en ~0,6 s ; `tsc --noEmit` (`lint_applet`) et `compile_applet` sans erreur.
  - Scripts shell : `bash -n` validé sur `install.sh` et `launch.sh` ; `launch.sh --help` validé.
  - Audit rapide statique (`grep` backend & desktop) : aucun `shell=True`, aucun CORS `*`, aucun accès en écriture sur les fichiers audio (les seuls `os.unlink` concernent la socket temporaire `mpv` et le fichier temporaire atomique de `config.py`).
  - Limites du conteneur AI Studio : `PySide6`, `libvlc5`/`python-vlc` et `mpv` absents (repli navigateur et `ffplay` / `null`).
  - ⚠️ 1 avertissement non bloquant : `StarletteDeprecationWarning` (httpx avec `starlette.testclient`).

| Fichier | Tests |
|---|---|
| `test_scanner_and_metadata.py` (4) | formats/exclusions/cachés/symlinks · permissions · annulation · métadonnées lecture seule |
| `test_database_and_indexer.py` (3) | migrations idempotentes · indexation initiale/incrémentale/reconstruction/manquants · doublons |
| `test_watcher_and_drives.py` (3) | create/modify/move/delete · stabilité · déconnexion/reconnexion |
| `test_player_and_api.py` (3) | file/aléatoire/répétition · contrôles & changement de moteur · API & sécurité |
| `test_mission2_integration.py` (3) | favoris (`is_favorite`)/artistes/genres/pochette/tri (`sort_by`/`sort_dir`)/file hydratée (`items`+`tracks`) · service `dist` + anti-traversal · utilitaires du lanceur |

### 3.10 📝 Documentation

`README.md` (racine, vitrine avec badges & icônes) · `CONTEXT.md` (ce fichier) · `CHANGELOG.md` · `Musicotheque/README.md` (technique, enrichi avec badges, icônes et contrats alignés) · `Musicotheque/frontend/README.md` · `Musicotheque/desktop/README.md`.

### 3.11 📖 Module Culture (Chansonor) — 30/12/2026

- **Snapshot éditorial hors ligne** : `Musicotheque/backend/culture/data/chansonor_catalog.json` (1,75 Mo) extrait de `https://chansonor.swinux.ch/` : **577 artistes**, **397 albums**, **870 chansons** (**53 analyses** sans paroles protégées), **13 articles encyclopédiques**, **27 termes de glossaire**, **4 parcours guidés**, **21 événements chronologiques**, **5 collections**, **617 métadonnées de portraits artistes** (dont **609** Wikimedia sous licences réutilisables CC / Public domain). Aucune image externe téléchargée, aucune parole protégée importée.
- **Base de données (migration `003_culture.py`, +12 tables)** : `culture_artists`, `culture_albums`, `culture_songs`, `culture_media`, `culture_articles`, `culture_glossary_terms`, `culture_timeline_events`, `culture_guided_paths`, `culture_collections`, `culture_track_links`, `culture_artist_links`, `culture_import_runs`.
- **Backend (`Musicotheque/backend/culture/`)** : `normalization.py`, `importer.py` (idempotent, hash SHA-256, filtrage anti-paroles, conservation provenance/crédits/licences), `matcher.py` (niveaux `certain`/`probable`/`ambiguous`, liens manuels préservés, multi-versions sans fusion physique), `service.py`, routes `/api/culture/*`, CLI `Musicotheque/scripts/import_chansonor.py`.
- **Frontend (`Musicotheque/frontend/src/`)** : `types/culture.ts`, `services/cultureApi.ts`, `components/culture/CultureMediaFrame.tsx` (mode hors ligne par défaut, opt-in Wikimedia explicite), `views/CultureView.tsx` + `views/culture/` (`CultureHomeView`, `CultureArtistsView`, `CultureAlbumsView`, `CultureSongsView`, `CultureExploreViews`, `CultureMatchesView`), entrée `Culture` dans `Sidebar.tsx`, recherche transversale dans `GlobalSearchBar.tsx`, câblage dans `App.tsx`.
- **Limites honnêtes** : pas de tableaux séparés d'anecdotes dans le bundle public Chansonor ; règles JS dynamiques de `collections` non exécutées côté serveur ; `.venv` Python non présent dans le conteneur courant (compilations `py_compile`, tests de normalisation/snapshot et build Vite `Musicotheque/frontend/dist` exécutés ; `pytest` complet à relancer dans l'environnement Debian avec `.venv`).

### 3.12 🛡️ Module Core — Consolidation — 30/12/2026

- **Base de données (migration `005_core_consolidation.py`, idempotente)** :
  - Colonnes ajoutées à `tracks` : `relative_path`, `track_total`, `composer`, `author`, `comment`, `musicbrainz_track_id`, `musicbrainz_album_id`, `musicbrainz_artist_id`, `isrc`, `has_cover`, `cover_source`.
  - Colonnes ajoutées à `scan_history` : `files_skipped`, `duration_seconds`.
  - 5 nouveaux index : `ix_tracks_isrc`, `ix_tracks_has_cover`, `ix_tracks_year`, `ix_tracks_duration`, `ix_tracks_mb_track`.
- **Sauvegarde et restauration SQLite (`backend/database/backup.py`)** :
  - API en ligne SQLite dans le répertoire XDG `backups/` (`get_backups_dir()`), conservation automatique des **20 dernières** sauvegardes.
  - Sauvegarde automatique `pre-migration-XXX` avant exécution de migrations en attente sur une base déjà peuplée (`migrator.py`).
  - Restauration sécurisée (`GET/POST /api/settings/backups`, `POST /api/settings/backups/restore`) exigeant `confirm_restore: true`, validation stricte du nom de fichier confinée au dossier `backups/`, vérification `PRAGMA integrity_check`, arrêt du scan et fermeture du pool avant remplacement, puis instantané de sécurité `pre-restore`.
- **Scanner, métadonnées & pochettes** :
  - `metadata.py` : lecture étendue en lecture seule + `find_folder_cover()` (`cover`/`folder`/`front`/`album` `.jpg/.jpeg/.png/.webp`, max 12 Mio, non-symlink) + `write_track_tags(..., confirm_write=False)` strictement opt-in (refus API 400 sans `confirm_write: true`).
  - `cover_cache.py` : cache local XDG (`album_{id}.img` + `.meta.json`), priorité `cache → intégrée → dossier → aucune`, stats et purge (`GET /api/library/covers/cache`, `POST /api/library/covers/cache/purge`), en-tête HTTP `X-Cover-Source`.
  - `indexer.py` & `library_manager.py` : `relative_path`, `files_skipped`, `duration_seconds`, reliaison non destructive `relink_location` (`POST /api/locations/{id}/relink`) préservant IDs, favoris, playlists, historique et liens Culture.
  - `duplicate_detector.py` : modes `metadata`, `probable` (NFKD ±2 s), `size` et `exact` (SHA-256), strictement en lecture seule.
- **Lecteur & interface Core** :
  - `audio_player.py` & `main.py` : `restore_queue` persistant dans `application_settings` (`player_queue_state`) sans lecture automatique, bannière d'avertissement si des pistes restaurées manquent ou ne sont plus autorisées, mode muet `POST /api/player/mute`.
  - UI : `TagEditorModal.tsx` (confirmation explicite avant écriture), panneau « Plus de filtres » dans `AllMusicView.tsx` (`year_min`/`year_max`/`duration_min`/`duration_max`/`has_cover`), sections Sauvegardes/Cache pochettes/Doublons/Reliaison/`restore_queue`/Historique enrichi dans `SettingsView.tsx`.
- **Scripts & tests** : `scripts/uninstall.sh` (`--remove-venv`, `--remove-cache`, `--remove-data` avec confirmation `oui`, fichiers musicaux jamais touchés) et `tests/test_core_consolidation.py` (6 tests).
- **Procédure manuelle de sauvegarde / restauration** :
  - *Via l'interface* : **Paramètres → Sauvegardes de la base locale** → « Créer une sauvegarde » ou « Restaurer » → « Confirmer restauration ».
  - *Via l'API* : `POST /api/settings/backups` puis `POST /api/settings/backups/restore` avec `{"filename": "<fichier>.db", "confirm_restore": true}`.
  - *En ligne de commande (hors application)* : copier la base depuis `~/.local/share/musicotheque/` (avec arrêt préalable de l'app ou via `sqlite3 musicotheque.db ".backup '/chemin/sauvegarde.db'"`).
- **Limites restantes (honnêteté de vérification)** : dans le conteneur AI Studio, `Musicotheque/.venv` / `pip` / `pytest` / `mutagen` / `fastapi` / `sqlalchemy` ne sont pas installés : `test_core_consolidation.py`, `test_culture_module.py` et `test_discovery_module.py` sont vérifiés en syntaxe (`py_compile`) mais doivent être exécutés sur Debian via `./Musicotheque/scripts/run_tests.sh`. Les moteurs audio matériels (`vlc`, `qt`, `mpv`, `ffplay`) ne sont pas testables matériellement dans ce conteneur.

---

## 4. 🧠 Décisions techniques à respecter

1. **FastAPI + SQLite WAL + SQLAlchemy 2.x**, pas de serveur de base externe.
2. **Migrations** : nouveau fichier `NNN_nom.py` (`VERSION`, `NAME`, `upgrade(conn)`), **idempotent**, ajouté à `MIGRATION_MODULES` dans `migrator.py`. Ne jamais modifier une migration existante.
3. **Indexation incrémentale** sur (`file_size`, `file_mtime`) ; SHA-256 uniquement à la demande.
4. **Disponibilité** `present` / `missing` (+ `inaccessible`, `disconnected` acceptés par l'API) ; aucune suppression automatique.
5. **Moteur audio abstrait** : nouveau moteur = nouvelle classe dans `engine_factory.py`.
6. **Lecture côté serveur** : le son sort de la machine via le moteur ; le frontend **pilote** le lecteur, il ne joue pas l'audio lui-même (le flux `/stream` existe mais n'est pas utilisé par l'UI).
7. **Événements** : tout changement visible passe par le WebSocket.
8. **Pochettes** : uniquement intégrées aux fichiers, lues à la volée (5 premières pistes présentes de l'album), sans cache disque pour l'instant.
9. **Le frontend vit dans `Musicotheque/frontend/`** ; la racine n'est qu'une enveloppe AI Studio.
10. **Ports** : backend 8765, Vite 5173, preview 4173 — tous sur `127.0.0.1`.

---

## 5. ⚠️ Points d'attention / dette connue

| # | Sujet | Détail |
|---|---|---|
| 1 | 🧹 Enveloppe AI Studio à la racine | `package.json` « react-example » avec `@google/genai`, `express`, `dotenv` inutilisés ; script `dev` sur `0.0.0.0:3000` (contraire à la politique loopback) ; `metadata.json` déclare encore `MAJOR_CAPABILITY_SERVER_SIDE_GEMINI_API` et le titre « Backend (Mission 1) » ; `.env.example` avec `GEMINI_API_KEY`. Décider : garder pour AI Studio ou supprimer. |
| 2 | ✅ ~~`.pytest_cache` versionné~~ | **Corrigé le 29/12/2026** : retiré de l'index Git ; `.gitignore` racine complété (Python, `.venv`, caches, `*.db*`, IDE). |
| 3 | ✅ ~~READMEs obsolètes~~ | **Corrigé le 28/12/2026** : `Musicotheque/frontend/README.md` et `Musicotheque/desktop/README.md` reflètent désormais la Mission 2. |
| 4 | ✅ ~~Écarts doc ↔ code~~ | **Corrigé le 28/12/2026** : `Musicotheque/README.md` documente `sort_by`/`sort_dir`, `is_favorite`, `queue_ids`, `items`+`tracks` et les raccourcis réellement implémentés (`Ctrl+K`, `Échap`, menus Qt `Ctrl+O`/`F5`/`F11`/`Ctrl+0`/`Ctrl+Q`). Le dossier `Musicotheque/data/` (vide, les données réelles vont en XDG) n'était pas versionné car Git ignore les dossiers vides : `data/.gitkeep` ajouté le 29/12/2026 pour qu'il existe dans tout clone. |
| 5 | ✅ ~~`player.restore_queue`~~ | **Corrigé le 30/12/2026** (Core) : persisté dans `application_settings` (`player_queue_state`), restauré sans auto-lecture avec avertissement si des pistes manquent. |
| 6 | ✅ ~~Doublons sans interface~~ | **Corrigé le 30/12/2026** (Core) : panneau lecture seule dans `SettingsView.tsx` avec modes `metadata`, `probable`, `size` et `exact`. |
| 7 | ✅ ~~Pochettes non mises en cache~~ | **Corrigé le 30/12/2026** (Core) : cache XDG (`cover_cache.py`), pochettes de dossier (`cover.jpg`/`folder.jpg`/`front.jpg`/`album.jpg`) et purge dans `SettingsView.tsx`. |
| 8 | 🔊 Moteurs réels non testés | Seul `null` tourne en CI ; `vlc`/`qt`/`mpv`/`ffplay` non couverts. |
| 9 | 🧪 Pas de tests frontend | Ni Vitest ni tests E2E ; seule la compilation TypeScript est vérifiée. |
| 10 | 🧾 Dépréciation httpx/TestClient | À corriger lors d'une montée de version. |
| 11 | 📏 Bornes de versions | `websockets<16`, `pytest<9`, `watchdog<7`, etc. à revoir. |
| 12 | 🔐 Pas d'authentification | Tout processus local peut appeler l'API ; acceptable en mono-utilisateur, à réévaluer. |
| 13 | 📜 Pas de licence | Les fichiers AI Studio portent un en-tête Apache-2.0 : à confirmer et ajouter `LICENSE`. |
| 14 | 🔁 Pas de CI | Aucun workflow GitHub Actions. |

---

## 6. 🚧 Ce qu'il reste à faire

### 6.1 🧹 Nettoyage & hygiène (priorité haute)

- [x] Retirer `Musicotheque/.pytest_cache/` de l'index Git ; compléter le `.gitignore` racine (Python, `.venv`, caches) ; versionner `Musicotheque/data/` via `.gitkeep`.
- [x] Mettre à jour `Musicotheque/frontend/README.md` et `Musicotheque/desktop/README.md`.
- [x] Corriger `Musicotheque/README.md` (`sort_by`/`sort_dir`, `is_favorite`, raccourcis clavier réels) et enrichir la présentation (badges, icônes).
- [x] Corriger `test_mission2_integration.py` pour envoyer strictement `is_favorite`, `sort_by` et `sort_dir`.
- [ ] Décider du sort de l'enveloppe AI Studio (racine) ; si conservée : `dev` sur `127.0.0.1`, retirer `@google/genai`/`express`/`dotenv`, corriger `metadata.json`.
- [ ] Ajouter `LICENSE` (clarifier Apache-2.0 vs autre licence choisie).
- [ ] `pyproject.toml` (métadonnées, `ruff`, `mypy`), `pre-commit`, `eslint`/`prettier` côté frontend.
- [ ] CI GitHub Actions : lint Python + pytest (avec `ffmpeg`) + `npm run build` + test du service `dist`.
- [ ] Corriger la dépréciation `httpx`/`TestClient`.
- [ ] Revoir les bornes supérieures de dépendances Python (`websockets<16`, `pytest<9`, `watchdog<7`, etc.) et aligner la version de Vite/TypeScript entre racine et `Musicotheque/frontend/package.json`.

### 6.2 🔧 Fonctionnalités manquantes (backend + interface)

- [x] 🧬 **Vue Doublons** (modes `metadata` / `probable` / `size` / `exact`, lecture seule dans `SettingsView.tsx`).
- [x] ⏸️ **`restore_queue`** : persisté (`player_queue_state`), restauré au démarrage sans lecture automatique.
- [ ] ⌨️ **Raccourcis clavier globaux** : `Espace` lecture/pause, `←/→` seek, `Ctrl+←/→` piste préc./suiv., `↑/↓` volume, `M` muet (hors champs de saisie).
- [x] 📊 Vues « Les plus écoutés », statistiques avancées, historique d'écoute dédié, playlists intelligentes, radios locales, notes/tags d'ambiance & jeux (implémentés dans le module **Discovery**, migration `004`).
- [x] 💽 Reliaison d'emplacements / disques déplacés (`POST /api/locations/{id}/relink`) et bouton « Rescanner ce dossier » dans `SettingsView.tsx`.
- [ ] 🧹 Purge **manuelle** des pistes `missing` depuis longtemps (jamais automatique).
- [ ] 📤 Import / export de playlists **M3U/M3U8** (export dans un dossier choisi, jamais dans les dossiers musicaux sans accord).
- [ ] 🎧 Option de lecture dans le navigateur via `/stream` (utile en mode `--browser` sur une autre sortie audio).

### 6.3 🖼️ Pochettes & métadonnées

- [x] Cache de pochettes en XDG (`cover_cache.py`, stats & purge).
- [x] Prise en charge de `cover` / `folder` / `front` / `album` (`.jpg`/`.jpeg`/`.png`/`.webp`) du dossier de l'album (lecture seule, max 12 Mio).
- [ ] Pochettes pour les artistes (dérivées des albums).
- [ ] Paroles `.lrc` / tags de paroles en lecture seule.
- [ ] ReplayGain (lecture des tags) et normalisation côté lecteur.

### 6.4 🖥️ Intégration desktop Debian

- [ ] 🎛️ **MPRIS** (D-Bus) : touches multimédia, applets GNOME/KDE, écran de verrouillage.
- [ ] 🔔 Icône de zone de notification (`QSystemTrayIcon`) avec menu lecture/pause/suivant/quitter ; option « réduire dans la zone de notification ».
- [ ] 💬 Notifications système au changement de piste.
- [ ] 🖼️ Icône propre à l'application (remplacer `audio-x-generic`).
- [ ] 🔒 Instance unique (empêcher deux fenêtres / deux backends).
- [ ] ⏭️ Gapless / crossfade selon le moteur.

### 6.5 🔎 Performance & recherche

- [ ] Recherche plein texte **SQLite FTS5** (titre, artiste, album, genre, fichier).
- [ ] Virtualisation des longues listes dans `TrackTable` (bibliothèques > 50 000 pistes).
- [ ] Tests de charge du scan et du watcher sur grosses bibliothèques.

### 6.6 🧪 Qualité

- [ ] Tests frontend (Vitest + Testing Library) et E2E (Playwright) contre un backend `null`.
- [ ] Tests des moteurs réels, marqués `skip` s'ils sont absents.
- [ ] Tests WebSocket (ordre et contenu des événements).
- [ ] Tests de la migration 002 sur une base 001 existante (montée de version réelle).
- [ ] Accessibilité (navigation clavier, ARIA, contrastes des deux thèmes).

### 6.7 📦 Packaging & distribution

- [ ] Paquet **`.deb`** (dépendances `apt`, frontend précompilé, entrée de menu, icône).
- [ ] Service **systemd utilisateur** optionnel pour le backend.
- [ ] Fichier `sysctl` inotify optionnel.
- [ ] Documentation utilisateur finale (premier lancement, ajout d'emplacements, sauvegarde/restauration, dépannage).
- [ ] Gestion de version unique (backend + frontend) et tags Git (`v1.0.0`…).

### 6.8 ✨ Idées pour plus tard

Égaliseur · listes intelligentes (règles) · notes/étoiles · statistiques d'écoute avancées · interface multilingue (en) · thèmes supplémentaires · radios/flux · Last.fm (opt-in, contraire au « hors ligne » par défaut) · jeton d'accès local si l'API doit être protégée des autres processus.

### 6.9 🧭 Musicotekor Discovery — état & limites restantes

- **Implémenté** : migration `004_discovery.py` (7 tables : `listening_history`, `smart_playlists`, `track_discovery_prefs`, `radio_sessions`, `discovery_cache`, `game_sessions`, `discovery_goals`), package `backend/discovery/`, routes REST `/api/discovery/*`, hook de session d'écoute dans `AudioPlayer` + champ `source` sur `POST /api/player/play`, 7 vues UI sous `frontend/src/views/discovery/`, entrée `Discovery` dans la barre latérale, tests dans `tests/test_discovery_module.py`.
- **Limites connues / hors périmètre volontaire** :
  - Recommandations purement déterministes et locales (aucune IA/service cloud externe, pour préserver le fonctionnement 100 % hors ligne).
  - La suite `pytest` n'a pas pu être exécutée dans le conteneur AI Studio (`Musicotheque/.venv` / `pip` absents) : à exécuter sous Debian via `./Musicotheque/scripts/run_tests.sh`.
  - Le blind test lit des extraits locaux via `<audio>` et `/api/library/tracks/{id}/stream` (sans découpage audio côté serveur ni copie temporaire de fichier).

---

## 7. ▶️ Reprendre le travail rapidement

```bash
git pull --rebase
cd Musicotheque
./scripts/install.sh --all
./scripts/run_tests.sh       # exécute aussi test_culture_module.py, test_discovery_module.py et test_core_consolidation.py
./scripts/launch.sh          # fenêtre desktop, ou --browser
```

**Prochaine étape recommandée :** exécuter `./scripts/run_tests.sh` dans le `.venv` Debian pour valider `test_culture_module.py`, `test_discovery_module.py` et `test_core_consolidation.py` de bout en bout, puis §6.1 (CI) et §6.2 (raccourcis clavier globaux, import/export M3U8).
