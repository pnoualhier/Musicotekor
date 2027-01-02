# 🧭 CONTEXT — Musicotekor / Musicothèque

> Document de référence pour reprendre le projet à tout moment (humain ou IA).
> Il décrit **ce qui a été fait**, **les décisions prises**, **l'état vérifié** et **tout ce qu'il reste à faire**.
> Dernière mise à jour : **02/01/2027 au soir**.
>
> | Où en est-on ? | |
> |---|---|
> | ✅ Terminé | Missions 1 et 2, Culture, Discovery, Core, stabilisation, Phase 1 (paquet Debian), Phase 2, **Phase 3**, **accès depuis le téléphone** |
> | 🌿 Dans Git | Phase 3 et téléphone sur la branche **`phase-3`**, poussée ; **pas encore dans `main`** ; CI pas encore passée dessus |
> | 📦 Publié | **v1.0.2**, sans les Phases 2 et 3 ni le téléphone |
> | ▶️ **Reprendre ici** | [§6, étape 1](#6--ce-quil-reste-à-faire), puis les commandes du [§7](#7-️-reprendre-le-travail-rapidement) |
> | 🚫 Pas commencé | Aucune Phase 4. Ne pas en commencer sans cadrage de l'utilisateur |

---

## 1. 🎯 Vision et contraintes non négociables

**Musicothèque** est une application musicale **locale et hors ligne** pour **Debian Linux** qui indexe et lit une collection audio répartie sur disques internes, disques externes et montages.

| # | Contrainte | Conséquence concrète |
|---|---|---|
| 1 | 🔐 **Respect des fichiers audio — écriture de tags uniquement volontaire** | Jamais de déplacement, copie, renommage, suppression, ni modification des données sonores. Scan, indexation, lecture, streaming, analyse, Culture, Discovery, doublons et sauvegardes ouvrent les fichiers en `rb` uniquement et **n'écrivent jamais** dedans. Toute donnée nouvelle (favoris, notes, pochettes en cache, corrections en base…) va **dans SQLite ou en XDG**. **Seule exception** : l'éditeur de tags (`TagEditorModal.tsx` → `PATCH /api/library/tracks/{id}/metadata` → `write_track_tags()`), sur action explicite de l'utilisateur : affichage des changements (ancienne → nouvelle valeur), case de confirmation, `confirm_write: true` obligatoire côté API (sinon 400), chemin limité aux emplacements autorisés (sinon 403), **seuls les champs modifiés sont envoyés**, 11 champs texte au maximum, puis réindexation depuis le disque. Voir le [§3.13](#313--stabilisation--30122026-en-pause). |
| 2 | 🏠 **Local uniquement** | Backend sur `127.0.0.1:8765`, dev Vite sur `127.0.0.1:5173`. Pas d'exposition réseau. **Seule exception** (demande de l'utilisateur du 02/01/2027) : l'accès depuis le téléphone, désactivé par défaut, par une seconde entrée à liste fermée d'actions ([détail](docs/PHONE_ACCESS.md)). |
| 3 | 🌐 **100 % hors ligne** | Aucune police, image, pochette ou script téléchargé. Pas de télémétrie, pas de cloud. **Seule exception** (décision utilisateur du 01/01/2027) : « Vérifier les mises à jour » (menu Système), **uniquement sur clic**, lit `api.github.com/repos/pnoualhier/Musicotekor/releases/latest`, n'envoie aucune donnée personnelle, n'installe rien. |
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
| `3ec6614` | Hygiène : `Musicotheque/.pytest_cache/` retiré de l'index Git, `.gitignore` racine complété (Python, venv, caches, bases SQLite, IDE), `Musicotheque/data/.gitkeep` ajouté. |
| `f38658e` | **Culture (Chansonor)** et **Discovery** (migrations 003 et 004). |
| `0b5d475` | **Core — consolidation** (migration 005) : cache de pochettes, sauvegardes, doublons UI, `restore_queue`, filtres, reliaison, éditeur de tags. |
| `ca90401` | **Stabilisation, partie 1** : bug de persistance Culture/Discovery corrigé, tests réparés (31/31), éditeur de tags durci, Vitest ajouté, scripts exécutables, docs harmonisées. Voir §3.13. |
| `9433162` | **Stabilisation, partie 2** : CI GitHub Actions, éditeur de tags (fichier protégé → 403, total de pistes conservé), source `culture_discovery`, tests `test_tag_policy.py` et `test_cross_module_integration.py`, `docs/VALIDATION_DEBIAN.md`. |
| `807c8e7` | Clôture de la stabilisation : actions GitHub en `node24`, docs harmonisées (READMEs), résultat de la CI consigné. |
| `1597226` | Blind test : exception conservée (décision utilisateur) et protégée par un test. |
| `3d8af02` | **Phase 1 — paquet Debian** : `debian/`, `packaging/`, lanceur `musicotekor`, icônes, instance unique, zone de notification, notifications, MPRIS, service utilisateur facultatif, dossiers XDG `musicotekor`, migrations atomiques avec sauvegarde obligatoire, jobs CI `deb*`, 5 documents. Voir §3.15. |
| `e2c889f` | Tag **v1.0.0** : première GitHub Release avec le `.deb` (test d'installation : arrêt du backend contrôlé et diagnostiqué). |
| `1565acd` | **v1.0.1** : licence **MIT** (`LICENSE`, `debian/copyright`), versions alignées en 1.0.1, procédure de release documentée. |
| `3371adf` | Écran **Système** (version, date de sortie, vérification manuelle des mises à jour), liens `https` vers le navigateur, correction du backend orphelin. |
| tag `v1.0.2` | **v1.0.2** : versions alignées, release publiée avec ce paquet. Essayée et validée par l'utilisateur sur son bureau le 01/01/2027. |
| `d4f932f` | **Phase 2** fusionnée dans `main` (demande de fusion n° 1, CI 7/7). Voir §3.16. |
| `8ff3ab4` | Cadrage de la Phase 3 ajouté à ce fichier (§8.3). |
| `146fb09` | **Phase 3** complète (3A à 3G), migration 008. Branche `phase-3`. Voir §3.17. |
| `49daf61` | **Accès depuis le téléphone**. Branche `phase-3`. Voir §3.18. |
| *(commit suivant)* | Ce point de reprise, README et CHANGELOG. |

- 🌐 Dépôt : `https://github.com/pnoualhier/Musicotekor`, branche `main`.
- 🤖 Le projet est développé en partie dans **Google AI Studio** : les fichiers racine (`index.html`, `src/`, `package.json` « react-example », `vite.config.ts`, `tsconfig.json`, `metadata.json`, `.env.example`) servent à l'**aperçu AI Studio**. Depuis la Mission 2, `src/App.tsx` et `src/index.css` **réexportent** `Musicotheque/frontend/src`. Ils ne sont **pas** utilisés par l'application locale.
- ⚠️ L'environnement conteneur AI Studio n'embarque pas `.git` en local : la synchronisation avec GitHub se fait via le panneau **GitHub** d'AI Studio. Depuis un clone local Debian, **toujours faire `git pull --rebase` avant de travailler/pousser**.

---

## 3. ✅ Ce qui a été fait

Tout le code de l'application est dans **`Musicotheque/`**. Version affichée : `1.0.2` partout, **à augmenter avant la prochaine publication** (§6, étape 4).

> Les §3.1 à §3.16 décrivent chaque étape **telle qu'elle était à sa date**. En cas d'écart, le §3.17, le §3.18 et le code font foi.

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

**Ajoutés ensuite**

| Module | Rôle |
|---|---|
| `culture/`, `discovery/` | Modules Culture (§3.11) et Discovery (§6.9) |
| `database/backup.py` | Sauvegardes et restauration (§3.12) |
| `core/` | `cover_cache`, `m3u` et `playlist_io` (playlists M3U), `missing_tracks` (purge), `lyrics`, `replaygain`, `artist_images`, `search_index` (FTS5) ; Phase 3 : `personal` (étoiles, tags, annotations), `file_facts` |
| `discovery/` (Phase 3) | `smart_rules` (règles), `periods` (périodes), `export` (CSV, JSON) |
| `player/` | `mpris` (Phase 1) ; Phase 3 : `equalizer`, `browser_engine` |
| `remote/` et `api/routes/remote.py` | Accès depuis le téléphone : `devices`, `gate`, `access` (§3.18) |
| `utils/` (Phase 3) | `appearance`, `text_fold` |
| `desktop/` | `integration.py` (Phase 1), `texts.py` (français et anglais, Phase 3) |

### 3.2 🗄️ Base de données (31 tables, migrations 001 à 008)

Les 9 tables d'origine :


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

| Migration | Apport |
|---|---|
| **001** | Schéma initial et index |
| **002** | `tracks.is_favorite` |
| **003** | 12 tables Culture |
| **004** | 7 tables Discovery |
| **005** | Colonnes Core de `tracks` et `scan_history` (§3.12) |
| **006** | `track_replaygain`, `artist_images` (caches) |
| **007** | Recherche plein texte `tracks_fts`, tenue par des déclencheurs, et index de tri |
| **008** | `track_lyrics_presence` (cache) |

**Prochaine libre : 009.** L'accès depuis le téléphone n'en a pas demandé. Revenir de la Phase 3 à la 1.0.1 a été essayé sur une base de test : l'ancienne version l'ouvre et lit encore les morceaux.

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
  - Une route nouvelle est **refusée au téléphone** par défaut (§3.18).
  - `GET/PUT /api/player/queue`, `POST /queue/add`, `DELETE /queue/{index}`, `POST /queue/clear` : la réponse retourne **`items`** (liste d'IDs) et **`tracks`** (pistes hydratées), **pas** `track_ids`.
- WebSocket : `track_played`, `scan_progress`, `scan_completed`, `watcher_event` (`created`, `modified`, `moved`, `deleted`, `location_disconnected`, `location_reconnected`, `location_unavailable`, `watcher_started`, `inotify_limit`, `watcher_error`), `player_state`, `library_notification` (`action`: `location_added`, `location_updated`, `location_removed`, `scan_completed`, `added`, `updated`, `missing`, `unavailable`, `reconnected`, `favorite_updated`).

### 3.7 ⚙️ Configuration (`config/config.json` → `~/.config/musicotekor/`, ou `~/.config/musicotheque/` s'il existe déjà)

- `locations`, `supported_extensions` (9 formats), `excluded_directories`, `exclude_hidden_files: true`, `follow_symlinks: false`.
- `watcher` : debounce 1 s, stabilité 0,4 s × 2 (timeout 30 s), resync 300 s, check déconnexion 10 s, 5 redémarrages max, backoff 5 s.
- `player` : `preferred_engine: auto`, volume 80, `repeat_mode: off`, `shuffle: false`, `restore_queue: false`.
- `player`, depuis : `gapless`, `crossfade_enabled`, `crossfade_seconds`, `normalization`, `preamp_db`, `prevent_clipping` (Phase 2) ; `eq_enabled`, `eq_profile`, `eq_bands`, `eq_profiles` (Phase 3).
- `appearance` et `general.language` (Phase 3) ; `remote` : `enabled: false`, `port: 8766` (téléphone). Les téléphones associés sont dans `remote_devices.json`, à côté, lisible par l'utilisateur seul.
- `server` : `127.0.0.1:8765`, `allowed_origins` (5173, 3000, 8765 sur `127.0.0.1` et `localhost`).
- `general` : `fr`, log `INFO`, pagination 50 / max 500.

### 3.8 🔒 Sécurité implémentée

Loopback · `Host` + `Origin` (HTTP & WS) · pas de CORS `*` · emplacements système refusés · confinement `realpath` (audio, pochettes, `frontend/dist`, routes `api/`, `ws`, `docs`, `openapi.json`, `redoc` exclues du fallback SPA) · lecture seule `rb` · SQL paramétré · WebEngine restreint au local · pochette servie avec `X-Content-Type-Options: nosniff`. Téléphone : seconde entrée à part, voir §3.18.

### 3.9 🧪 Tests — historique

> ⚠️ **État actuel : voir §3.19.** Ci-dessous, l'état du 28/12/2026, avant Culture/Discovery/Core.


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

### 3.13 🧪 Stabilisation — 30/12/2026 (en pause)

Mission en 4 objectifs (cadrage fourni par l'utilisateur, « prompt maître ») : **(1)** harmoniser la doc et la politique des tags, **(2)** exécuter réellement les tests sous Debian et corriger les échecs, **(3)** ajouter une CI GitHub Actions, **(4)** vérifier les raccordements Core ↔ Culture ↔ Discovery. Règle : **pas de nouvelle fonctionnalité**, ne rien réécrire qui fonctionne, ne jamais modifier une assertion pour faire passer un test.

**Environnement réel utilisé** : Debian **13.8**, Python **3.13.5** (`Musicotheque/.venv`), Node **22.24.0**, npm **10.9.9**, ffmpeg/ffplay et libvlc présents ; paquets installés : fastapi 0.170.8, starlette 1.11.2, SQLAlchemy 2.1.10, mutagen 1.48.1, watchdog 6.0.0, pytest 8.4.2, httpx 0.29.0, PySide6 6.12.1, python-vlc 3.0.21203.

**Fait et vérifié (commandes réellement exécutées)** :

| # | Constat | Correction | Preuve |
|---|---|---|---|
| 1 | `./scripts/install.sh` → « Permission non accordée » : aucun script n'était exécutable dans Git (mode `100644`) | `git update-index --chmod=+x` sur `install.sh`, `launch.sh`, `run_backend.sh`, `run_tests.sh`, `uninstall.sh`, `import_chansonor.py` | `./scripts/install.sh --all` → exit 0 (venv, python-vlc, PySide6, build frontend) |
| 2 | Collecte pytest interrompue : `tests/test_core_consolidation.py` importait `backend.player.null_engine` (module inexistant) | Import corrigé vers `backend.player.engine_factory` (où la classe a toujours été) | collecte OK |
| 3 | 🐛 **Vrai bug** : 19 blocs d'écriture de Culture et Discovery utilisaient `db.session()` **sans `write=True`** ; or seule une session `write=True` fait `commit()` → **import Chansonor, liens de rapprochement, confirmations manuelles, historique d'écoute, playlists intelligentes, radios, jeux, préférences : rien n'était jamais enregistré** | `write=True` ajouté sur ces 19 blocs (`culture/importer.py`, `matcher.py`, `service.py` ; `discovery/games.py`, `history.py`, `radios.py`, `smart_playlists.py`, `stats.py`). Verrou `RLock` réentrant → pas d'interblocage | Sans le correctif : **8 failed** ; avec : **9 passed** (Culture + Discovery) |
| 4 | Tests Culture/Discovery écrits contre une API de fixtures différente : `generate_audio_file(year=…, duration_sec=…)`, `isolated_env["root"]` | Alias rétrocompatibles ajoutés dans `tests/conftest.py` (`year`→`date`, `duration_sec`→`duration`, clé `root`) | — |
| 5 | `test_discovery_module.py` : `get_applied_versions(db)` au lieu de `db.engine` (×2) ; `.count(4)` sur un `set` ; URL `/api/culture/matching/run` au lieu de `/api/culture/matches/run` (utilisée par le frontend et l'autre test) | Corrigés ; l'idempotence de la migration 4 est désormais vérifiée en comptant les lignes de `schema_migrations` (assertion **renforcée**, pas affaiblie) | — |
| 6 | Éditeur de tags : envoyait **les 11 champs à chaque enregistrement** et un champ vide valait `null` → **suppression du tag**. Le formulaire étant pré-rempli depuis la base, cela pouvait écrire le nom de fichier comme titre (repli `metadata.py:304`), réécrire `3/12` en `3`, ou supprimer des tags | `TagEditorModal.tsx` : `computeTagChanges()` n'envoie que les champs réellement modifiés, affiche « ancienne → nouvelle valeur » (suppression signalée), bloque l'envoi si rien n'a changé ou si un nombre est invalide | Vitest **5 passed** ; build OK |
| 7 | Aucun test frontend | Vitest 3.2.7 ajouté (`npm test`), `package-lock.json` désormais versionné (nécessaire pour `npm ci` en CI) | `npm test` → 5 passed |

**Résultat de la dernière exécution complète** : `./scripts/run_tests.sh` → **31 passed, 0 failed, 0 skipped** (8,2 s, avec `frontend/dist`) · `npm run build` → OK · `npm test` → **5 passed**.

**Audit de l'éditeur de tags (objectif 1.2)** :
- ✅ `write_track_tags()` : refuse sans `confirm_write=True`, vérifie l'existence du fichier, liste blanche de 11 champs, refuse les formats non pris en charge **avant** tout `save()` (WMA, AAC brut → 400), ne touche pas aux données sonores, n'est appelé que depuis `LibraryManager.update_track_metadata()` (aucun appel automatique : vérifié par `grep`).
- ✅ Route `PATCH /api/library/tracks/{id}/metadata` : 400 sans confirmation, `exclude_unset` (n'envoie que les champs fournis), 403 hors emplacements, 404 piste/fichier absent, 400 sur `ValueError`.
- ✅ Après écriture : réindexation forcée depuis le disque, invalidation du cache de pochette, événement WebSocket `track_metadata_updated`.
- ✅ Traité le 31/12/2026 (§3.14) : fichier protégé en écriture → **403** clair ; total de pistes/disques conservé.
- ⏳ Écriture non atomique (Mutagen écrit en place) : décision reportée (§6.0).

### 3.14 🧪 Stabilisation — partie 2 — 31/12/2026

| # | Constat | Correction | Preuve |
|---|---|---|---|
| 8 | Fichier protégé en écriture : `audio.save()` lève `MutagenError` (errno 13), non interceptée → **500** (reproduit sur un vrai fichier `chmod 444`) | `write_track_tags()` vérifie `os.access(W_OK)` avant toute écriture et convertit l'échec de `save()` en `PermissionError` → **403** « Fichier protégé en écriture : les tags n'ont pas été modifiés » ; autres échecs d'E/S → `TagWriteError` → 500 avec message explicite | `test_tag_policy.py` (échoue sans le correctif) |
| 9 | Modifier le n° de piste/disque écrasait le total : `3/12` → `4` (MP3 `TRCK`/`TPOS`, Vorbis `tracknumber`, MP4 `trkn`/`disk`) | `_with_existing_total()` conserve le total existant → `4/12` | `test_tag_policy.py` |
| 10 | Lecture lancée depuis une fiche Culture enregistrée avec la source `library` (les vues Culture n'envoyaient pas de `source`) | `CultureSongsView`, `CultureAlbumsView`, `CultureArtistsView` passent `'culture_discovery'` (valeur déjà proposée par le filtre de `DiscoveryHistoryView`) ; types de props élargis | build OK, scénario A |
| 11 | Aucun test des raccordements entre modules ni de persistance après redémarrage | `tests/test_cross_module_integration.py` : scénarios **A** (Culture → Core → Discovery), **B** (radio → file Core → suivant → historique ; mise en file ≠ écoute), **C** (bibliothèque → Culture, données distinctes), **D** (données incomplètes), **persistance après redémarrage** | 5 passed ; **4 échouent** si l'on retire le correctif `write=True` |
| 12 | Pas de CI | `.github/workflows/ci.yml` : job frontend (Node 22 : `npm ci`, `tsc`, Vitest, build, artefact `dist`) puis job backend (Python **3.11** et **3.13**, ffmpeg, pytest, rapports JUnit), `permissions: contents: read` | voir `docs/VALIDATION_DEBIAN.md` §8 |

**Raccordements vérifiés à la lecture du code** : toutes les lectures Culture et Discovery passent par `handlePlayTrack`/`handlePlayAll` d'`App.tsx` → `POST /api/player/play` (lecteur Core) ; l'historique est alimenté **uniquement** par le hook `on_session_finished` de `AudioPlayer` → `DiscoveryService.record_session` (aucun envoi direct depuis l'interface, donc pas de double comptage) ; `compute_session_flags` distingue `skipped` / `interrupted` / `completed` et la significativité.

**Exception assumée** : le blind test (`DiscoveryGamesView.tsx`) lit ses extraits avec un `<audio>` caché sur `/api/library/tracks/{id}/stream`, **hors du lecteur Core**. Il n'écrit pas dans l'historique (pas de pollution des statistiques) et ne remplace pas la file d'attente de l'utilisateur. **Décision de l'utilisateur (31/12/2026) : garder cette exception** (le faire passer par Core remplacerait la file en cours). Elle est inscrite au §4 n° 6, commentée dans le code et protégée par un test de non-régression.

**Dernière exécution locale (31/12/2026, Debian 13.8)** : `pytest` **40 passed** · `npm run lint` OK · Vitest **5 passed** · `npm run build` OK.


### 3.15 📦 Phase 1 — Paquet Debian et intégration au bureau — 31/12/2026

Rapport complet : [`docs/PHASE_1_DEBIAN_PACKAGING_REPORT.md`](docs/PHASE_1_DEBIAN_PACKAGING_REPORT.md). Guides : `docs/PACKAGING_DEBIAN.md`, `INSTALLATION_DEBIAN.md`, `DESKTOP_INTEGRATION.md`, `UNINSTALLATION_AND_DATA_PRESERVATION.md`.

| Sujet | Ce qui a été fait |
|---|---|
| Paquet | `musicotekor_1.0.0_all.deb`, natif (`debian/`, debhelper 13, `dh_python3 /usr/lib/musicotekor`). Dépendances = **paquets Debian** (pas de pip embarqué). **Debian 13 minimum** : Debian 12 a SQLAlchemy 1.4, Pydantic 1, pas de PySide6 (vérifié dans `debian:bookworm`). `pytest` tourne **pendant la construction** contre les bibliothèques Debian (56 passed, 1 ignoré). |
| Arborescence | `/usr/bin/musicotekor` (script), `/usr/lib/musicotekor/{backend,desktop,frontend/dist,config}`, `/usr/share/applications/musicotekor.desktop`, `/usr/share/icons/hicolor/*/apps/musicotekor.*`, `/usr/lib/systemd/user/musicotekor.service` (**jamais activé**). Aucun script de maintenance écrit à la main, **pas de `postrm`**, aucun fichier `/etc`. |
| Construction | `packaging/build-deb.sh` (Debian 13), `packaging/docker-build.sh` (conteneur ; `--worktree` ; `MUSICOTEKOR_TEST_VERSION` pour un candidat de mise à jour). Le réseau Docker bridge de la machine de dev ne sort pas : `--network host`. |
| Données | `backend/utils/paths.py` : dossiers **`musicotekor`** ; un dossier `musicotheque` existant est **réutilisé sur place** (jamais déplacé), chaque base XDG indépendamment. `describe_paths()` / `musicotekor --paths` sans effet de bord. |
| Migrations | Sauvegarde pré-migration **obligatoire** (sinon aucune migration) ; `MigrationError` explicite ; **`BEGIN` explicite** : chaque migration est atomique (bug réel : le pilote `sqlite3` validait les `CREATE` d'une migration en échec). |
| Instance unique | Backend : `flock` sur `<base>.lock` (code de sortie 3). Fenêtre : `flock` + `QLocalServer` dans `$XDG_RUNTIME_DIR` ; un 2ᵉ lancement restaure la fenêtre existante. Verrous libérés par le noyau après un plantage (testé avec `kill -9`). |
| Fenêtre | `WM_CLASS = ("musicotekor", "Musicotekor")` (était `main.py`), `desktopFileName = musicotekor`, icône ; menu **Options** (réduire dans la zone de notification — désactivé par défaut et grisé si absente ; notifications) ; préférences `~/.config/musicotekor/desktop.json` ; erreurs de démarrage en boîte de dialogue. |
| Zone de notification / notifications | `QSystemTrayIcon` (titre, lecture/pause, précédent, suivant, afficher, quitter) ; notifications `org.freedesktop.Notifications` via `python3-dbus-fast`, seulement si la fenêtre n'est pas active, remplacées d'une piste à l'autre. Pilotage du **lecteur Core** par l'API HTTP. |
| MPRIS | `backend/player/mpris.py`, dans le backend, sur la boucle asyncio d'uvicorn, appelle directement `AudioPlayer` (aucun second moteur). Activé seulement par `backend.main.main()` (jamais par les tests via `create_app`) ; `MUSICOTEKOR_MPRIS=0` le coupe ; absent sans `python3-dbus-fast` ou sans bus. |
| Tests | `tests/test_desktop_integration.py` (16) ; `conftest.py` : fixture `autouse` qui isole **tous** les dossiers XDG (2 fichiers de tests écrivaient dans `~/.cache` et `~/.local/state` réels). Scripts : `packaging/tests/inspect-deb.sh` (26/26), `install-upgrade-remove.sh` (37/37 : installation, usage, mise à jour sans réindexation, remove, réinstallation, purge — données et musique comparées par SHA-256), `gui-smoke.sh` (22/22 : Xvfb + openbox, D-Bus privé). |
| CI | Jobs `deb` (construction + pytest Debian + inspection, artefact `musicotekor-deb` 14 j), `deb-install` et `deb-gui` (conteneurs vierges). Pas de GitHub Release automatique. |
| Non vérifié | Zone de notification réelle, GNOME/KDE/Wayland, touches multimédias physiques, son réel, `lintian`, mise à jour depuis une version publiée (aucune n'existe). |

### 3.16 🎚️ Phase 2 — 01/01/2027

Rapport : [`docs/PHASE_2_FINAL_REPORT.md`](docs/PHASE_2_FINAL_REPORT.md). À savoir avant de modifier :

- **Lecteur** : `_monitor_tick` est le seul endroit qui termine un morceau. Un moteur prépare la transition, il ne fait jamais avancer la file.
- **VLC** : un lecteur neuf par morceau, démarrage direct ; libVLC ignore le volume à la fin d'un morceau (marges par format dans `VlcAudioEngine`). Les tests audio réels sont sensibles à la charge : les lancer au calme.
- **Recherche** : `tracks_fts` est tenue par des déclencheurs. Une nouvelle colonne indexée demande une migration et la mise à jour de `core/search_index.py`.
- **Listes** : les identifiants d'abord (`/track-ids`), les lignes ensuite (`useTrackList`). Ne pas recharger une liste entière.
- **Actions sur plusieurs morceaux** : `TrackActionsContext`, par identifiants.
- **Contrastes** : variables de couleur en tête de `index.css`.
- **Migrations** : vérifier avec `tests/data/library_1_0_2.sql`, produite par la vraie 1.0.2.

### 3.17 🎛️ Phase 3 — 02/01/2027

Rapport : [`docs/PHASE_3_FINAL_REPORT.md`](docs/PHASE_3_FINAL_REPORT.md).

| Sous-phase | Fait | Document |
|---|---|---|
| **3A** | Égaliseur 10 bandes, 8 profils fournis, profils personnels (VLC, mpv, FFplay) | [3A](docs/PHASE_3A_AUDIO_EQUALIZER.md) |
| **3B** | Playlists intelligentes : 22 critères, ET, OU, groupes, tri, aperçu | [3B](docs/PHASE_3B_SMART_PLAYLISTS.md) |
| **3C** | Étoiles, tags personnels, annotations, sur un morceau ou une sélection | [3C](docs/PHASE_3C_PERSONAL_RATINGS.md) |
| **3D** | Statistiques et historique sur une période libre, export CSV et JSON | [3D](docs/PHASE_3D_LISTENING_STATISTICS.md) |
| **3E** | Thème du système, trois couleurs, taille, densité, colonnes | [3E](docs/PHASE_3E_INTERFACE_CUSTOMIZATION.md) |
| **3F** | Interface, messages, exports et fenêtre en anglais | [3F](docs/PHASE_3F_INTERNATIONALIZATION.md) |
| **3G** | Son dans une page de navigateur, MPRIS `Raise` et `TrackList` | [3G](docs/PHASE_3G_BROWSER_MPRIS.md) |

À savoir avant de modifier :

- **Textes** : tout texte visible passe par `tr`, `trn` ou `trServer` (`frontend/src/i18n/`), et par `desktop/texts.py` pour la fenêtre. Un texte sans anglais fait échouer les tests.
- **Égaliseur** : libVLC baisse le son de 12 dB, FFplay ignore le filtre `equalizer`, `firequalizer` coupe l'enchaînement de mpv. Voir le document 3A.
- **Notes, tags, annotations** : `core/personal.py` et `track_discovery_prefs`, seule source.
- **Périodes** : `discovery/periods.py`, commun aux statistiques, à l'historique et aux exports.
- **Apparence et langue** : dans `config.json`. Le stockage du navigateur ne survit pas à la fermeture de la fenêtre de bureau.
- **États du lecteur** : numérotés (`revision`) ; l'interface ignore un état plus ancien que celui affiché.
- **Moteur « navigateur »** : la page exécute et signale, elle ne décide jamais. Voir le document 3G.
- **Fenêtre de bureau détectée par son verrou** (`/proc/locks`) : ne jamais essayer de prendre ce verrou depuis le serveur.
- **FastAPI de Debian 13 (0.115)** : plus ancien que celui du `.venv`. Une classe utilisée comme dépendance (`Depends()`) y empêchait tout démarrage : écrire des fonctions, et toujours passer la suite sur les bibliothèques Debian (construction du paquet) avant de conclure.
- **Tests dans le navigateur** : l'enregistrement de trace de Playwright compte comme un clic dans la page.

---

### 3.18 📱 Accès depuis le téléphone — 02/01/2027

Document : [`docs/PHONE_ACCESS.md`](docs/PHONE_ACCESS.md). Demandé par l'utilisateur : « accéder à mon dossier Musique depuis mon téléphone mobile sur le même réseau wifi, sans sortir de mon environnement ».

| Sujet | Ce qui a été fait |
|---|---|
| Entrée réseau | Second serveur, port **8766**, démarré seulement si l'accès est activé. Le serveur habituel reste sur `127.0.0.1`. |
| Association | QR code ou code à 6 chiffres : 5 minutes, une seule fois, annulé après 5 erreurs. 20 téléphones au plus. Retrait immédiat, même pendant un morceau. |
| Droits | Parcourir, écouter, file, volume, favoris, étoiles, tags personnels, annotations, radios, jeux. Rien d'autre. |
| Son | « Écouter ici » l'envoie au téléphone ; sinon télécommande. Il revient au PC, en pause, si la page se ferme ou ne répond plus (6 s environ). |
| Affichage | Menu repliable, barre compacte, listes sans débordement ; commandes prévues pour l'écran verrouillé (`mediaSession`). |
| Corrigé en route | Le navigateur pouvait garder une ancienne page d'entrée ; une page endormie pouvait retarder les autres. |

À savoir avant de modifier :

- **Une route ajoutée est fermée au téléphone** tant qu'elle n'est pas dans `ALLOWED` (`backend/remote/gate.py`). Ne jamais ouvrir l'écriture des tags, les réglages, les dossiers ni les sauvegardes.
- Côté interface, `isPhone` (`utils/phone.ts`) et la classe `computer-only` masquent ce qui est réservé à l'ordinateur. La mise en page, elle, dépend de la largeur (`md:`), pas de l'appareil.
- Le son est **prêté** (`lend_output`, `take_back_output`) : le moteur de l'ordinateur est gardé, et `preferred_engine` ne change jamais.
- L'adresse proposée vient des vraies cartes réseau : la route par défaut peut être celle d'un VPN.
- Le port 8766 est pris par cette entrée : ne pas le donner au serveur habituel (`--port`).
- La page est en HTTP : les fonctions que les navigateurs réservent à HTTPS (installation comme application, fonctionnement hors ligne) n'y sont pas disponibles.

### 3.19 🧪 État vérifié au 02/01/2027

Exécuté sur cette machine, **pas encore par la CI**.

| Suite | Résultat |
|---|---|
| `pytest`, environnement de développement | **336 réussis** : 313 et 23 pour le téléphone |
| `pytest`, bibliothèques de Debian 13 | **334 réussis, 3 ignorés** |
| Son réel sur une sortie virtuelle enregistrée | 37 réussis : VLC 18, mpv 10, FFplay 9 (avant le travail sur le téléphone, non rejoués depuis) |
| Vitest, TypeScript, construction | **104 réussis**, sans erreur |
| Playwright, parcours | **28** : 17 généraux, 5 avec le son dans la page, 6 pour le téléphone |
| Playwright, accessibilité | **36**, sans violation |
| Paquet : contenu · mise à jour depuis 1.0.1 puis purge · fenêtre Qt | **29 · 45 · 25** contrôles réussis |

**Jamais essayé** : un vrai téléphone, un iPhone, l'écran verrouillé, Firefox, Orca, l'égaliseur et le fondu sur une vraie carte son, la tâche CI `audio`.

---

## 4. 🧠 Décisions techniques à respecter

1. **FastAPI + SQLite WAL + SQLAlchemy 2.x**, pas de serveur de base externe.
2. **Migrations** : nouveau fichier `NNN_nom.py` (`VERSION`, `NAME`, `upgrade(conn)`), **idempotent**, ajouté à `MIGRATION_MODULES` dans `migrator.py`. Ne jamais modifier une migration existante.
3. **Indexation incrémentale** sur (`file_size`, `file_mtime`) ; SHA-256 uniquement à la demande.
4. **Disponibilité** `present` / `missing` (+ `inaccessible`, `disconnected` acceptés par l'API) ; aucune suppression automatique.
5. **Moteur audio abstrait** : nouveau moteur = nouvelle classe dans `engine_factory.py`.
6. **Un seul lecteur, Core** : le son sort de la machine via le moteur et le frontend **pilote**. Depuis la phase 3G, le moteur « navigateur », choisi par l'utilisateur, fait sortir le son dans une page, toujours sous les ordres de Core. **Seule lecture hors de Core, décidée par l'utilisateur le 31/12/2026** : le blind test (`DiscoveryGamesView.tsx`) lit ses extraits dans le navigateur (`<audio>` + `/api/library/tracks/{id}/stream`) pour ne pas remplacer la file d'attente en cours. Conditions de l'exception, vérifiées par `tests/test_cross_module_integration.py::test_blind_test_exception_does_not_touch_core_player_or_history` : ne modifie ni la lecture en cours, ni la file, ni l'historique d'écoute, ni les compteurs. Toute autre fonctionnalité doit passer par le lecteur Core.
7. **Événements** : tout changement visible passe par le WebSocket.
8. **Pochettes** : uniquement intégrées aux fichiers, lues à la volée (5 premières pistes présentes de l'album), sans cache disque pour l'instant.
9. **Le frontend vit dans `Musicotheque/frontend/`** ; la racine n'est qu'une enveloppe AI Studio.
10. **Ports** : backend 8765, Vite 5173, preview 4173 — tous sur `127.0.0.1`.
11. **Paquet Debian** : dépendances = paquets Debian (pas de pip embarqué) ; Debian 13 minimum ; aucun script de maintenance écrit à la main ; **jamais** d'écriture ni de suppression dans `$HOME` par le paquet ; service utilisateur jamais activé automatiquement ; aucun sysctl installé.
12. **Données utilisateur** : dossiers XDG `musicotekor`, ancien nom `musicotheque` réutilisé sur place. Ne jamais déplacer automatiquement des données utilisateur.
13. **Migrations** : jamais sans sauvegarde préalable réussie ; chaque migration dans une transaction explicite (`BEGIN`).
14. **Intégrations bureau** (MPRIS, zone de notification, notifications) : toujours via le lecteur Core ; toujours facultatives (l'application démarre sans elles).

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
| 8 | 🔊 Moteurs réels en CI | VLC, mpv et FFplay sont testés avec une sortie virtuelle enregistrée (`scripts/run_audio_tests.sh`). |
| 9 | ✅ ~~Tests frontend minimes~~ | **Traité en Phase 2** : Vitest avec Testing Library, et Playwright. |
| 10 | 🧾 Dépréciation httpx/TestClient | À corriger lors d'une montée de version. |
| 11 | 📏 Bornes de versions | `websockets<16`, `pytest<9`, `watchdog<7`, etc. à revoir. |
| 12 | 🔐 Pas d'authentification en local | Tout processus de l'ordinateur peut appeler l'API ; acceptable en mono-utilisateur, à réévaluer. Le téléphone, lui, doit être associé. |
| 13 | 📜 ~~Pas de licence~~ | **MIT** depuis la 1.0.1 (31/12/2026). Seul `src/App.tsx` (enveloppe AI Studio, hors paquet) garde son en-tête Apache-2.0 d'origine ; le catalogue Chansonor reste une donnée tierce, hors MIT. |
| 14 | ✅ ~~Pas de CI~~ | `.github/workflows/ci.yml` ajouté le 31/12/2026 (§3.14). |
| 15 | 🐛 ~~Écritures Culture/Discovery jamais persistées~~ | **Corrigé le 30/12/2026** (§3.13). Leçon : **toute écriture doit utiliser `db.session(write=True)`** — à vérifier en revue de code et idéalement par un test/lint. |
| 16 | ✅ Lecture parallèle dans le blind test | **Exception conservée** (décision du 31/12/2026, §4 n° 6) ; conditions garanties par `test_blind_test_exception_does_not_touch_core_player_or_history`. |
| 17 | 📦 Bundle frontend | Découpé en Phase 3 : 471 ko et 238 ko, anglais à part (102 ko). Les vues Culture et Discovery ne sont pas chargées séparément. |
| 18 | ✍️ Éditeur de tags — cas limites | ✅ Fichier protégé → 403 et total conservé (31/12/2026). Reste : écriture non atomique (Mutagen écrit en place). |
| 19 | 🧪 Tests désalignés venus d'AI Studio | Les tests Culture/Discovery/Core avaient été écrits sans pouvoir être exécutés (pas de `.venv` dans le conteneur AI Studio) : **toujours exécuter `./scripts/run_tests.sh` sous Debian avant de considérer une fonctionnalité validée**. |
| 20 | 🧪 Charger l'application pour un essai | `create_app()` sans dossiers isolés vise les **vraies** données de l'utilisateur. Toujours définir `MUSICOTHEQUE_CONFIG_DIR`, `_DATA_DIR`, `_CACHE_DIR`, `_LOG_DIR` et `_BACKUPS_DIR`, comme `tests/conftest.py`. |
| 21 | 🔊 Port et sortie audio réels | Ne jamais utiliser le port 8765, la sortie audio ni le bus de session de l'utilisateur pendant les tests. |
| 22 | 🎵 Tests de son réel | Sensibles à la charge. Blanc maximal admis avec VLC porté à 0,2 s en Phase 3 : la variation existait déjà sur `main`. |

---

## 6. 🚧 Ce qu'il reste à faire

Liste complète, dans l'ordre conseillé. **Qui** : 👤 l'utilisateur, 🤖 Claude, ❓ une décision de l'utilisateur est nécessaire avant.

### Étape 1 — Faire passer la CI et fusionner

- [ ] ❓🤖 Ouvrir la demande de fusion `phase-3` → `main`. La CI ne se lance **pas** sur une branche seule : il faut cette demande, ou « Run workflow ».
- [ ] 🤖 Suivre la CI et corriger ce qui échoue. À surveiller, car jamais exécuté là-bas : `phone.spec.ts` (passe par l'adresse réseau de la machine) et `browser-output.spec.ts` (son décodé par la page).
- [ ] 🤖 Lancer une fois la tâche `audio` (« Run workflow » seulement) : VLC, mpv, FFplay. Jamais lancée depuis la Phase 2.
- [ ] ❓🤖 Fusionner quand tout est vert. Noter ensuite les numéros d'exécution ici et dans `docs/PHASE_3_FINAL_REPORT.md`, qui indique « CI non exécutée ».

### Étape 2 — Essayer l'accès depuis un vrai téléphone

Paquet d'essai déjà construit sur l'ordinateur de l'utilisateur : `dist-deb/musicotekor_1.0.3~test1_all.deb` (ignoré par Git ; contient la Phase 3 et le téléphone). Ce paquet précis n'a pas été rejoué dans les contrôles, qui portent sur le même code en version 1.0.2. Mise en route et dépannage : [`docs/PHONE_ACCESS.md`](docs/PHONE_ACCESS.md).

- [ ] 👤 Scanner le QR code avec l'appareil photo, puis associer.
- [ ] 👤 « Écouter ici » : le son sort du téléphone et s'arrête sur le PC.
- [ ] 👤 **Écran verrouillé** : la musique continue, et passe seule au morceau suivant. *Point le plus incertain.*
- [ ] 👤 Commandes sur l'écran verrouillé, casque Bluetooth, appel entrant.
- [ ] 👤 Télécommande seule : son sur le PC, commandes sur le téléphone.
- [ ] 👤 Fermer la page, puis perdre le Wi-Fi : le son revient sur le PC, en pause.
- [ ] 👤 Retirer le téléphone depuis les Paramètres : l'accès est coupé aussitôt.
- [ ] 👤 Un iPhone avec Safari, si possible. Le volume ne s'y règle qu'avec les boutons.
- [ ] 👤 Un VPN ou un pare-feu actif : vérifier que le réseau local reste joignable, port TCP 8766.
- [ ] 🤖 Corriger ce que ces essais révèlent, avec un test quand c'est possible.

### Étape 3 — Essayer les Phases 2 et 3 sur le vrai bureau

La v1.0.2 y a été validée le 01/01/2027. Restent les nouveautés :

- [ ] 👤 Mise à jour depuis la version installée : les migrations manquantes s'appliquent, avec une sauvegarde automatique. Vérifier favoris, playlists et historique.
- [ ] 👤 Égaliseur, enchaînement et fondu à l'oreille, sur une vraie carte son et avec PipeWire.
- [ ] 👤 Son dans le navigateur ; le panneau multimédia peut montrer deux lecteurs.
- [ ] 👤 MPRIS : ramener la fenêtre (`Raise`), liste des morceaux, touches multimédias. GNOME n'affiche pas `TrackList`.
- [ ] 👤 Anglais, thèmes et tailles dans la fenêtre de bureau.
- [ ] 👤 Autres environnements : KDE, Xfce, Wayland, GNOME avec AppIndicator.

### Étape 4 — Publier une nouvelle version

Procédure : [`docs/PACKAGING_DEBIAN.md`](docs/PACKAGING_DEBIAN.md) §7.

- [ ] ❓ Choisir le numéro. Proposition : **1.1.0**, car les ajouts sont nombreux. Il doit dépasser `1.0.3~test1` pour remplacer le paquet d'essai.
- [ ] 🤖 L'aligner à cinq endroits : `backend/__init__.py` (version et date), `frontend/package.json`, `package-lock.json`, `debian/changelog`, `CHANGELOG.md` (les trois sections « Non publié »). `tests/test_system_info.py` contrôle la concordance.
- [ ] 🤖 Mettre à jour le README (badge, commande d'installation) et `docs/INSTALLATION_DEBIAN.md`.
- [ ] ❓🤖 Publier le paquet **produit par la CI**, avec sa somme SHA-256, après accord.
- [ ] 👤 Tester « Vérifier les mises à jour » depuis l'ancienne version.

### Étape 5 — Défauts mineurs connus

- [ ] Messages affichés avant l'ouverture de la fenêtre, et refus d'un dossier ajouté par le menu : toujours en français (3F).
- [ ] Réglages lents à répondre (plus de 3 s) au démarrage : l'interface s'affiche en français (3F).
- [ ] Le type d'une radio récente s'affiche sous son nom technique.
- [ ] Deux fenêtres ouvertes ne se transmettent pas l'apparence choisie (3E).
- [ ] Pas d'étoiles dans la barre de lecture (3C).
- [ ] Un tag personnel déjà posé garde sa langue (3F).
- [ ] L'analyse fait une requête par fichier nouveau ou modifié (2D).
- [ ] Une recherche sans résultat parcourt toute la bibliothèque : 140 ms à 100 000 morceaux (2D).
- [ ] « love » ne trouve pas « glove » si un mot commence par « love » (2D).
- [ ] Les titres accentués sont classés après « Z » (2D).
- [ ] Une purge laisse les artistes et albums devenus vides (2A).
- [ ] Un nom de fichier contenant un saut de ligne ne peut pas être exporté en M3U : il est signalé (2A).
- [ ] Avec VLC, le fondu finit 1,4 s avant la fin du morceau, 2,2 s en Ogg Vorbis (2C).
- [ ] Statistiques sur 30 jours et pages d'historique un peu plus lentes qu'avant la Phase 3 (3D).
- [ ] Après un changement d'adresse de l'ordinateur, le téléphone doit être associé de nouveau.

### Étape 6 — Qualité et tests manquants

- [ ] Firefox ; lecteur d'écran Orca ; relecture de l'anglais par une personne anglophone.
- [ ] Quiz et radio par décennie **sans catalogue Culture** : pas de test dédié.
- [ ] Migration depuis une base **antérieure** à 1.0.2 : essayée à la main depuis la 1.0.1 (paquet et base de test), pas de test permanent sur une base d'époque.
- [ ] Enregistrement par la boîte de dialogue Qt (export de playlist) : pas de test automatique.
- [ ] Avertissement `StarletteDeprecationWarning` (`httpx` et `TestClient`) à chaque suite.
- [ ] `pyproject.toml`, `ruff`, `mypy`, `pre-commit`, et `eslint`/`prettier` pour l'interface.
- [ ] Bornes de versions : `websockets<16`, `pytest<9`, `pytest-asyncio<1`, `watchdog<7`, `httpx<1`.

### Étape 7 — Paquet et dépôt

- [ ] ❓ **Mainteneur réel** : `debian/control` et `debian/changelog` utilisent `maintainers@musicotekor.invalid`. Nom et adresse à fournir par l'utilisateur ; ils seront publics.
- [ ] `lintian` sur le paquet, puis dans la CI.
- [ ] Reproductibilité du paquet (`reprotest`).
- [ ] Une seule source pour le numéro de version, au lieu de cinq endroits.
- [ ] ❓ Dépôt APT, pour des mises à jour par le système.
- [ ] ❓ **Enveloppe Google AI Studio** à la racine (`package.json` « react-example », `index.html`, `src/`, `metadata.json`, `.env.example`) : la garder ou la supprimer. Si elle reste : `dev` sur `127.0.0.1` au lieu de `0.0.0.0`, retirer `@google/genai`, `express` et `dotenv`, corriger `metadata.json`, aligner Vite et TypeScript avec `Musicotheque/frontend`.

### Étape 8 — Idées, à cadrer avant toute Phase 4

Rien n'est décidé. L'utilisateur choisit et fournit un cadrage ; les règles du §1 et du §8.3 restent valables.

- **Téléphone** : chiffrement (HTTPS local, avec un certificat à accepter), qui permettrait aussi l'installation comme application ; créer ou modifier une playlist ; association conservée après un changement d'adresse. Écouter deux choses à la fois demanderait un second lecteur, contraire à la règle du lecteur unique.
- **Audio** : limiteur pour l'égaliseur ; calcul du ReplayGain, aujourd'hui seulement lu ; moteur Qt utilisable, qui demande une boucle d'évènements dédiée.
- **Playlists intelligentes** : plusieurs niveaux de groupes.
- **Éditeur de tags** : ❓ écriture atomique (copie temporaire puis remplacement) ; cela change l'identité et la date du fichier.
- **Sécurité** : jeton d'accès local, si l'API doit être protégée des autres programmes de l'ordinateur.
- **Interface** : autres langues, autres couleurs, chargement séparé de Culture et Discovery.
- **Écartés pour l'instant**, car contraires au fonctionnement hors ligne : Last.fm, Spotify, YouTube, radios Internet, synchronisation en ligne, télémétrie.

---

### 📚 Archives : listes d'origine

> Gardées pour l'historique (§6.0 à §6.9). Tout ce qui y restait ouvert est repris dans les étapes ci-dessus, **qui font foi**.

### 6.0 🧪 Mission de stabilisation — reprise

> Historique. Mission mise en pause le 30/12/2026 au soir. Objectifs et règles : §3.13. Ordre conseillé ci-dessous ; cocher au fur et à mesure.

**Avant tout**
- [x] `git pull --rebase` puis `./scripts/run_tests.sh` → **40 passed** (31/12) ; `npm ci && npm run build && npm test` → **5 passed**.

**Objectif 1 — Tags & documentation** (en grande partie fait)
- [x] Politique des tags définie et documentée (README §🏷️, CONTEXT contrainte 1).
- [x] Éditeur : n'envoie que les champs modifiés, affiche les changements, confirmation obligatoire.
- [x] Backend : fichier protégé en écriture → **403** clair (test avec `chmod 444`).
- [x] Backend : total de pistes/disques conservé (MP3, Vorbis, MP4) ; test de non-régression.
- [x] Test backend : seuls les champs fournis sont écrits, les autres tags restent intacts, SQLite cohérente après réindexation (`test_tag_policy.py`).
- [ ] (À décider) Écriture atomique : copie temporaire + `os.replace` — attention, cela change l'inode/la date ; à discuter avant de l'implémenter.
- [x] Harmoniser `Musicotheque/README.md` (accroche, encadré, sécurité, arborescence) et `Musicotheque/frontend/README.md` avec la politique des tags (vérifié par `grep` : plus aucune affirmation « ne modifie jamais » sans nuance).
- [ ] Mettre à jour §3.12 si des informations Core y sont devenues inexactes (pochettes/cache déjà corrigés au §5).

**Objectif 2 — Tests réels sous Debian** (backend fait, frontend partiel)
- [x] `install.sh --all` réel, suite pytest complète réelle : 31/31.
- [x] Échecs corrigés à la source (bug de persistance + tests désalignés), sans affaiblir d'assertion.
- [x] Tests de **persistance après redémarrage** (catalogue, liens, historique, playlist intelligente, radio, note) — détectent bien le bug (4 échecs sans le correctif).
- [ ] Tests frontend ciblés supplémentaires (fonctions pures de `services/*Api.ts`, formatage, états vides) ; éventuellement jsdom + Testing Library pour `TagEditorModal` et un écran vide Discovery.
- [ ] Corriger la dépréciation `StarletteDeprecationWarning` (httpx/TestClient) si une solution simple existe, sinon la documenter.
- [x] Rédiger **`docs/VALIDATION_DEBIAN.md`** : environnement (§3.13), commandes, résultats chiffrés, tests ignorés (aucun), problèmes et corrections, limites (moteurs audio réels et fenêtre Qt non testés automatiquement ; validation manuelle à faire et à consigner).
- [ ] Validation manuelle sur le bureau Debian : `./scripts/launch.sh` (fenêtre Qt), lecture réelle avec `vlc`, ajout d'un dossier de **test** (jamais la vraie bibliothèque pour des tests destructifs), import Culture, une radio, un jeu.

**Objectif 3 — CI GitHub Actions** (à faire)
- [x] Créer `.github/workflows/ci.yml` : déclencheurs `push` (main), `pull_request`, `workflow_dispatch` ; `permissions: contents: read`.
- [x] Job **backend** (ubuntu-latest, matrice Python 3.11 / 3.13) : `apt-get install ffmpeg`, `pip install -r Musicotheque/backend/requirements.txt` (cache pip), variable `MUSICOTHEQUE_AUDIO_ENGINE=null`, `pytest -v --junitxml=…`, artefact du rapport en cas d'échec.
- [x] Job **frontend** (Node 22, cache npm sur `Musicotheque/frontend/package-lock.json`) : `npm ci`, `npm run lint`, `npm test`, `npm run build` ; publier `dist` en artefact pour que le test backend du service statique s'exécute aussi (ou construire le frontend dans le job backend).
- [x] YAML vérifié, poussé, **exécution réelle observée** : run `53026648894` ✅ (frontend + backend 3.11 et 3.13, 40 passed chacun). Actions mises à jour vers les versions `node24` (v7/v8) ensuite.
- [x] Ajouter le badge CI au README.

**Objectif 4 — Raccordements Core ↔ Culture ↔ Discovery** (à faire)
- [x] **Culture → Core** : vérifier qu'une fiche chanson lance la lecture via `POST /api/player/play` (lecteur Core, `source` renseigné) et pas un second lecteur ; fichiers absents/déplacés ; mise à jour des liens après réindexation (`matches/run`) ; liens manuels préservés.
- [x] **Core → Culture** : piste sans correspondance Culture toujours lisible ; données éditoriales (Chansonor), métadonnées locales et données calculées clairement distinguées dans l'UI et l'API.
- [x] **Discovery → Core** : radios et playlists intelligentes ne renvoient que des pistes `present` ; lecture/file d'attente via le lecteur Core ; favoris réutilisés.
- [x] **Core → Discovery** : vérifier le hook de session d'écoute dans `AudioPlayer` (démarrage, fin réelle, suivant, interruption, répétition, source radio/playlist/Culture) ; **une mise en file d'attente ne compte pas comme une écoute** ; pas de doublons ; persistance après redémarrage.
- [x] **Blind test** : exception **conservée** sur décision de l'utilisateur (31/12/2026) ; documentée (§4 n° 6, commentaire dans `DiscoveryGamesView.tsx`) et protégée par un test (lecture, file, historique et compteurs inchangés).
- [~] **Culture ↔ Discovery** : radios par artiste/style et recommandations testées avec et sans catalogue (scénario D, `test_discovery_module.py`) ; quiz et radio par décennie sans catalogue encore à couvrir par un test dédié.
- [x] Scénarios A (depuis Culture), B (depuis Discovery), C (depuis la bibliothèque), D (données incomplètes : sans correspondance, sans pochette, playlist avec fichiers indisponibles, historique vide) → un test d'intégration par scénario dans `tests/test_cross_module_integration.py`.
- [x] Corriger uniquement les raccordements défectueux trouvés (source Culture), avec test de non-régression.

**Clôture**
- [x] Rapport final (tableau dans `docs/VALIDATION_DEBIAN.md` et dans la réponse de clôture), mise à jour de ce fichier, du README et du CHANGELOG, commit et push.

### 6.1 🧹 Nettoyage & hygiène (priorité haute)

- [x] Retirer `Musicotheque/.pytest_cache/` de l'index Git ; compléter le `.gitignore` racine (Python, `.venv`, caches) ; versionner `Musicotheque/data/` via `.gitkeep`.
- [x] Mettre à jour `Musicotheque/frontend/README.md` et `Musicotheque/desktop/README.md`.
- [x] Corriger `Musicotheque/README.md` (`sort_by`/`sort_dir`, `is_favorite`, raccourcis clavier réels) et enrichir la présentation (badges, icônes).
- [x] Corriger `test_mission2_integration.py` pour envoyer strictement `is_favorite`, `sort_by` et `sort_dir`.
- [ ] Décider du sort de l'enveloppe AI Studio (racine) ; si conservée : `dev` sur `127.0.0.1`, retirer `@google/genai`/`express`/`dotenv`, corriger `metadata.json`.
- [x] `LICENSE` : MIT (1.0.1, 31/12/2026).
- [ ] `pyproject.toml` (métadonnées, `ruff`, `mypy`), `pre-commit`, `eslint`/`prettier` côté frontend.
- [x] CI GitHub Actions (31/12/2026, §3.14).
- [ ] Corriger la dépréciation `httpx`/`TestClient`.
- [ ] Revoir les bornes supérieures de dépendances Python (`websockets<16`, `pytest<9`, `watchdog<7`, etc.) et aligner la version de Vite/TypeScript entre racine et `Musicotheque/frontend/package.json`.

### 6.2 🔧 Fonctionnalités manquantes (backend + interface)

- [x] 🧬 **Vue Doublons** (modes `metadata` / `probable` / `size` / `exact`, lecture seule dans `SettingsView.tsx`).
- [x] ⏸️ **`restore_queue`** : persisté (`player_queue_state`), restauré au démarrage sans lecture automatique.
- [x] ⌨️ **Raccourcis clavier globaux** : `Espace` lecture/pause, `←/→` piste préc./suiv., `Ctrl+←/→` ± 10 s, `↑/↓` volume, `M` muet (hors champs de saisie). — Phase 2
- [x] 📊 Vues « Les plus écoutés », statistiques avancées, historique d'écoute dédié, playlists intelligentes, radios locales, notes/tags d'ambiance & jeux (implémentés dans le module **Discovery**, migration `004`).
- [x] 💽 Reliaison d'emplacements / disques déplacés (`POST /api/locations/{id}/relink`) et bouton « Rescanner ce dossier » dans `SettingsView.tsx`.
- [x] 🧹 Purge **manuelle** des pistes `missing` depuis longtemps (jamais automatique). — Phase 2
- [x] 📤 Import / export de playlists **M3U/M3U8** (export dans un dossier choisi, jamais dans les dossiers musicaux sans accord). — Phase 2
- [x] 🎧 Lecture dans le navigateur, avec la file et l'historique de Core. — Phase 3G

### 6.3 🖼️ Pochettes & métadonnées

- [x] Cache de pochettes en XDG (`cover_cache.py`, stats & purge).
- [x] Prise en charge de `cover` / `folder` / `front` / `album` (`.jpg`/`.jpeg`/`.png`/`.webp`) du dossier de l'album (lecture seule, max 12 Mio).
- [x] Pochettes pour les artistes (dérivées des albums). — Phase 2
- [x] Paroles `.lrc` / tags de paroles en lecture seule. — Phase 2
- [x] ReplayGain (lecture des tags) et normalisation côté lecteur. — Phase 2

### 6.4 🖥️ Intégration desktop Debian

- [x] 🎛️ **MPRIS** (D-Bus) — Phase 1. `LoopStatus`/`Shuffle` en écriture — Phase 2. `Raise` et `TrackList` — Phase 3G.
- [x] 🔔 Zone de notification et option « réduire dans la zone de notification » — Phase 1.
- [x] 💬 Notifications au changement de piste — Phase 1.
- [x] 🖼️ Icône propre (`packaging/icons/`) — Phase 1.
- [x] 🔒 Instance unique (fenêtre et backend) — Phase 1.
- [ ] ✋ **Valider sur un vrai bureau** : zone de notification (KDE/Xfce, GNOME + AppIndicator), Wayland (mise au premier plan), touches multimédias physiques, panneau média GNOME, son réel.
- [x] ⏭️ Gapless / crossfade selon le moteur. — Phase 2

### 6.5 🔎 Performance & recherche

- [x] Recherche plein texte **SQLite FTS5** (titre, artiste, album, genre, fichier). — Phase 2
- [x] Virtualisation des longues listes dans `TrackTable` (bibliothèques > 50 000 pistes). — Phase 2
- [x] Tests de charge : base jusqu'à 100 000 morceaux synthétiques, scan de 3 000 fichiers, watcher avec 200 fichiers — Phase 2

### 6.6 🧪 Qualité

- [x] Tests frontend : Vitest, Testing Library et Playwright — Phase 2
- [x] Tests des moteurs réels, marqués `skip` s'ils sont absents. — Phase 2
- [x] Tests WebSocket (ordre et contenu des événements). — Phase 2
- [x] Tests de migration sur une base existante : base produite par la vraie 1.0.2 (migrations 006 et 007) — Phase 2. Les bases antérieures à 1.0.2 n'ont pas de test équivalent.
- [x] Accessibilité (navigation clavier, ARIA, contrastes des deux thèmes). — Phase 2

### 6.7 📦 Packaging & distribution

- [x] Paquet **`.deb`** — Phase 1 (`docs/PACKAGING_DEBIAN.md`).
- [x] Service **systemd utilisateur** facultatif — Phase 1.
- [x] inotify : **documenté** (procédure facultative), aucun fichier sysctl installé — choix de la Phase 1.
- [x] Documentation d'installation, de désinstallation et de dépannage (`docs/INSTALLATION_DEBIAN.md`…).
- [x] Licence **MIT** (`LICENSE`, `debian/copyright`) — 1.0.1.
- [ ] Un **mainteneur** réel (`debian/control`, `debian/changelog` utilisent `maintainers@musicotekor.invalid`).
- [ ] `lintian` sur le paquet ; mesurer la reproductibilité (`reprotest`).
- [x] Publication manuelle documentée (`docs/PACKAGING_DEBIAN.md` §7) : releases **v1.0.0** et **v1.0.1** publiées le 31/12/2026 avec le `.deb` de la CI et sa somme SHA-256.
- [ ] Gestion de version unique (backend + frontend) et tags Git (`v1.0.0`…).

### 6.8 ✨ Idées pour plus tard

Faits en Phase 3 : égaliseur · listes intelligentes (règles) · notes/étoiles · statistiques d'écoute avancées · interface en anglais · thèmes. Non faits : radios/flux · Last.fm (opt-in, contraire au « hors ligne » par défaut) · jeton d'accès local si l'API doit être protégée des autres processus.

### 6.9 🧭 Musicotekor Discovery — état & limites restantes

- **Implémenté** : migration `004_discovery.py` (7 tables : `listening_history`, `smart_playlists`, `track_discovery_prefs`, `radio_sessions`, `discovery_cache`, `game_sessions`, `discovery_goals`), package `backend/discovery/`, routes REST `/api/discovery/*`, hook de session d'écoute dans `AudioPlayer` + champ `source` sur `POST /api/player/play`, 7 vues UI sous `frontend/src/views/discovery/`, entrée `Discovery` dans la barre latérale, tests dans `tests/test_discovery_module.py`.
- **Limites connues / hors périmètre volontaire** :
  - Recommandations purement déterministes et locales (aucune IA/service cloud externe, pour préserver le fonctionnement 100 % hors ligne).
  - La suite `pytest` n'a pas pu être exécutée dans le conteneur AI Studio (`Musicotheque/.venv` / `pip` absents) : à exécuter sous Debian via `./Musicotheque/scripts/run_tests.sh`.
  - Le blind test lit des extraits locaux via `<audio>` et `/api/library/tracks/{id}/stream` (sans découpage audio côté serveur ni copie temporaire de fichier).

---

## 7. ▶️ Reprendre le travail rapidement

**1. Récupérer la branche**

```bash
git switch phase-3 && git pull --rebase
```

**2. Vérifier que tout marche** (depuis `Musicotheque/`)

```bash
./scripts/install.sh --all
./scripts/run_tests.sh                                   # attendu : 336 réussis, audio réel lancé à part
cd frontend && npm ci && npm run build && npm test       # attendu : 104 réussis
```

```bash
npm run test:e2e                                         # depuis Musicotheque/frontend : 64 (28 parcours, 36 accessibilité)
./scripts/run_audio_tests.sh                             # depuis Musicotheque, machine au calme : 37
```

**3. Construire et contrôler le paquet** (depuis la racine)

```bash
packaging/docker-build.sh --worktree                     # bibliothèques de Debian 13 : 334 réussis, 3 ignorés
packaging/tests/inspect-deb.sh dist-deb/musicotekor_1.0.2_all.deb
```

Un paquet d'essai avec un autre numéro : `MUSICOTEKOR_TEST_VERSION=1.0.3~test2 packaging/docker-build.sh --worktree`. Il est construit **sans** la suite de tests : construire d'abord le paquet normal.

**4. Lancer** : `./scripts/launch.sh` (fenêtre) ou `./scripts/launch.sh --browser`. Une seule instance à la fois utilise la base : fermer d'abord l'application installée.

**Prochaine action : §6, étape 1** (demande de fusion et CI), en parallèle de l'étape 2 (essais sur le téléphone, par l'utilisateur).

**Habitudes de travail** : répondre en français ; ne pas pousser, fusionner ni publier sans demande ; aucun test déclaré réussi sans avoir été exécuté ; ne jamais modifier une migration existante ; tout texte visible a son équivalent anglais ; toujours passer la suite sur les bibliothèques de Debian 13 avant de conclure.

---

## 8. ✅ Phase 3 — terminée, non publiée

État au 02/01/2027 : [rapport final](docs/PHASE_3_FINAL_REPORT.md), résumé et points à savoir en §3.17, suite en §6. Le cadrage ci-dessous reste utile pour ses **règles**, toujours valables.

### 8.3 Prompt maître (texte intégral de l'utilisateur)

> Texte inchangé ; seul le niveau des titres est décalé pour s'insérer ici. Les numéros de section ci-dessous sont ceux du prompt.

### MUSICOTEKOR — PHASE 3
### PROMPT MAÎTRE CLAUDE : PERSONNALISATION, EXPÉRIENCE D'ÉCOUTE ET MATURITÉ FONCTIONNELLE

**Dépôt GitHub :** https://github.com/pnoualhier/Musicotekor

**Objectif :** faire évoluer Musicotekor vers une application musicale locale plus personnalisable, plus agréable à utiliser et plus complète, en capitalisant sur les fonctionnalités Core, Culture, Discovery et sur les améliorations des Phases 1 et 2.

Tu dois intervenir sur le projet existant, sans reconstruire l'application.

Cette Phase 3 doit apporter des améliorations fonctionnelles cohérentes et réellement opérationnelles, et non simplement ajouter des boutons ou des écrans.

---

### 1. CONTEXTE DU PROJET

Musicotekor est une application de gestion et de lecture de musique locale, destinée principalement à Debian Linux.

Le projet comprend déjà :

- un backend Python/FastAPI ;
- une base SQLite avec migrations ;
- une interface React/TypeScript ;
- une application desktop PySide6/Qt WebEngine ;
- un mode navigateur ;
- un moteur audio avec plusieurs moteurs possibles ;
- une bibliothèque musicale indexée localement ;
- un système de playlists M3U/M3U8 ;
- un lecteur avec file d'attente ;
- les modules Core, Culture et Discovery ;
- les recommandations et playlists intelligentes ;
- les statistiques et historiques d'écoute ;
- la recherche SQLite FTS5 ;
- la virtualisation des grandes listes ;
- les paroles locales et ReplayGain ;
- le gapless et le crossfade selon le moteur ;
- une intégration MPRIS ;
- un paquet Debian.

Les détails techniques doivent être vérifiés directement dans le dépôt.

Documents de référence :

- `CONTEXT.md`
- `README.md`
- `docs/PHASE_1_DEBIAN_PACKAGING_REPORT.md`
- `docs/PHASE_2_FINAL_REPORT.md`
- les rapports individuels des sous-phases 2A à 2E.

**Le code actuel est la référence. Ne te fie pas uniquement aux anciennes documentations.**

#### Philosophie non négociable

Musicotekor doit rester :

- local et hors ligne pour ses fonctions essentielles ;
- sans compte obligatoire ;
- sans dépendance cloud ;
- respectueux des fichiers musicaux ;
- simple à comprendre ;
- performant avec de grandes bibliothèques ;
- compatible avec Debian ;
- cohérent entre desktop et navigateur.

---

### 2. RÈGLES ABSOLUES

#### 2.1 Préservation des fichiers musicaux

Ne jamais déplacer, copier, renommer ou supprimer automatiquement les fichiers musicaux.

Les nouvelles fonctionnalités doivent travailler sur les données de SQLite, les préférences et les caches XDG.

Ne jamais modifier automatiquement les tags.

L'unique mécanisme autorisé d'écriture des métadonnées reste l'éditeur de tags existant, avec confirmation explicite de l'utilisateur.

#### 2.2 Préservation SQLite

Toute nouvelle fonctionnalité doit respecter le système de migrations existant.

Ne jamais réinitialiser la base.

Ne jamais perdre :

- les bibliothèques ;
- les playlists ;
- les historiques ;
- les statistiques ;
- les préférences ;
- les données Culture ;
- les données Discovery ;
- les correspondances entre les pistes et les contenus éditoriaux.

Toute migration structurelle doit être versionnée, sauvegardée et testée sur une base existante.

#### 2.3 Architecture

Ne pas remplacer les composants existants.

Ne pas introduire PostgreSQL, un serveur distant ou une dépendance cloud.

Ne pas créer un second lecteur audio.

Ne pas dupliquer les mécanismes de file d'attente, de lecture, de statistiques ou de gestion des playlists.

Ne pas refondre l'interface sans justification.

#### 2.4 Qualité

Une fonctionnalité n'est terminée que si :

- le backend fonctionne ;
- l'interface est raccordée ;
- les données sont persistées ;
- les erreurs sont gérées ;
- les tests existent ;
- les tests ont été exécutés ;
- la documentation est à jour.

---

### 3. AUDIT INITIAL OBLIGATOIRE

Avant tout développement :

1. examiner le dépôt ;
2. vérifier la branche et le dernier commit ;
3. lire `CONTEXT.md` ;
4. lire le rapport Phase 2 ;
5. examiner les modules Core, Culture et Discovery ;
6. examiner les paramètres existants ;
7. examiner les migrations SQLite ;
8. examiner les moteurs audio ;
9. examiner l'intégration MPRIS ;
10. examiner le mode navigateur et l'API `/stream` ;
11. examiner les tests et la CI.

Créer :

`docs/PHASE_3_INITIAL_AUDIT.md`

Ce rapport doit identifier :

- ce qui est déjà opérationnel ;
- ce qui est partiellement implémenté ;
- ce qui manque ;
- les éventuelles régressions ;
- les limitations techniques ;
- les dépendances nécessaires ;
- les risques de modification.

Ne pas réimplémenter les fonctionnalités déjà fonctionnelles.

Les points restants de la Phase 2 doivent être vérifiés. Corriger uniquement ceux qui constituent encore un défaut réel et qui entrent dans le périmètre de cette phase.

---

### 4. PHASE 3A — ÉGALISEUR ET PERSONNALISATION AUDIO

#### 4.1 Égaliseur audio

Ajouter un égaliseur audio intégré au lecteur existant.

Objectif : permettre à l'utilisateur de personnaliser le rendu sonore de sa bibliothèque.

Étudier d'abord les capacités réelles des moteurs audio disponibles.

Ne pas créer un moteur audio parallèle.

Prévoir :

- activation/désactivation de l'égaliseur ;
- réglage de plusieurs bandes de fréquences ;
- affichage visuel des réglages ;
- réinitialisation ;
- sauvegarde des paramètres ;
- application immédiate des réglages lorsque le moteur le permet.

Prévoir une interface graphique claire, accessible depuis le lecteur ou les paramètres audio.

Les fréquences pourront être définies selon les capacités du moteur choisi. Une configuration classique à 10 bandes peut être envisagée si elle est réellement supportée.

#### 4.2 Préréglages

Proposer des préréglages :

- Neutre ;
- Basses renforcées ;
- Aigus renforcés ;
- Voix ;
- Classique ;
- Jazz ;
- Rock ;
- Pop.

Ces préréglages doivent être des profils locaux enregistrés dans l'application.

L'utilisateur doit pouvoir :

- sélectionner un profil ;
- le modifier ;
- enregistrer un profil personnel ;
- supprimer un profil personnel ;
- revenir au profil neutre.

Ne pas présenter des préréglages comme opérationnels sur un moteur qui ne les applique pas réellement.

#### 4.3 Compatibilité audio

Vérifier la compatibilité avec :

- VLC ;
- mpv ;
- FFplay ;
- Qt ;
- les autres moteurs réellement présents.

Si un moteur ne prend pas en charge l'égaliseur, afficher clairement cette limitation.

Éviter les différences de volume brut lors de l'activation ou de la désactivation de l'égaliseur.

Vérifier la compatibilité avec ReplayGain et le crossfade.

#### 4.4 Tests

Tester :

- activation ;
- désactivation ;
- changement de fréquence ;
- sauvegarde ;
- restauration ;
- préréglages ;
- changement de moteur ;
- interaction avec ReplayGain ;
- interaction avec le crossfade ;
- moteur sans prise en charge de l'égaliseur.

---

### 5. PHASE 3B — ENRICHISSEMENT DES PLAYLISTS INTELLIGENTES

Le module Discovery possède déjà des playlists intelligentes.

Il faut maintenant améliorer leur souplesse et leur pertinence sans créer un système indépendant.

#### 5.1 Constructeur de règles

Créer une interface permettant de définir des critères de sélection.

Critères possibles :

- artiste ;
- album ;
- genre ;
- année ;
- durée ;
- nombre d'écoutes ;
- date de dernière écoute ;
- favori ;
- note personnelle ;
- disponibilité du fichier ;
- présence de paroles ;
- présence d'une pochette ;
- ReplayGain disponible ;
- ambiance ou tags personnels ;
- source Culture ou Discovery lorsque pertinent.

Prévoir des opérateurs adaptés :

- égal à ;
- différent de ;
- contient ;
- commence par ;
- supérieur à ;
- inférieur à ;
- entre deux valeurs ;
- est présent ;
- est absent.

#### 5.2 Combinaison des règles

Permettre :

- plusieurs règles ;
- combinaison ET ;
- combinaison OU ;
- groupes de règles si cela reste simple à utiliser.

Éviter de construire une interface de requêtes trop complexe.

La priorité est la compréhension par l'utilisateur.

#### 5.3 Ordre et limites

Permettre de définir :

- ordre alphabétique ;
- ordre chronologique ;
- date d'ajout ;
- date de dernière écoute ;
- nombre d'écoutes ;
- durée ;
- ordre aléatoire.

Permettre de limiter le nombre de pistes retournées.

#### 5.4 Actualisation

Les playlists intelligentes doivent être calculées à partir des données réelles.

Prévoir une actualisation cohérente :

- lors de l'ouverture ;
- après une modification importante de la bibliothèque ;
- après un changement de règle ;
- après une écoute lorsque les critères dépendent des statistiques.

Éviter les recalculs inutiles.

Les pistes manquantes doivent être traitées selon les règles existantes du module Discovery.

#### 5.5 Tests

Tester les règles seules, les combinaisons ET/OU, les filtres, les tris, les limites, les mises à jour et la persistance après redémarrage.

---

### 6. PHASE 3C — NOTES, ÉTOILES ET ANNOTATIONS PERSONNELLES

Ajouter une couche de personnalisation personnelle à la bibliothèque.

Ces informations doivent rester indépendantes des tags des fichiers audio.

#### 6.1 Notation des pistes

Permettre de noter une piste de 1 à 5 étoiles.

Prévoir :

- attribution ;
- modification ;
- suppression de la note ;
- affichage dans TrackTable ;
- affichage dans les détails d'une piste ;
- tri par note ;
- filtre par note.

#### 6.2 Annotations personnelles

Permettre d'ajouter une note textuelle à une piste.

Exemples :

- souvenir associé ;
- commentaire personnel ;
- version préférée ;
- remarque sur l'enregistrement ;
- information à retenir.

Prévoir une longueur maximale raisonnable.

Les notes doivent être persistantes et modifiables.

#### 6.3 Tags personnels et ambiances

Vérifier ce qui existe déjà dans Discovery avant toute évolution.

Enrichir le système existant si nécessaire.

Permettre de gérer des tags personnels tels que :

- calme ;
- énergique ;
- nostalgique ;
- soirée ;
- travail ;
- détente ;
- voyage.

Les tags personnels doivent être distincts du genre musical et des tags contenus dans les fichiers.

#### 6.4 Intégration

Les notes, étoiles et tags personnels doivent pouvoir être utilisés dans :

- TrackTable ;
- les filtres ;
- les playlists intelligentes ;
- les recommandations locales ;
- les statistiques.

Éviter la duplication des données entre Core et Discovery.

#### 6.5 Tests

Tester la création, la modification, la suppression, la persistance, les filtres, les tris et l'utilisation des notes dans les playlists intelligentes.

---

### 7. PHASE 3D — STATISTIQUES D'ÉCOUTE AVANCÉES

Le module Discovery dispose déjà d'un historique et de statistiques.

L'objectif est de rendre ces informations plus utiles et plus lisibles.

#### 7.1 Tableau de bord personnel

Enrichir le tableau de bord avec des indicateurs calculés à partir des vraies données :

- temps total d'écoute ;
- nombre de pistes écoutées ;
- artistes les plus écoutés ;
- albums les plus écoutés ;
- genres dominants ;
- évolution des écoutes ;
- nombre de nouvelles découvertes ;
- pistes les plus réécoutées.

Ne pas afficher de statistiques fictives lorsque la bibliothèque est vide.

#### 7.2 Périodes

Permettre d'afficher les statistiques par :

- jour ;
- semaine ;
- mois ;
- année ;
- période personnalisée.

Les calculs doivent être cohérents avec les dates et les sessions d'écoute réellement enregistrées.

#### 7.3 Historique

Améliorer la consultation de l'historique :

- recherche ;
- filtres ;
- tri ;
- pagination ou virtualisation ;
- accès à la piste ;
- relance de lecture.

Respecter les règles existantes de comptabilisation des écoutes.

Une mise en file d'attente ne doit jamais compter comme une écoute.

Une seule lecture ne doit pas être comptabilisée deux fois, notamment avec le gapless et le crossfade.

#### 7.4 Graphiques

Créer des visualisations lisibles et sobres.

Éviter les graphiques décoratifs sans information utile.

Prévoir des états vides et des explications.

Ne pas ajouter de dépendance graphique importante si les composants existants suffisent.

#### 7.5 Export des statistiques

Étudier la possibilité d'exporter les statistiques en CSV ou JSON.

L'export doit être déclenché explicitement.

Ne pas envoyer les données vers un service externe.

#### 7.6 Tests

Vérifier les calculs, les périodes, les filtres, les exports, les données vides et la cohérence avec l'historique.

---

### 8. PHASE 3E — THÈMES ET PERSONNALISATION DE L'INTERFACE

#### 8.1 Thèmes

L'application possède déjà un thème clair et un thème sombre.

Enrichir ce système sans dupliquer la gestion du thème.

Étudier la possibilité d'ajouter :

- thème sombre ;
- thème clair ;
- thème système ;
- variantes de couleurs discrètes.

#### 8.2 Préférences visuelles

Prévoir éventuellement :

- densité d'affichage ;
- taille des éléments ;
- affichage des pochettes ;
- informations visibles dans TrackTable ;
- colonnes configurables ;
- taille des vignettes ;
- disposition de certaines vues.

Les préférences doivent être persistantes.

#### 8.3 Cohérence visuelle

Conserver :

- une hiérarchie claire ;
- des boutons cohérents ;
- des menus compréhensibles ;
- des contrastes suffisants ;
- une navigation prévisible.

Ne pas multiplier les menus et les réglages au point de rendre l'application difficile à utiliser.

Prévoir des valeurs par défaut raisonnables.

#### 8.4 Tests

Tester les thèmes, la persistance, les contrastes, la navigation et les différents affichages.

---

### 9. PHASE 3F — INTERNATIONALISATION FRANÇAIS / ANGLAIS

Préparer Musicotekor à une interface bilingue.

Le français reste la langue par défaut.

#### 9.1 Architecture i18n

Mettre en place une solution d'internationalisation adaptée au frontend existant.

Éviter de disperser les textes dans des conditions manuelles.

Prévoir des fichiers de traduction structurés.

#### 9.2 Périmètre

Traduire :

- navigation ;
- lecteur ;
- bibliothèque ;
- playlists ;
- paramètres ;
- Discovery ;
- Culture ;
- messages d'erreur ;
- dialogues ;
- notifications ;
- états vides ;
- aides et infobulles.

Les données éditoriales françaises du catalogue Chansonor ne doivent pas être artificiellement traduites.

Distinguer les textes de l'interface des contenus éditoriaux.

#### 9.3 Choix de langue

Prévoir :

- français ;
- anglais ;
- langue système si une détection fiable est possible.

L'utilisateur doit pouvoir choisir sa langue dans les paramètres.

Le choix doit être conservé après redémarrage.

Ne pas modifier les noms d'artistes, d'albums ou de morceaux.

#### 9.4 Tests

Vérifier la présence des traductions, l'absence de clés manquantes, les changements de langue et les textes longs.

---

### 10. PHASE 3G — LECTURE DANS LE NAVIGATEUR ET COMPLÉMENTS MPRIS

Cette sous-phase doit traiter les possibilités encore identifiées dans le contexte du projet.

#### 10.1 Lecture dans le navigateur

Examiner l'API `/stream` et son utilisation actuelle, notamment par le blind test.

Étudier une véritable lecture de la bibliothèque dans le mode navigateur.

Objectif :

- permettre la lecture locale depuis le navigateur ;
- utiliser les fichiers indexés ;
- conserver la file d'attente Core ;
- conserver l'historique ;
- conserver les statistiques ;
- gérer les contrôles de lecture ;
- respecter les permissions et les emplacements autorisés.

Ne pas créer un second système de lecture qui diverge de Core.

Le navigateur doit utiliser le mécanisme existant lorsqu'il est adapté.

Gérer les en-têtes HTTP Range et les changements de piste.

Prendre en compte les limites de lecture et de contrôle du navigateur.

Le blind test doit conserver son exception actuelle : sa lecture d'extraits ne doit pas modifier la file d'attente, l'historique ou les compteurs du lecteur Core.

#### 10.2 MPRIS : compléments

Examiner l'implémentation actuelle avant toute modification.

Étudier notamment :

- `Raise` ;
- `TrackList` ;
- cohérence de `Metadata` ;
- synchronisation de la position ;
- synchronisation du volume ;
- comportement des commandes externes.

Les commandes doivent continuer à agir sur le lecteur Core.

Pour `Raise`, réutiliser le mécanisme d'instance unique existant afin de restaurer la fenêtre.

Pour `TrackList`, ne pas exposer une file d'attente incohérente ou une copie indépendante.

Si une fonctionnalité n'est pas supportée de manière fiable par les clients MPRIS ciblés, documenter la limitation.

#### 10.3 Tests

Tester :

- lecture navigateur ;
- pause ;
- reprise ;
- changement de piste ;
- seek ;
- volume ;
- historique ;
- WebSocket ;
- blind test ;
- commandes MPRIS ;
- restauration de la fenêtre ;
- synchronisation entre les interfaces.

---

### 11. HORS PÉRIMÈTRE OBLIGATOIRE

Ne pas intégrer automatiquement :

- Last.fm ;
- Spotify ;
- YouTube ;
- services de streaming commerciaux ;
- synchronisation cloud ;
- comptes utilisateurs distants ;
- télémétrie ;
- recommandations reposant sur des API externes.

Ces fonctionnalités pourraient faire l'objet d'une réflexion séparée.

Si une intégration externe est un jour proposée, elle devra être facultative, désactivée par défaut, clairement documentée et ne jamais être nécessaire au fonctionnement normal de Musicotekor.

Les radios Internet ne doivent pas devenir une dépendance de cette Phase 3.

---

### 12. INTÉGRATION ENTRE LES MODULES

Chaque nouvelle fonctionnalité doit être raccordée aux modules existants.

#### Core

Core reste la source de vérité pour :

- les pistes ;
- la bibliothèque ;
- le lecteur ;
- la file d'attente ;
- les métadonnées locales ;
- la disponibilité des fichiers.

#### Discovery

Discovery doit gérer ou exploiter :

- les préférences personnelles ;
- les notes ;
- les étoiles ;
- les playlists intelligentes ;
- les statistiques ;
- les recommandations locales.

Ne pas dupliquer les tables et les services existants.

#### Culture

Les données éditoriales Culture doivent rester distinctes des préférences personnelles.

Une note personnelle ne doit pas modifier une donnée du catalogue Chansonor.

Une pochette personnalisée ne doit pas écraser une illustration éditoriale.

#### Desktop et navigateur

Les deux modes doivent partager les mêmes données et les mêmes règles de gestion.

Les fonctionnalités qui dépendent d'une capacité native du bureau doivent être identifiées comme telles.

---

### 13. PERFORMANCE ET SÉCURITÉ

Toutes les nouvelles fonctionnalités doivent respecter les performances obtenues en Phase 2.

Ne pas dégrader la recherche FTS5.

Ne pas supprimer la virtualisation des listes.

Éviter les recalculs permanents des statistiques.

Éviter de charger toute la bibliothèque pour afficher un tableau de bord.

Éviter les requêtes SQL répétitives.

Les calculs lourds doivent être effectués hors du thread principal.

Les paramètres et annotations doivent être validés côté backend.

Les exports doivent être réalisés vers des destinations choisies par l'utilisateur.

Aucune nouvelle fonctionnalité ne doit introduire une écriture involontaire dans les fichiers musicaux.

---

### 14. TESTS ET CI

Compléter les tests existants.

#### Backend

Tester :

- égaliseur et paramètres audio ;
- préférences ;
- notes ;
- étoiles ;
- annotations ;
- playlists intelligentes ;
- statistiques ;
- exports ;
- API navigateur ;
- MPRIS ;
- migrations.

#### Frontend

Tester :

- composants d'égaliseur ;
- préréglages ;
- constructeur de playlists ;
- notes et étoiles ;
- tableau de bord ;
- graphiques ;
- thèmes ;
- changement de langue ;
- lecteur navigateur ;
- navigation clavier.

#### End-to-end

Ajouter des parcours Playwright cohérents :

1. noter une piste ;
2. créer une playlist intelligente ;
3. modifier une règle ;
4. consulter les statistiques ;
5. changer de thème ;
6. changer de langue ;
7. lancer une lecture dans le navigateur ;
8. contrôler le lecteur ;
9. vérifier la persistance après rechargement.

#### Audio réel

Tester les fonctionnalités audio sur les moteurs réellement disponibles.

Ne pas déclarer un égaliseur ou un effet opérationnel sur la base d'un test simulé uniquement.

Distinguer les tests unitaires, simulés et les essais audio réels.

#### Accessibilité

Vérifier :

- navigation clavier ;
- focus ;
- libellés ARIA ;
- contrastes ;
- contrôles de l'égaliseur ;
- étoiles accessibles ;
- graphiques compréhensibles ;
- formulaires ;
- dialogues.

Si un test avec Orca est possible, le réaliser et documenter le résultat. Sinon, signaler explicitement qu'il n'a pas été exécuté.

---

### 15. DOCUMENTATION À PRODUIRE

Créer ou actualiser les documents suivants :

```text
docs/
├── PHASE_3_INITIAL_AUDIT.md
├── PHASE_3A_AUDIO_EQUALIZER.md
├── PHASE_3B_SMART_PLAYLISTS.md
├── PHASE_3C_PERSONAL_RATINGS.md
├── PHASE_3D_LISTENING_STATISTICS.md
├── PHASE_3E_INTERFACE_CUSTOMIZATION.md
├── PHASE_3F_INTERNATIONALIZATION.md
├── PHASE_3G_BROWSER_MPRIS.md
└── PHASE_3_FINAL_REPORT.md
```

Ne pas créer de doublons si les documents équivalents existent déjà.

Mettre à jour :

- `CONTEXT.md` ;
- `README.md` ;
- `CHANGELOG.md` ;
- documentation technique concernée ;
- documentation d'installation si nécessaire.

---

### 16. ORGANISATION DU TRAVAIL

Respecter l'ordre suivant :

| Ordre | Sous-phase | Objectif |
|---|---|---|
| 1 | 3A | Égaliseur et personnalisation audio |
| 2 | 3B | Playlists intelligentes avancées |
| 3 | 3C | Notes, étoiles et annotations |
| 4 | 3D | Statistiques d'écoute avancées |
| 5 | 3E | Thèmes et personnalisation |
| 6 | 3F | Interface français / anglais |
| 7 | 3G | Lecture navigateur et MPRIS |

Pour chaque sous-phase :

1. auditer ;
2. identifier les éléments manquants ;
3. concevoir la solution ;
4. implémenter ;
5. tester ;
6. corriger ;
7. documenter ;
8. vérifier les non-régressions.

Ne pas développer toutes les fonctionnalités en parallèle.

Si une sous-phase dépend d'une autre, respecter cette dépendance.

Si une fonctionnalité est trop complexe pour être réalisée correctement, ne pas la simuler : documenter le problème et proposer une solution réaliste.

---

### 17. RAPPORT FINAL OBLIGATOIRE

Produire :

`docs/PHASE_3_FINAL_REPORT.md`

Ce rapport doit comporter :

#### A. État initial

- architecture constatée ;
- fonctionnalités déjà présentes ;
- fonctionnalités manquantes ;
- limitations identifiées.

#### B. Modifications réalisées

- fichiers créés ;
- fichiers modifiés ;
- API ;
- services ;
- composants frontend ;
- migrations ;
- dépendances.

#### C. Résultats par sous-phase

Pour chacune des phases 3A à 3G :

- fonctionnalités réalisées ;
- fonctionnalités déjà existantes réutilisées ;
- tests exécutés ;
- résultats ;
- limitations ;
- état de validation.

#### D. Performances

Présenter les mesures réelles lorsqu'elles sont pertinentes.

Comparer les résultats avant et après lorsque cela est possible.

#### E. Qualité

Indiquer :

- tests backend ;
- tests frontend ;
- tests Playwright ;
- tests audio réels ;
- tests MPRIS ;
- tests de migration ;
- tests d'accessibilité ;
- résultats CI.

#### F. Préservation des données

Confirmer les vérifications relatives à :

- fichiers musicaux ;
- SQLite ;
- playlists ;
- historiques ;
- statistiques ;
- Culture ;
- Discovery ;
- annotations personnelles.

#### G. Problèmes restants

Lister uniquement les problèmes réellement constatés.

Distinguer :

- bloquants ;
- importants ;
- mineurs ;
- améliorations facultatives.

#### H. Validation

Utiliser les statuts :

- TERMINÉE ET VALIDÉE ;
- IMPLÉMENTÉE MAIS NON VALIDÉE ;
- PARTIELLEMENT IMPLÉMENTÉE ;
- NON IMPLÉMENTÉE.

Ne jamais déclarer une sous-phase validée si ses critères essentiels n'ont pas été vérifiés.

---

### 18. INSTRUCTION FINALE

Travaille directement sur le dépôt existant.

Commence par l'audit complet.

Respecte l'ordre des sous-phases.

Préserve toutes les fonctionnalités déjà opérationnelles.

Ne réécris pas les modules Core, Culture ou Discovery.

Ne modifie pas les fichiers musicaux.

Ne réinitialise jamais la base de données.

Ne rends aucune fonctionnalité dépendante d'Internet.

Ne passe pas à une Phase 4.

**La priorité est de faire de Musicotekor une application musicale personnelle complète, agréable, fiable et durable, sans sacrifier sa philosophie locale et la sécurité des données de l'utilisateur.**

À la fin, fournis un rapport factuel et précis, accompagné des résultats de tests réellement obtenus.
