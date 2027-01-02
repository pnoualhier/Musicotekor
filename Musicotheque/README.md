<div align="center">

# 🎵 Musicothèque — Documentation technique

**Application musicale locale et hors ligne pour Debian Linux — respectueuse de vos fichiers audio : aucune écriture sans confirmation explicite.**

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-WAL-003B57?logo=sqlite&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?logo=typescript&logoColor=white)
![Qt](https://img.shields.io/badge/PySide6-Qt%20WebEngine-41CD52?logo=qt&logoColor=white)
![Debian](https://img.shields.io/badge/Debian-Linux-A81D33?logo=debian&logoColor=white)
![Offline](https://img.shields.io/badge/mode-100%25%20hors%20ligne-2E7D32)
![ReadOnly](https://img.shields.io/badge/fichiers%20audio-lecture%20seule-455A64)

</div>

> 📌 Aucun fichier musical n'est jamais déplacé, copié, renommé ni supprimé, et ses données sonores ne sont jamais modifiées. Le scan, l'indexation, la lecture, Culture et Discovery n'écrivent **jamais** dans un fichier. Seul l'**éditeur de tags**, sur action volontaire, peut écrire **les tags que vous avez modifiés**, après affichage des changements et confirmation explicite (`confirm_write: true`). Politique complète : [README racine — Politique des tags](../README.md#️-politique-de-modification-des-tags).
> Pour la vue d'ensemble du dépôt, voir [`../README.md`](../README.md), [`../CONTEXT.md`](../CONTEXT.md) et [`../CHANGELOG.md`](../CHANGELOG.md).

---

## 📑 Sommaire

- [🏗️ Architecture du projet](#️-architecture-du-projet)
- [✨ Fonctionnalités principales](#-fonctionnalités-principales)
- [⚙️ Dépendances & installation (Debian)](#️-dépendances--installation-debian)
- [▶️ Lancement & raccourcis](#️-lancement--raccourcis)
- [🔊 Choix du moteur audio](#-choix-du-moteur-audio)
- [📁 Conventions Linux XDG & sauvegarde](#-conventions-linux-xdg--sauvegarde)
- [🔌 API REST & WebSocket](#-api-rest--websocket)
- [🔒 Sécurité intégrée](#-sécurité-intégrée)
- [🧪 Tests automatisés](#-tests-automatisés)
- [🩺 Dépannage](#-dépannage)

---

## 🏗️ Architecture du projet

```text
Musicotheque/
├── backend/
│   ├── main.py                       # FastAPI, sécurité locale, WebSocket, service statique SPA
│   ├── requirements.txt              # Dépendances Python du backend
│   ├── api/
│   │   ├── dependencies.py           # Conteneur de services partagé
│   │   ├── websocket.py              # Diffuseur WebSocket thread-safe
│   │   └── routes/
│   │       ├── library.py            # Pistes, favoris, artistes, albums, pochettes, genres, stats, doublons, stream Range
│   │       ├── scanner.py            # Scanner (start/stop/status/history) et emplacements (CRUD)
│   │       ├── player.py             # Lecteur audio, file d'attente hydratée, moteurs disponibles
│   │       ├── playlists.py          # Playlists CRUD et réorganisation
│   │       ├── culture.py            # Catalogue Chansonor & rapprochement bibliothèque locale (/api/culture)
│   │       ├── discovery.py          # Accueil, stats, historique, playlists intelligentes, radios, reco & jeux (/api/discovery)
│   │       └── settings.py           # Lecture / mise à jour persistante des paramètres
│   ├── discovery/
│   │   ├── history.py                # Historique fiable (écoute significative vs skip) & préférences piste
│   │   ├── stats.py                  # Statistiques réelles avec cache SQLite (TTL 30 s)
│   │   ├── smart_playlists.py        # 12 présélections dynamiques + moteur de règles combinables
│   │   ├── radios.py                 # Radios locales (artiste/style/décennie/période/ambiance/smart) & anti-répétition
│   │   ├── recommendations.py        # Recommandations explicables (bibliothèque + liens Culture)
│   │   ├── games.py                  # Blind test local, pochettes, années, quiz Culture & objectifs
│   │   └── service.py                # Façade DiscoveryService
│   ├── culture/
│   │   ├── data/chansonor_catalog.json # Snapshot éditorial hors ligne (sans paroles protégées)
│   │   ├── normalization.py          # Normalisation texte, versions, URLs & licences
│   │   ├── importer.py               # Import idempotent transactionnel & rapport d'import
│   │   ├── matcher.py                # Rapprochement certain / probable / ambigu & multi-versions
│   │   └── service.py                # Requêtes Culture et gestion des liens manuels
│   ├── core/
│   │   ├── scanner.py                # Parcours récursif sécurisé, annulable, sans liens symboliques
│   │   ├── indexer.py                # Indexation incrémentale persistante & reconstruction complète
│   │   ├── watcher.py                # Watchdog + temporisation + stabilité écriture + reconnexion disques
│   │   ├── metadata.py               # Extraction Mutagen en lecture seule (+ pochettes) ; write_track_tags() opt-in, sur confirmation
│   │   ├── library_manager.py        # Façade orchestratrice & requêtes SQLAlchemy
│   │   └── duplicate_detector.py     # Détection doublons (métadonnées / SHA-256 à la demande)
│   ├── database/
│   │   ├── database.py               # Moteur SQLite WAL, clés étrangères, transactions
│   │   ├── models.py                 # Modèles ORM SQLAlchemy (9 + 12 culture_* + 7 discovery)
│   │   └── migrations/
│   │       ├── migrator.py           # Exécuteur transactionnel de migrations idempotentes
│   │       ├── 001_initial.py        # Schéma initial (9 tables + index)
│   │       ├── 002_favorites.py      # Colonne persistante is_favorite + index sur tracks
│   │       ├── 003_culture.py        # Tables catalogue culturel, médias, liens & rapports d'import
│   │       └── 004_discovery.py      # Historique, préférences, playlists intelligentes, radios, cache, jeux & objectifs
│   ├── player/
│   │   ├── audio_player.py           # Interface abstraite AudioEngine + contrôleur AudioPlayer
│   │   ├── playback_queue.py         # File d'attente (aléatoire, répétition off/one/all, remove_at)
│   │   └── engine_factory.py         # Comparaison et sélection du moteur audio Debian
│   └── utils/
│       ├── paths.py                  # Conventions Linux XDG (config, data, logs)
│       ├── security.py               # Confinement des chemins, loopback, validation Host/Origin
│       ├── logger.py                 # Journalisation rotative
│       └── config.py                 # Gestion atomique de config.json
├── desktop/
│   ├── main.py                       # Fenêtre native PySide6 + Qt WebEngine (et repli navigateur)
│   ├── requirements.txt              # Dépendances Python de l'interface desktop
│   └── README.md                     # Guide du lanceur desktop
├── frontend/
│   ├── package.json                  # React 19 / TypeScript 5 / Tailwind CSS 4 / Vite 6
│   ├── vite.config.ts                # Compilation vers frontend/dist + proxy dev /api & /ws
│   ├── index.html                    # Point d'entrée hors ligne
│   ├── README.md                     # Guide du frontend
│   └── src/
│       ├── App.tsx                   # Shell applicatif, navigation, synchronisation WebSocket
│       ├── types/musicotheque.ts     # Types TypeScript alignés sur les API FastAPI
│       ├── services/                 # Client REST centralisé et client WebSocket auto-reconnect
│       ├── utils/format.ts           # Formatage durées, tailles et dates
│       ├── components/               # Sidebar, PlayerBar, QueueDrawer, TrackTable, AlbumArtwork, etc.
│       └── views/                    # Accueil, Toute la musique, Artistes, Albums, Genres, Playlists, Favoris, Paramètres
├── config/config.json                # Modèle de configuration par défaut
├── scripts/
│   ├── install.sh                    # Installation guidée Debian (.venv, frontend, option .desktop)
│   ├── launch.sh                     # Lanceur desktop (Qt WebEngine ou repli navigateur)
│   ├── musicotheque.desktop          # Modèle de raccourci pour le menu d'applications Debian
│   ├── run_backend.sh                # Lancement direct du backend seul
│   └── run_tests.sh                # Exécution de la suite de tests pytest
├── tests/                            # Suite pytest (voir docs/PHASE_2E_TESTS_ACCESSIBILITY.md)
├── README.md
└── .gitignore
```

---

## ✨ Fonctionnalités principales

- 🌐 **100 % hors ligne** : aucune police externe, aucune pochette téléchargée sur Internet ; seules les pochettes intégrées localement dans les tags audio (FLAC, MP3 `APIC`, MP4 `covr`, OGG/Opus `metadata_block_picture`) sont lues, avec visuel de repli sobre lorsqu'elles sont absentes.
- 🧭 **Navigation complète** : Accueil (statistiques SQLite réelles, derniers ajouts, récemment écoutés, playlists récentes), Toute la musique (tableau triable, filtrable, double-clic lecture, menu contextuel), Artistes, Albums, Genres, Playlists (CRUD + réorganisation), Favoris (persistés en SQLite) et Paramètres.
- 🔎 **Recherche globale instantanée (`Ctrl+K`)** : morceaux, artistes, albums, genres et noms de fichiers.
- ▶️ **Lecteur permanent inférieur** : lecture continue pendant la navigation, barre de progression cliquable, volume/muet, lecture aléatoire, répétition (`off` / `one` / `all`), file d'attente interactive en tiroir.
- 📡 **Synchronisation temps réel** : événements WebSocket (`/ws`) pour la progression du scan, la surveillance Watchdog (ajouts, modifications, suppressions, déconnexion/reconnexion de disques), l'état du lecteur et les notifications (favoris, bibliothèque).
- 🌗 **Thèmes sombre et clair** persistants (`localStorage`), mise en page adaptative.
- 🖥️ **Intégration desktop Debian** : fenêtre native `PySide6` + `Qt WebEngine`, menus natifs (`Fichier → Ajouter un dossier musical…` via `QFileDialog`, `Affichage → Actualiser / Plein écran / Zoom`), arrêt propre du backend à la fermeture.

---

## ⚙️ Dépendances & installation (Debian)

### 📦 Dépendances système recommandées

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip libsqlite3-0 vlc libvlc5 ffmpeg nodejs npm
```

Pour la fenêtre desktop native via les paquets Debian (alternative à `pip install PySide6`) :

```bash
sudo apt install -y python3-pyside6.qtwidgets python3-pyside6.qtwebenginewidgets python3-pyside6.qtwebenginecore
```

Pour une limite `inotify` confortable sur de grandes bibliothèques :

```bash
sudo sysctl -w fs.inotify.max_user_watches=524288
echo "fs.inotify.max_user_watches=524288" | sudo tee /etc/sysctl.d/99-musicotheque.conf
```

### 🚀 Installation automatisée

```bash
cd Musicotheque
# Installation standard (backend + frontend compilé dans frontend/dist)
./scripts/install.sh

# Ou installation complète avec PySide6, python-vlc et raccourci de menu Debian
./scripts/install.sh --all --install-desktop-entry
```

<details>
<summary>🛠️ <b>Installation manuelle</b></summary>

```bash
cd Musicotheque
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r backend/requirements.txt
# Optionnels mais recommandés sous Debian :
pip install python-vlc
pip install -r desktop/requirements.txt

cd frontend
npm install
npm run build
```

</details>

---

## ▶️ Lancement & raccourcis

### 🖥️ Mode application desktop (PySide6 + Qt WebEngine)

```bash
./scripts/launch.sh
```

Le lanceur :
1. Démarre le backend local FastAPI sur `http://127.0.0.1:8765` (ou se connecte à une instance déjà active).
2. Attend la disponibilité de `/api/health`.
3. Ouvre la fenêtre native `PySide6` chargeant l'interface compilée (`frontend/dist`) hors ligne.
4. Ferme proprement les connexions WebSocket, le watcher, le lecteur audio et le processus backend à la fermeture.

### 🌐 Repli si Qt WebEngine n'est pas disponible

Si `PySide6` ou `PySide6.QtWebEngineWidgets` n'est pas installé, `./scripts/launch.sh` bascule automatiquement vers le navigateur système sur `http://127.0.0.1:8765`.

```bash
./scripts/launch.sh --browser        # Force l'ouverture dans le navigateur système
./scripts/launch.sh --backend-only   # Démarre uniquement le backend local
./scripts/launch.sh --no-spawn       # Se connecte à un backend déjà actif
./scripts/run_backend.sh             # Lance directement python -m backend.main
./scripts/launch.sh --host 127.0.0.1 --port 8765 --timeout 25
```

### 🧑‍💻 Mode développement frontend (rechargement à chaud)

```bash
# Terminal 1 : backend
./scripts/run_backend.sh

# Terminal 2 : Vite dev server (proxy automatique /api et /ws vers 127.0.0.1:8765)
cd frontend && npm run dev
```

### ⌨️ Raccourcis clavier disponibles

| Contexte | Raccourci | Action |
|---|---|---|
| Interface web | `Ctrl+K` | Ouvrir / cibler la recherche globale |
| Interface web | `Échap` | Fermer la recherche globale ou un menu contextuel |
| Fenêtre desktop Qt | `Ctrl+O` | Ajouter un dossier musical (`QFileDialog`) |
| Fenêtre desktop Qt | `F5` | Actualiser la vue |
| Fenêtre desktop Qt | `F11` | Basculer en plein écran |
| Fenêtre desktop Qt | `Ctrl+0` | Réinitialiser le zoom |
| Fenêtre desktop Qt | `Ctrl+Q` | Quitter proprement |

> Les raccourcis multimédia globaux (`Espace`, `←/→`, `↑/↓`, `M`) et MPRIS sont prévus dans la feuille de route ([`../CONTEXT.md`](../CONTEXT.md)).

---

## 🔊 Choix du moteur audio

L'interface abstraite `AudioEngine` (`backend/player/audio_player.py`) permet d'interchanger le moteur sans modifier l'API ni l'interface. `engine_factory.py` évalue les moteurs dans l'ordre suivant :

| # | Moteur | Statut | Notes |
|---|---|---|---|
| 1 | 🥇 **`vlc`** (`python-vlc` + `libvlc5`) | **Recommandé** | Décodage complet (MP3, FLAC, OGG, OGA, WAV, M4A, AAC, OPUS, WMA), pause/seek instantanés |
| 2 | 🟦 **`qt`** (`PySide6.QtMultimedia`) | Indisponible | Demande une boucle d’évènements Qt, absente du backend : refusé avec une explication |
| 3 | 🎛️ **`mpv`** (IPC JSON) | Optionnel | Contrôle temps réel via socket Unix (`sudo apt install mpv`) |
| 4 | 🎞️ **`ffplay`** (FFmpeg) | Repli | Disponible dès que `ffmpeg` est installé ; pause/seek relancent le flux |
| 5 | 🔇 **`null`** | Tests / CI | Moteur virtuel sans sortie matérielle |

Changeable depuis **Paramètres → Lecture audio** ou via `MUSICOTHEQUE_AUDIO_ENGINE`.

---

## 📁 Conventions Linux XDG & sauvegarde

| Type | Variable XDG / Override | Emplacement par défaut |
|---|---|---|
| ⚙️ Configuration | `XDG_CONFIG_HOME` / `MUSICOTHEQUE_CONFIG_DIR` | `~/.config/musicotheque/config.json` |
| 🗄️ Base SQLite | `XDG_DATA_HOME` / `MUSICOTHEQUE_DATA_DIR` | `~/.local/share/musicotheque/musicotheque.db` |
| 📜 Journaux rotatifs | `XDG_STATE_HOME` / `MUSICOTHEQUE_LOG_DIR` | `~/.local/state/musicotheque/logs/musicotheque.log` |

Sauvegarde des playlists, favoris, compteurs et paramètres (sans toucher aux fichiers musicaux) :

```bash
tar -czf musicotheque-backup-$(date +%F).tar.gz \
  "${XDG_CONFIG_HOME:-$HOME/.config}/musicotheque" \
  "${XDG_DATA_HOME:-$HOME/.local/share}/musicotheque"
```

---

## 🔌 API REST & WebSocket

- **Système** : `GET /api/health`, `WS /ws`, OpenAPI `/docs`
- **Bibliothèque** (`/api/library`) :
  - `GET /tracks` — paramètres : `search`, `artist_id`, `album_id`, `genre_id`, `location_id`, `availability`, `file_format`, `favorite_only`, `played_only`, `sort_by`, `sort_dir` (`asc`/`desc`), `offset`, `limit`
  - `GET /tracks/{id}`, `GET /tracks/{id}/stream` (HTTP Range `206` / `416`)
  - `GET /favorites`, `POST /tracks/{id}/favorite` (corps JSON optionnel `{"is_favorite": bool}`)
  - `GET /artists` (inclut `album_count`), `GET /albums`, `GET /albums/{id}`, `GET /albums/{id}/cover` (`404` si absente)
  - `GET /genres`, `GET /stats` (inclut `total_favorites`, `total_playlists`), `GET /duplicates?mode=metadata|exact`
- **Scanner & emplacements** : `GET /api/scanner/status`, `POST /api/scanner/start`, `POST /api/scanner/stop`, `GET /api/scanner/history`, `GET/POST /api/locations`, `PATCH/DELETE /api/locations/{id}`
- **Lecteur** (`/api/player`) : `GET /status`, `GET /engines`, `POST /engines/select`, `GET/PUT /queue` (réponse hydratée : `items` + `tracks`), `POST /queue/add`, `DELETE /queue/{index}`, `POST /queue/clear`, `POST /play` (corps : `track_id`, `queue_ids`, `start_index`), `POST /pause`, `POST /stop`, `POST /next`, `POST /previous`, `POST /seek`, `POST /volume`, `POST /shuffle`, `POST /repeat`
- **Playlists** : `GET/POST /api/playlists`, `GET/PATCH/DELETE /api/playlists/{id}`, `POST /api/playlists/{id}/tracks`, `DELETE /api/playlists/{id}/tracks/{track_id}`, `PUT /api/playlists/{id}/reorder`
- **Paramètres** : `GET /api/settings`, `PUT /api/settings`

---

## 🔒 Sécurité intégrée

- 🏠 Écoute restreinte à `127.0.0.1` (backend et dev server Vite). Seule exception, désactivée par défaut : l'[accès depuis le téléphone](../docs/PHONE_ACCESS.md).
- 🛡️ Validation stricte de `Host` et `Origin` sur HTTP et WebSocket (aucun CORS `*`).
- 🧭 Navigation Qt WebEngine restreinte au serveur local (aucune URL distante chargée).
- 🚫 Interdiction d'indexer `/` et les répertoires système protégés (`/etc`, `/usr`, `/proc`, `/sys`, `/dev`, etc.).
- 📏 Confinement strict des chemins (`realpath` + séparateur) pour les flux audio, pochettes et ressources statiques `frontend/dist`.
- 🔐 Accès fichiers en lecture seule (`rb`) pour le scan, l'indexation, la lecture et le streaming ; aucune route ne copie, renomme ou supprime de fichier musical. **Une seule** route écrit dans un fichier : `PATCH /api/library/tracks/{id}/metadata` (tags texte modifiés uniquement), refusée sans `confirm_write: true` (400), hors emplacements autorisés (403) ou si le fichier est protégé en écriture (403).
- 💉 Requêtes SQL exclusivement paramétrées via SQLAlchemy.

---

## 🧪 Tests automatisés

```bash
./scripts/run_tests.sh
```

La suite (**336 tests**, détail dans [`docs/PHASE_2E_TESTS_ACCESSIBILITY.md`](../docs/PHASE_2E_TESTS_ACCESSIBILITY.md) et [`docs/PHASE_3_FINAL_REPORT.md`](../docs/PHASE_3_FINAL_REPORT.md)) couvre notamment les migrations SQLite (`001` à `008`), le scanner récursif sécurisé, l'indexation incrémentale, le watcher Watchdog, les doublons, les API REST/WebSocket, les favoris, les pochettes intégrées locales, la file d'attente hydratée, le service statique hors ligne `frontend/dist` (avec blocage de path traversal) et les utilitaires du lanceur desktop.

---

## 🩺 Dépannage

| Symptôme | Solution |
|---|---|
| 🪟 Aucune fenêtre native | Installer `PySide6` (`desktop/requirements.txt` ou paquets `python3-pyside6.*`) ou utiliser `./scripts/launch.sh --browser` |
| ⚠️ `inotify watch limit reached` | Augmenter `fs.inotify.max_user_watches` (voir Installation) |
| ⏯️ Pause/seek moins fluide (`ffplay`) | Installer `vlc`, `libvlc5` et `python-vlc`, puis sélectionner `vlc` dans **Paramètres → Lecture audio** |
| ⬜ Interface blanche / introuvable | Vérifier `frontend/dist/index.html` (`cd frontend && npm install && npm run build`) |
| 🔌 Port `8765` déjà occupé | Lancer avec `./scripts/launch.sh --port 8770` (8766 sert au téléphone) |
| 📜 Journaux d'erreur | Consulter `~/.local/state/musicotheque/logs/musicotheque.log` |
