# Musicothèque — Mission 1 : Fondations techniques et backend

Application musicale locale pour **Debian Linux** conçue strictement en **lecture seule** vis-à-vis des fichiers audio : aucun fichier musical n'est déplacé, copié, renommé ni modifié (tags inclus).

## 1. Architecture du projet

```text
Musicotheque/
├── backend/
│   ├── main.py                    # Application FastAPI, sécurité locale, WebSocket, point d'entrée
│   ├── requirements.txt           # Dépendances Python
│   ├── api/
│   │   ├── dependencies.py        # Conteneur de services partagé
│   │   ├── websocket.py           # Diffuseur WebSocket thread-safe
│   │   └── routes/
│   │       ├── library.py         # Pistes, artistes, albums, genres, stats, doublons, stream Range
│   │       ├── scanner.py         # Scanner (start/stop/status/history) et emplacements (CRUD)
│   │       ├── player.py          # Lecteur audio, file d'attente, moteurs disponibles
│   │       ├── playlists.py       # Playlists CRUD et réorganisation
│   │       └── settings.py        # Lecture / mise à jour persistante des paramètres
│   ├── core/
│   │   ├── scanner.py             # Parcours récursif sécurisé, annulable, sans liens symboliques
│   │   ├── indexer.py             # Indexation incrémentale persistante & reconstruction complète
│   │   ├── watcher.py             # Watchdog + temporisation + stabilité écriture + reconnexion disques
│   │   ├── metadata.py            # Extraction Mutagen en lecture seule
│   │   ├── library_manager.py     # Façade orchestratrice & requêtes SQLAlchemy
│   │   └── duplicate_detector.py  # Détection doublons (métadonnées / SHA-256 à la demande)
│   ├── database/
│   │   ├── database.py            # Moteur SQLite WAL, clés étrangères, transactions
│   │   ├── models.py              # Modèles ORM SQLAlchemy
│   │   └── migrations/
│   │       ├── migrator.py        # Exécuteur transactionnel de migrations
│   │       └── 001_initial.py     # Schéma initial (9 tables + index)
│   ├── player/
│   │   ├── audio_player.py        # Interface abstraite AudioEngine + contrôleur AudioPlayer
│   │   ├── playback_queue.py      # File d'attente (aléatoire, répétition off/one/all)
│   │   └── engine_factory.py      # Comparaison et sélection du moteur audio Debian
│   └── utils/
│       ├── paths.py               # Conventions Linux XDG (config, data, logs)
│       ├── security.py            # Confinement des chemins, loopback, validation Host/Origin
│       ├── logger.py              # Journalisation rotative
│       └── config.py              # Gestion atomique de config.json
├── config/config.json             # Modèle de configuration par défaut
├── data/                          # Répertoire de travail local
├── desktop/                       # Préparé pour la Mission 2 (PySide6)
├── frontend/                      # Préparé pour la Mission 2 (React + TypeScript)
├── scripts/
│   ├── run_backend.sh             # Script de lancement du backend
│   └── run_tests.sh               # Script d'exécution des tests pytest
├── tests/                         # Suite de tests automatisés
├── README.md
└── .gitignore
```

## 2. Conventions Linux XDG

| Type | Variable XDG / Override | Emplacement par défaut |
| --- | --- | --- |
| Configuration | `XDG_CONFIG_HOME` / `MUSICOTHEQUE_CONFIG_DIR` | `~/.config/musicotheque/config.json` |
| Base SQLite | `XDG_DATA_HOME` / `MUSICOTHEQUE_DATA_DIR` | `~/.local/share/musicotheque/musicotheque.db` |
| Journaux rotatifs | `XDG_STATE_HOME` / `MUSICOTHEQUE_LOG_DIR` | `~/.local/state/musicotheque/logs/musicotheque.log` |

## 3. Choix du moteur audio sous Debian

L'interface abstraite `AudioEngine` (`backend/player/audio_player.py`) permet d'interchanger le moteur sans modifier l'API ni le contrôleur. `engine_factory.py` évalue les moteurs dans l'ordre suivant :

1. **`vlc` (`python-vlc` + `libvlc5`) — Recommandé sous Debian** : décodage natif complet (MP3, FLAC, OGG, OGA, WAV, M4A, AAC, OPUS, WMA), pause/reprise instantanée, seek précis, volume fluide.
2. **`qt` (`PySide6.QtMultimedia`)** : intégration native Qt 6 / PipeWire / PulseAudio pour l'application desktop PySide6 de la Mission 2.
3. **`mpv` (IPC JSON)** : contrôle temps réel via socket Unix sans dépendance Python supplémentaire (`sudo apt install mpv`).
4. **`ffplay` (FFmpeg)** : disponible immédiatement lorsque `ffmpeg` est installé ; solution légère de repli (la pause et le seek relancent le flux à la position courante).
5. **`null`** : moteur virtuel sans sortie matérielle utilisé uniquement en environnement headless/CI ou pour les tests automatisés (signalé explicitement par `is_hardware_output: false`).

