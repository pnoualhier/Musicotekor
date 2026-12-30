<div align="center">

# 🎵 Musicotekor — Musicothèque

**Bibliothèque et lecteur musical local, hors ligne, pour Debian Linux — strictement en lecture seule sur vos fichiers audio.**

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-WAL-003B57?logo=sqlite&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?logo=typescript&logoColor=white)
![Tailwind](https://img.shields.io/badge/Tailwind-4-06B6D4?logo=tailwindcss&logoColor=white)
![Qt](https://img.shields.io/badge/PySide6-Qt%20WebEngine-41CD52?logo=qt&logoColor=white)
![Debian](https://img.shields.io/badge/Debian-Linux-A81D33?logo=debian&logoColor=white)
![Tests](https://img.shields.io/badge/tests-16%20passed-brightgreen?logo=pytest&logoColor=white)
![Offline](https://img.shields.io/badge/mode-100%25%20hors%20ligne-2E7D32)
![ReadOnly](https://img.shields.io/badge/fichiers%20audio-lecture%20seule-455A64)
![Version](https://img.shields.io/badge/version-1.0.0-blue)

</div>

---

## 📖 Sommaire

- [✨ Présentation](#-présentation)
- [🚦 État d'avancement](#-état-davancement)
- [🖼️ Interface](#️-interface)
- [🗂️ Structure du dépôt](#️-structure-du-dépôt)
- [🧰 Stack technique](#-stack-technique)
- [⚙️ Installation (Debian)](#️-installation-debian)
- [▶️ Lancement](#️-lancement)
- [🔌 API REST & WebSocket](#-api-rest--websocket)
- [🔊 Moteurs audio](#-moteurs-audio)
- [📁 Données & sauvegarde (XDG)](#-données--sauvegarde-xdg)
- [🔒 Sécurité](#-sécurité)
- [🧪 Tests](#-tests)
- [🩺 Dépannage](#-dépannage)
- [🗺️ Feuille de route](#️-feuille-de-route)
- [📚 Documentation](#-documentation)

---

## ✨ Présentation

**Musicothèque** indexe et lit votre collection musicale locale (disques internes, externes, montages) **sans jamais** déplacer, copier, renommer ni modifier un fichier audio — tags et pochettes compris. Aucune connexion Internet n'est utilisée.

| | Fonctionnalité |
|---|---|
| 🔍 | **Scan récursif** sécurisé, annulable, sans suivi des liens symboliques |
| 🗃️ | **Indexation incrémentale** persistante (SQLite WAL) + reconstruction complète |
| 🏷️ | **Métadonnées** et **pochettes intégrées** lues en lecture seule (Mutagen) |
| 👀 | **Surveillance temps réel** (watchdog/inotify) : ajouts, modifications, déplacements, suppressions |
| 💽 | **Disques externes** : déconnexion / reconnexion détectées, pistes marquées « manquantes » sans être supprimées |
| ❤️ | **Favoris** persistés en base |
| 🧬 | **Doublons** par métadonnées ou empreinte SHA-256 exacte (API) |
| ▶️ | **Lecteur** permanent : file d'attente, aléatoire, répétition, seek, volume/muet |
| 🎚️ | **Moteurs audio** interchangeables : VLC, Qt Multimedia, mpv, ffplay, null |
| 📜 | **Playlists** : création, renommage, suppression, ajout/retrait, réorganisation |
| 🔎 | **Recherche globale** instantanée `Ctrl+K` (morceaux, artistes, albums, genres, fichiers) |
| 🌗 | **Thèmes** sombre / clair persistants |
| 🖥️ | **Application desktop** PySide6 + Qt WebEngine, avec repli automatique vers le navigateur |
| 📡 | **WebSocket** : progression des scans, watcher, état du lecteur, notifications |
| 📖 | **Culture musicale (Chansonor)** : 577 artistes, 397 albums, 870 chansons, 53 analyses, encyclopédie, glossaire, chronologie, parcours guidés — reliés directement à vos fichiers locaux |
| 🧭 | **Discovery** : tableau de bord personnalisé, radios locales intelligentes, 12 playlists dynamiques + éditeur de règles, recommandations explicables, statistiques réelles, historique d'écoute et 4 jeux musicaux hors ligne |

**Formats :** `MP3` · `FLAC` · `OGG` · `OGA` · `WAV` · `M4A` · `AAC` · `OPUS` · `WMA`

---

## 🚦 État d'avancement

| Étape | Périmètre | Statut |
|---|---|---|
| 🏗️ **Mission 1** | Fondations techniques & backend FastAPI | ✅ Terminée |
| 🎨 **Mission 2** | Frontend React/TypeScript, application desktop PySide6, favoris, pochettes, installation | ✅ Terminée |
| 📖 **Culture (Chansonor)** | Catalogue culturel hors ligne (migration 003), import idempotent, rapprochement local, UI complète & recherche transversale | ✅ Implémentée |
| 🧭 **Discovery** | Historique fiable, statistiques, 12 playlists intelligentes, radios locales, recommandations explicables & 4 jeux hors ligne (migration 004) | ✅ Implémentée |
| 🧹 **Mission 3** *(proposée)* | Nettoyage du dépôt, CI, fonctionnalités manquantes (doublons UI, restauration de file, MPRIS…) | ⏳ À faire |
| 📦 **Mission 4** *(proposée)* | Packaging Debian, documentation utilisateur, fonctionnalités avancées | 📝 À planifier |

> 📌 Le détail exhaustif de ce qui a été fait et de **tout** ce qu'il reste à faire est dans [`CONTEXT.md`](CONTEXT.md). L'historique des versions est dans [`CHANGELOG.md`](CHANGELOG.md).

---

## 🖼️ Interface

| Vue | Contenu |
|---|---|
| 🏠 **Accueil** | Statistiques réelles, derniers ajouts, récemment écoutés, playlists récentes |
| 🎵 **Toute la musique** | Tableau triable et filtrable, double-clic pour lire, menu contextuel |
| 👤 **Artistes** · 💿 **Albums** · 🏷️ **Genres** | Navigation par catégorie, détail d'album avec pochette |
| 📜 **Playlists** | Gestion complète et réorganisation |
| ❤️ **Favoris** | Morceaux marqués d'un cœur |
| 📖 **Culture** | Espace éditorial Chansonor (artistes, albums, chansons, analyses sans paroles, chronologie, encyclopédie, glossaire, parcours, collections, correspondances locales) |
| 🧭 **Discovery** | Accueil personnalisé, Radios locales, Playlists intelligentes, Recommandations explicables, Statistiques, Historique et Jeux musicaux (Blind test, Pochettes, Années, Quiz Culture) |
| ⚙️ **Paramètres** | Emplacements, scan et historique, moteur audio, options |
| 🎚️ **Barre de lecture** | Toujours visible, progression cliquable, volume, aléatoire, répétition, file d'attente (tiroir) |
| 🔔 **Toasts** | Notifications discrètes (scan, disques, favoris…) |

---

## 🗂️ Structure du dépôt

```text
Musicotekor/
├── 📄 README.md                    # Ce fichier
├── 🧭 CONTEXT.md                   # Contexte complet : fait / à faire
├── 📝 CHANGELOG.md                 # Historique des versions
├── 🎵 Musicotheque/                # ⭐ Le projet réel
│   ├── backend/                    # 🐍 API FastAPI (Python)
│   │   ├── main.py                 # Point d'entrée, sécurité, /api/health, /ws, service du frontend compilé
│   │   ├── api/                    # Routes REST, WebSocket, dépendances
│   │   ├── core/                   # Scanner, indexeur, watcher, métadonnées & pochettes, doublons, façade
│   │   ├── database/               # SQLite WAL, modèles ORM, migrations 001, 002, 003 & 004
│   │   ├── culture/                # Import Chansonor, snapshot JSON (1,75 Mo), normalisation, matching & service
│   │   ├── discovery/              # Historique, stats (cache SQLite), playlists dynamiques, radios, recommandations & jeux
│   │   ├── player/                 # Lecteur, file d'attente, moteurs audio
│   │   └── utils/                  # Config, chemins XDG, sécurité, logs
│   ├── frontend/                   # ⚛️ React 19 + TypeScript + Tailwind 4 + Vite 6
│   │   └── src/                    # App, components/, views/ (dont culture/ et discovery/), services/ (api, cultureApi, discoveryApi, websocket), types/, utils/
│   ├── desktop/                    # 🖥️ Fenêtre PySide6 + Qt WebEngine (main.py)
│   ├── config/config.json          # Configuration par défaut
│   ├── scripts/                    # install.sh, launch.sh, run_backend.sh, run_tests.sh, import_chansonor.py, musicotheque.desktop
│   ├── tests/                      # Suite pytest (16 tests Mission 1-2 + test_culture_module.py)
│   └── README.md                   # Documentation technique détaillée
└── 🧪 index.html, src/, package.json, vite.config.ts, tsconfig.json, metadata.json, .env.example
                                    # ⚠️ Enveloppe Google AI Studio (aperçu en ligne) qui réexporte
                                    #    Musicotheque/frontend/src — non utilisée par l'application locale
```

---

## 🧰 Stack technique

| Couche | Technologies |
|---|---|
| 🐍 Backend | Python 3.11+ (testé 3.13), FastAPI, Uvicorn, Pydantic v2, WebSockets |
| 🗄️ Données | SQLite (WAL, clés étrangères), SQLAlchemy 2.x, migrations versionnées |
| 🏷️ Audio / tags | Mutagen (lecture seule), watchdog (inotify) |
| 🔊 Lecture | python-vlc · PySide6 QtMultimedia · mpv · ffplay |
| ⚛️ Frontend | React 19, TypeScript 5, Vite 6, Tailwind CSS 4, lucide-react |
| 🖥️ Desktop | PySide6 + Qt WebEngine |
| 🧪 Tests | pytest, pytest-asyncio, httpx, fichiers audio générés par ffmpeg |

---

## ⚙️ Installation (Debian)

### 1️⃣ Paquets système

```bash
sudo apt update && sudo apt install -y python3 python3-venv python3-pip libsqlite3-0 vlc libvlc5 ffmpeg nodejs npm
```

🖥️ Fenêtre native via les paquets Debian (alternative à `pip install PySide6`) :

```bash
sudo apt install -y python3-pyside6.qtwidgets python3-pyside6.qtwebenginewidgets python3-pyside6.qtwebenginecore
```

💡 Grosses bibliothèques — augmenter la limite inotify :

```bash
echo "fs.inotify.max_user_watches=524288" | sudo tee /etc/sysctl.d/99-musicotheque.conf && sudo sysctl --system
```

### 2️⃣ Installation automatisée

```bash
cd Musicotheque && ./scripts/install.sh --all --install-desktop-entry
```

| Option | Effet |
|---|---|
| *(aucune)* | `.venv` + dépendances backend + build du frontend (`frontend/dist`) |
| `--with-desktop` | Installe PySide6 + Qt WebEngine |
| `--with-vlc` | Installe `python-vlc` (requiert `libvlc5`) |
| `--all` | `--with-desktop` + `--with-vlc` |
| `--install-desktop-entry` | Ajoute le raccourci `~/.local/share/applications/musicotheque.desktop` |

<details>
<summary>🛠️ <b>Installation manuelle</b></summary>

```bash
cd Musicotheque
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r backend/requirements.txt
pip install python-vlc                    # optionnel, recommandé
pip install -r desktop/requirements.txt   # optionnel, fenêtre native
cd frontend && npm install && npm run build
```

</details>

---

## ▶️ Lancement

```bash
cd Musicotheque && ./scripts/launch.sh
```

Le lanceur démarre le backend (ou réutilise une instance active), attend `/api/health`, ouvre la fenêtre PySide6 sur l'interface compilée, puis arrête tout proprement à la fermeture. Sans Qt WebEngine, il bascule automatiquement vers le navigateur système.

| Option de `launch.sh` | Effet |
|---|---|
| `--browser` | 🌐 Force l'ouverture dans le navigateur |
| `--backend-only` | 🐍 Backend seul, sans fenêtre |
| `--no-spawn` | 🔗 Se connecte à un backend déjà lancé |
| `--host` / `--port` | 🔌 Adresse et port (défaut `127.0.0.1:8765`) |
| `--timeout` | ⏱️ Attente maximale du backend (défaut 25 s) |

🧑‍💻 **Mode développement** (rechargement à chaud) :

```bash
cd Musicotheque && ./scripts/run_backend.sh
```

```bash
cd Musicotheque/frontend && npm run dev
```

| 🔗 Ressource | URL |
|---|---|
| 🎵 Application | http://127.0.0.1:8765 (build) · http://127.0.0.1:5173 (dev) |
| 📘 OpenAPI | http://127.0.0.1:8765/docs |
| ❤️ Santé | `GET /api/health` |
| 📡 WebSocket | `ws://127.0.0.1:8765/ws` |

### ⌨️ Raccourcis clavier disponibles

| Contexte | Raccourci | Action |
|---|---|---|
| ⚛️ Interface web | `Ctrl+K` | Ouvrir / cibler la recherche globale |
| ⚛️ Interface web | `Échap` | Fermer la recherche ou un menu contextuel |
| 🖥️ Fenêtre desktop Qt | `Ctrl+O` | Ajouter un dossier musical (`QFileDialog`) |
| 🖥️ Fenêtre desktop Qt | `F5` · `F11` · `Ctrl+0` · `Ctrl+Q` | Actualiser · Plein écran · Taille réelle · Quitter |

> 💡 Les raccourcis multimédia globaux (`Espace`, `←/→`, `↑/↓`, `M`) et MPRIS font partie de la [feuille de route](#-feuille-de-route).

---

## 🔌 API REST & WebSocket

<details>
<summary>📚 <b>Bibliothèque</b> — <code>/api/library</code></summary>

| Méthode | Route | Description |
|---|---|---|
| GET | `/tracks` | Pistes : `search`, `artist_id`, `album_id`, `genre_id`, `location_id`, `availability`, `file_format`, `favorite_only`, `played_only`, `sort_by`, `sort_dir`, `offset`, `limit` |
| GET | `/tracks/{id}` | Détail d'une piste |
| GET | `/tracks/{id}/stream` | Flux audio HTTP Range (206) |
| POST | `/tracks/{id}/favorite` | Basculer / définir le favori (`{"is_favorite": bool}` optionnel) |
| GET | `/favorites` | Liste des favoris |
| GET | `/artists` | Artistes (nb pistes & albums) |
| GET | `/albums`, `/albums/{id}` | Albums, détail avec pistes |
| GET | `/albums/{id}/cover` | Pochette intégrée (404 si absente) |
| GET | `/genres` | Genres |
| GET | `/stats` | Statistiques (dont favoris & playlists) |
| GET | `/duplicates?mode=metadata\|exact` | Doublons |

</details>

<details>
<summary>🔍 <b>Scanner & emplacements</b></summary>

| Méthode | Route |
|---|---|
| GET | `/api/scanner/status`, `/api/scanner/history` |
| POST | `/api/scanner/start`, `/api/scanner/stop` |
| GET / POST | `/api/locations` |
| PATCH / DELETE | `/api/locations/{id}` |

</details>

<details>
<summary>▶️ <b>Lecteur</b> — <code>/api/player</code></summary>

| Méthode | Route |
|---|---|
| GET | `/status`, `/engines` |
| POST | `/engines/select` |
| GET / PUT | `/queue` (file « hydratée » avec le détail des pistes) |
| POST | `/queue/add`, `/queue/clear` |
| DELETE | `/queue/{index}` |
| POST | `/play`, `/pause`, `/stop`, `/next`, `/previous`, `/seek`, `/volume`, `/shuffle`, `/repeat` |

</details>

<details>
<summary>📜 <b>Playlists</b> & ⚙️ <b>Paramètres</b></summary>

| Méthode | Route |
|---|---|
| GET / POST | `/api/playlists` |
| GET / PATCH / DELETE | `/api/playlists/{id}` |
| POST | `/api/playlists/{id}/tracks` |
| DELETE | `/api/playlists/{id}/tracks/{track_id}` |
| PUT | `/api/playlists/{id}/reorder` |
| GET / PUT | `/api/settings` |

</details>

<details>
<summary>📖 <b>Culture (Chansonor)</b> — <code>/api/culture</code></summary>

| Méthode | Route | Description |
|---|---|---|
| GET | `/stats`, `/imports`, `/search?q=` | Statistiques, historique d'imports, recherche transversale |
| POST | `/import` | Import / réimport idempotent de `chansonor_catalog.json` |
| GET | `/artists`, `/artists/{id}` | Artistes filtrables + fiche détaillée et titres locaux |
| GET | `/albums`, `/albums/{id}` | Albums + comparaison titres possédés / absents |
| GET | `/songs`, `/songs/{id}` | Chansons + analyses sans paroles et versions locales |
| GET | `/articles`, `/glossary`, `/timeline`, `/guided-paths`, `/collections` | Contenus éditoriaux |
| GET / POST / PATCH / DELETE | `/matches`, `/matches/run`, `/matches/{id}` | Revue, relance, confirmation/rejet et liens manuels |

</details>

### 📡 Événements WebSocket (`/ws`)

| Événement | Émis quand |
|---|---|
| `scan_progress` | Progression d'un scan |
| `scan_completed` | Fin d'un scan |
| `watcher_event` | Fichier créé / modifié / déplacé / supprimé, disque déconnecté / reconnecté, limite inotify, erreur |
| `player_state` | Changement d'état du lecteur |
| `library_notification` | Emplacement ajouté / modifié, scan terminé, disque indisponible / reconnecté, favori modifié |

---

## 🔊 Moteurs audio

Le son est joué **par le backend sur la machine**. Sélection automatique (`auto`), modifiable dans **Paramètres → Lecture audio** ou via `MUSICOTHEQUE_AUDIO_ENGINE` :

| # | Moteur | Notes |
|---|---|---|
| 1 | 🥇 `vlc` | **Recommandé** — décodage complet, pause/seek instantanés |
| 2 | 🟦 `qt` | PySide6 QtMultimedia (PipeWire / PulseAudio) |
| 3 | 🎛️ `mpv` | IPC JSON via socket Unix |
| 4 | 🎞️ `ffplay` | Repli léger ; pause/seek relancent le flux |
| 5 | 🔇 `null` | Sans son — tests / headless |

---

## 📁 Données & sauvegarde (XDG)

| Type | Variable / override | Défaut |
|---|---|---|
| ⚙️ Configuration | `XDG_CONFIG_HOME` / `MUSICOTHEQUE_CONFIG_DIR` | `~/.config/musicotheque/config.json` |
| 🗄️ Base SQLite | `XDG_DATA_HOME` / `MUSICOTHEQUE_DATA_DIR` | `~/.local/share/musicotheque/musicotheque.db` |
| 📜 Journaux | `XDG_STATE_HOME` / `MUSICOTHEQUE_LOG_DIR` | `~/.local/state/musicotheque/logs/musicotheque.log` |

💾 Sauvegarder playlists, favoris, compteurs et paramètres (sans toucher à la musique) :

```bash
tar -czf musicotheque-backup-$(date +%F).tar.gz "${XDG_CONFIG_HOME:-$HOME/.config}/musicotheque" "${XDG_DATA_HOME:-$HOME/.local/share}/musicotheque"
```

---

## 🔒 Sécurité

- 🏠 Écoute sur `127.0.0.1` uniquement (backend **et** serveur de dev Vite)
- 🛡️ Validation stricte de `Host` et `Origin` (HTTP + WebSocket), pas de CORS `*`
- 🧭 Navigation Qt WebEngine limitée au serveur local
- 🚫 Refus d'indexer `/` et les répertoires système (`/etc`, `/usr`, `/proc`, `/sys`, `/dev`…)
- 📏 Confinement `realpath` pour les flux audio, les pochettes et les fichiers statiques du frontend (anti path traversal)
- 🔐 Fichiers audio ouverts en `rb` uniquement ; aucune route d'écriture sur la musique
- 🌐 100 % hors ligne : aucune police, image ou pochette téléchargée
- 💉 SQL paramétré via l'ORM

---

## 🧪 Tests

```bash
cd Musicotheque && ./scripts/run_tests.sh
```

✅ **16 tests passent** (vérifié le 28/12/2026 sous Python 3.13.5 et dans `.venv` Python 3.11.2, avec `frontend/dist` compilé ; sans build, le test du service statique est ignoré → 15 passed, 1 skipped). ✅ `npm run build` / `tsc --noEmit` + Vite réussissent.

| Fichier | Couvre |
|---|---|
| `test_scanner_and_metadata.py` | Formats, exclusions, cachés, symlinks, permissions, annulation, métadonnées en lecture seule |
| `test_database_and_indexer.py` | Migrations idempotentes, indexation initiale/incrémentale/complète, manquants, doublons |
| `test_watcher_and_drives.py` | Create/modify/move/delete, stabilité d'écriture, déconnexion/reconnexion de disque |
| `test_player_and_api.py` | File d'attente, aléatoire/répétition, moteurs, API de bout en bout & sécurité |
| `test_mission2_integration.py` | Favoris, artistes/genres, pochettes intégrées, file hydratée, service `frontend/dist` & anti-traversal, utilitaires du lanceur desktop |

---

## 🩺 Dépannage

| Symptôme | Solution |
|---|---|
| 🪟 Pas de fenêtre native | Installer PySide6 (`desktop/requirements.txt` ou paquets `python3-pyside6.*`), ou `./scripts/launch.sh --browser` |
| ⚠️ `inotify watch limit reached` | Augmenter `fs.inotify.max_user_watches` (voir Installation) |
| ⏯️ Pause/seek saccadés | Installer `vlc` + `libvlc5` + `python-vlc`, choisir `vlc` dans les Paramètres |
| ⬜ Interface blanche | Vérifier `frontend/dist/index.html` (`cd frontend && npm install && npm run build`) |
| 🔌 Port 8765 occupé | `./scripts/launch.sh --port 8766` |
| 📜 Erreurs | `~/.local/state/musicotheque/logs/musicotheque.log` |

---

## 🗺️ Feuille de route

- [x] 🏗️ Mission 1 — backend, base, scanner, watcher, lecteur, API, tests
- [x] 🎨 Mission 2 — frontend React, desktop PySide6, favoris, pochettes, installation
- [ ] 🧹 Nettoyage du dépôt (enveloppe AI Studio, `.pytest_cache` versionné, licence, CI)
- [ ] 🧬 Écran Doublons dans l'interface
- [ ] ⏸️ Restauration de la file d'attente (`restore_queue`)
- [ ] ⌨️ Raccourcis clavier globaux, 🎛️ MPRIS / touches multimédia, 🔔 icône de notification
- [ ] 📦 Paquet `.deb`, service systemd utilisateur
- [ ] ✨ Recherche FTS5, cache de pochettes, `cover.jpg`, M3U, ReplayGain, gapless…

👉 Liste exhaustive : [`CONTEXT.md`](CONTEXT.md#6--ce-quil-reste-à-faire).

---

## 📚 Documentation

| Document | Contenu |
|---|---|
| 🧭 [`CONTEXT.md`](CONTEXT.md) | Contexte complet, décisions, contrats API, état, travaux restants |
| 📝 [`CHANGELOG.md`](CHANGELOG.md) | Historique des versions |
| 🔧 [`Musicotheque/README.md`](Musicotheque/README.md) | Documentation technique détaillée |
| ⚛️ [`Musicotheque/frontend/README.md`](Musicotheque/frontend/README.md) | Guide du frontend React/TypeScript |
| 🖥️ [`Musicotheque/desktop/README.md`](Musicotheque/desktop/README.md) | Guide du lanceur PySide6 + Qt WebEngine |

<div align="center">

---

🎶 *Fait pour écouter sa musique, pas pour la toucher.* 🎶

</div>