## 4. Installation sous Debian Linux

### Dépendances système recommandées

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip libsqlite3-0 vlc libvlc5 ffmpeg
```

Pour une limite `inotify` confortable sur de grandes bibliothèques :

```bash
sudo sysctl -w fs.inotify.max_user_watches=524288
echo "fs.inotify.max_user_watches=524288" | sudo tee /etc/sysctl.d/99-musicotheque.conf
```

### Environnement virtuel Python

```bash
cd Musicotheque
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r backend/requirements.txt
# Optionnel : moteur VLC recommandé en production Debian
pip install python-vlc
```

## 5. Lancement du backend

```bash
./scripts/run_backend.sh
```

ou manuellement :

```bash
source .venv/bin/activate
python -m backend.main
```

Le serveur écoute exclusivement en local sur `http://127.0.0.1:8765` :
- Documentation OpenAPI interactive : `http://127.0.0.1:8765/docs`
- État de santé : `GET http://127.0.0.1:8765/api/health`
- Flux temps réel : `ws://127.0.0.1:8765/ws`

## 6. Principales API REST

- **Bibliothèque** : `GET /api/library/tracks`, `GET /api/library/tracks/{id}`, `GET /api/library/tracks/{id}/stream`, `GET /api/library/artists`, `GET /api/library/albums`, `GET /api/library/genres`, `GET /api/library/stats`, `GET /api/library/duplicates?mode=metadata|exact`
- **Scanner** : `GET /api/scanner/status`, `POST /api/scanner/start`, `POST /api/scanner/stop`, `GET /api/scanner/history`
- **Emplacements** : `GET /api/locations`, `POST /api/locations`, `PATCH /api/locations/{id}`, `DELETE /api/locations/{id}`
- **Lecteur** : `GET /api/player/status`, `GET /api/player/engines`, `POST /api/player/engines/select`, `GET/PUT /api/player/queue`, `POST /api/player/queue/add`, `POST /api/player/queue/clear`, `POST /api/player/play`, `POST /api/player/pause`, `POST /api/player/stop`, `POST /api/player/next`, `POST /api/player/previous`, `POST /api/player/seek`, `POST /api/player/volume`, `POST /api/player/shuffle`, `POST /api/player/repeat`
- **Playlists** : `GET/POST /api/playlists`, `GET/PATCH/DELETE /api/playlists/{id}`, `POST /api/playlists/{id}/tracks`, `DELETE /api/playlists/{id}/tracks/{track_id}`, `PUT /api/playlists/{id}/reorder`
- **Paramètres** : `GET /api/settings`, `PUT /api/settings`

## 7. Sécurité intégrée

- Écoute restreinte à la boucle locale (`127.0.0.1`) par défaut.
- Protection contre les requêtes inter-sites et le DNS rebinding (validation stricte des en-têtes `Host` et `Origin` sur HTTP et WebSocket, aucune origine CORS générique `*`).
- Interdiction d'indexer la racine `/` et les répertoires système protégés (`/etc`, `/usr`, `/proc`, `/sys`, `/dev`, etc.).
- Vérification de confinement (`realpath` + séparateur) avant toute lecture ou streaming audio.
- Accès fichiers strictement en lecture seule (`rb`) ; aucune route ne permet de modifier, renommer ou supprimer un fichier musical.
- Requêtes SQL exclusivement paramétrées via l'ORM SQLAlchemy.

## 8. Exécution des tests

```bash
./scripts/run_tests.sh
```

Les tests utilisent uniquement des répertoires temporaires et des fichiers audio générés dynamiquement par `ffmpeg` (aucune donnée fictive persistante).

## 9. Préparation de la Mission 2

Pour démarrer la Mission 2 (interface React/TypeScript dans `frontend/` et intégration desktop PySide6 dans `desktop/`) :
1. Conserver le backend tel quel sur `http://127.0.0.1:8765` (et `ws://127.0.0.1:8765/ws`).
2. Configurer le proxy ou les origines autorisées dans `config.json` (`server.allowed_origins`) si le frontend utilise un port personnalisé.
3. Consommer les endpoints REST et les événements WebSocket (`scan_progress`, `scan_completed`, `watcher_event`, `player_state`, `library_notification`).
4. Optionnellement installer `PySide6` et basculer le moteur audio vers `qt` en mode desktop si souhaité.
