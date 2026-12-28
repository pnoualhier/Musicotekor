# Musicothèque — Application musicale locale pour Debian Linux

Application musicale locale **hors ligne** pour **Debian Linux**, conçue strictement en **lecture seule** vis-à-vis des fichiers audio : aucun fichier musical n'est jamais déplacé, copié, renommé ni modifié (tags et pochettes inclus).

---

## 1. Architecture du projet

```text
Musicotheque/
├── backend/
│   ├── main.py                       # Application FastAPI, sécurité locale, WebSocket, service statique SPA
│   ├── requirements.txt              # Dépendances Python du backend
│   ├── api/
│   │   ├── dependencies.py           # Conteneur de services partagé
│   │   ├── websocket.py              # Diffuseur WebSocket thread-safe
│   │   └── routes/
│   │       ├── library.py            # Pistes, favoris, artistes, albums, pochettes, genres, stats, doublons, stream Range
│   │       ├── scanner.py            # Scanner (start/stop/status/history) et emplacements (CRUD)
│   │       ├── player.py             # Lecteur audio, file d'attente hydratée, moteurs disponibles
│   │       ├── playlists.py          # Playlists CRUD et réorganisation
│   │       └── settings.py           # Lecture / mise à jour persistante des paramètres
│   ├── core/
│   │   ├── scanner.py                # Parcours récursif sécurisé, annulable, sans liens symboliques
│   │   ├── indexer.py                # Indexation incrémentale persistante & reconstruction complète
│   │   ├── watcher.py                # Watchdog + temporisation + stabilité écriture + reconnexion disques
│   │   ├── metadata.py               # Extraction Mutagen en lecture seule (+ pochettes intégrées)
│   │   ├── library_manager.py        # Façade orchestratrice & requêtes SQLAlchemy
│   │   └── duplicate_detector.py     # Détection doublons (métadonnées / SHA-256 à la demande)
│   ├── database/
│   │   ├── database.py               # Moteur SQLite WAL, clés étrangères, transactions
│   │   ├── models.py                 # Modèles ORM SQLAlchemy
│   │   └── migrations/
│   │       ├── migrator.py           # Exécuteur transactionnel de migrations
│   │       ├── 001_initial.py        # Schéma initial (9 tables + index)
│   │       └── 002_favorites.py      # Colonne persistante is_favorite + index sur tracks
│   ├── player/
│   │   ├── audio_player.py           # Interface abstraite AudioEngine + contrôleur AudioPlayer
│   │   ├── playback_queue.py         # File d'attente (aléatoire, répétition off/one/all)
│   │   └── engine_factory.py         # Comparaison et sélection du moteur audio Debian
│   └── utils/
│       ├── paths.py                  # Conventions Linux XDG (config, data, logs)
│       ├── security.py               # Confinement des chemins, loopback, validation Host/Origin
│       ├── logger.py                 # Journalisation rotative
│       └── config.py                 # Gestion atomique de config.json
├── desktop/
│   ├── main.py                       # Fenêtre native PySide6 + Qt WebEngine (et repli navigateur)
│   └── requirements.txt              # Dépendances Python de l'interface desktop
├── frontend/
│   ├── package.json                  # Dépendances React / TypeScript / Tailwind CSS / Vite
│   ├── vite.config.ts                # Compilation vers frontend/dist + proxy dev /api & /ws
│   ├── index.html                    # Point d'entrée hors ligne
│   └── src/
│       ├── App.tsx                   # Shell applicatif, navigation, synchronisation WebSocket
│       ├── types/musicotheque.ts     # Types TypeScript alignés sur les API FastAPI
│       ├── services/                 # Client REST centralisé et client WebSocket auto-reconnect
│       ├── components/               # Sidebar, PlayerBar, QueueDrawer, TrackTable, AlbumArtwork, etc.
│       └── views/                    # Accueil, Toute la musique, Artistes, Albums, Genres, Playlists, Favoris, Paramètres
├── config/config.json                # Modèle de configuration par défaut
├── scripts/
│   ├── install.sh                    # Installation guidée Debian (.venv, frontend, option .desktop)
│   ├── launch.sh                     # Lanceur desktop (Qt WebEngine ou repli navigateur)
│   ├── musicotheque.desktop          # Modèle de raccourci pour le menu d'applications Debian
│   ├── run_backend.sh                # Lancement direct du backend seul
│   └── run_tests.sh                  # Exécution de la suite de tests pytest
├── tests/                            # Tests d'intégration et unitaires (Mission 1 & Mission 2)
├── README.md
└── .gitignore
```

---

## 2. Fonctionnalités principales

- **Mode 100 % hors ligne & lecture seule** : aucune police externe, aucune pochette téléchargée sur Internet ; seules les pochettes intégrées localement dans les tags audio (FLAC, MP3 `APIC`, MP4 `covr`, OGG/Opus `metadata_block_picture`) sont lues, avec visuel de repli sobre lorsqu'elles sont absentes.
- **Navigation complète** : Accueil (statistiques SQLite réelles, derniers ajouts, récemment écoutés, playlists récentes), Toute la musique (tableau triable, filtrable, double-clic lecture, menu contextuel), Artistes, Albums, Genres, Playlists (création, renommage, suppression, ajout/retrait et réorganisation des morceaux), Favoris (persistés en SQLite) et Paramètres.
- **Recherche globale instantanée (`Ctrl+K`)** : morceaux, artistes, albums, genres et noms de fichiers.
- **Lecteur permanent inférieur** : lecture continue pendant la navigation, barre de progression cliquable, volume/muet, lecture aléatoire, répétition (aucune / un morceau / tout), file d'attente interactive, raccourcis clavier (`Espace`, `←/→` selon le focus).
- **Synchronisation temps réel** : événements WebSocket (`/ws`) pour la progression du scan, la surveillance Watchdog (ajouts, modifications, suppressions, déconnexion/reconnexion de disques), l'état du lecteur et les notifications discrètes (favoris, bibliothèque).
- **Thèmes sombre et clair** persistants, mise en page adaptative.
- **Intégration desktop Debian** : fenêtre native `PySide6` + `Qt WebEngine`, menus natifs (`Fichier → Ajouter un dossier musical…` via `QFileDialog`, `Affichage → Actualiser / Plein écran / Zoom`), arrêt propre du backend à la fermeture.

---

## 3. Dépendances & installation sous Debian Linux

### Dépendances système recommandées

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

### Installation automatisée

```bash
cd Musicotheque
# Installation standard (backend + frontend compilé dans frontend/dist)
./scripts/install.sh

# Ou installation complète avec PySide6, python-vlc et raccourci de menu Debian
./scripts/install.sh --all --install-desktop-entry
```

### Installation manuelle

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

---

## 4. Lancement

### Mode application desktop (PySide6 + Qt WebEngine)

```bash
./scripts/launch.sh
```

Le lanceur :
1. Démarre le backend local FastAPI sur `http://127.0.0.1:8765` (ou se connecte à une instance déjà active).
2. Attend la disponibilité de `/api/health`.
3. Ouvre la fenêtre native `PySide6` chargeant l'interface compilée (`frontend/dist`) hors ligne.
4. Ferme proprement les connexions WebSocket, le watcher, le lecteur audio et le processus backend à la fermeture.

### Solution de repli si Qt WebEngine n'est pas disponible

Si `PySide6` ou `PySide6.QtWebEngineWidgets` n'est pas installé, `./scripts/launch.sh` affiche un message explicatif et bascule automatiquement vers le navigateur système sur `http://127.0.0.1:8765`.

Vous pouvez également forcer ce mode explicitement :

```bash
./scripts/launch.sh --browser        # Force l'ouverture dans le navigateur système
./scripts/launch.sh --backend-only   # Démarre uniquement le backend local
./scripts/run_backend.sh             # Lance directement python -m backend.main
```

Autres options utiles du lanceur :

```bash
./scripts/launch.sh --host 127.0.0.1 --port 8765 --timeout 25
```

### Mode développement frontend (avec rechargement à chaud)

Dans deux terminaux :

```bash
# Terminal 1 : backend
./scripts/run_backend.sh

# Terminal 2 : Vite dev server (proxy automatique /api et /ws vers 127.0.0.1:8765)
cd frontend && npm run dev
```

---

## 5. Choix du moteur audio sous Debian

L'interface abstraite `AudioEngine` (`backend/player/audio_player.py`) permet d'interchanger le moteur sans modifier l'API ni l'interface. `engine_factory.py` évalue les moteurs dans l'ordre suivant :

1. **`vlc` (`python-vlc` + `libvlc5`) — Recommandé sous Debian** : décodage natif complet (MP3, FLAC, OGG, OGA, WAV, M4A, AAC, OPUS, WMA), pause/reprise instantanée, seek précis, volume fluide.
2. **`qt` (`PySide6.QtMultimedia`)** : intégration native Qt 6 / PipeWire / PulseAudio.
3. **`mpv` (IPC JSON)** : contrôle temps réel via socket Unix (`sudo apt install mpv`).
4. **`ffplay` (FFmpeg)** : repli léger immédiat lorsque `ffmpeg` est installé (la pause et le seek relancent le flux à la position courante).
5. **`null`** : moteur virtuel sans sortie matérielle utilisé pour les tests automatisés et environnements headless.

Le moteur actif peut être changé depuis **Paramètres → Lecture audio** ou via la variable `MUSICOTHEQUE_AUDIO_ENGINE`.

---

## 6. Conventions Linux XDG & sauvegarde

| Type | Variable XDG / Override | Emplacement par défaut |
| --- | --- | --- |
| Configuration | `XDG_CONFIG_HOME` / `MUSICOTHEQUE_CONFIG_DIR` | `~/.config/musicotheque/config.json` |
| Base SQLite | `XDG_DATA_HOME` / `MUSICOTHEQUE_DATA_DIR` | `~/.local/share/musicotheque/musicotheque.db` |
| Journaux rotatifs | `XDG_STATE_HOME` / `MUSICOTHEQUE_LOG_DIR` | `~/.local/state/musicotheque/logs/musicotheque.log` |

Pour sauvegarder vos playlists, favoris, compteurs d'écoute et paramètres (sans jamais toucher à vos fichiers musicaux) :

```bash
tar -czf musicotheque-backup-$(date +%F).tar.gz \
  "${XDG_CONFIG_HOME:-$HOME/.config}/musicotheque" \
  "${XDG_DATA_HOME:-$HOME/.local/share}/musicotheque"
```

---

## 7. Principales API REST & WebSocket

- **Santé & temps réel** : `GET /api/health`, `WS /ws`
- **Bibliothèque** : `GET /api/library/tracks` (avec `search`, `artist_id`, `album_id`, `genre_id`, `favorite_only`, `played_only`, `sort`, `order`, `limit`, `offset`), `GET /api/library/tracks/{id}`, `GET /api/library/tracks/{id}/stream`, `GET /api/library/favorites`, `POST /api/library/tracks/{id}/favorite`, `GET /api/library/artists`, `GET /api/library/albums`, `GET /api/library/albums/{id}`, `GET /api/library/albums/{id}/cover`, `GET /api/library/genres`, `GET /api/library/stats`, `GET /api/library/duplicates?mode=metadata|exact`
- **Scanner & emplacements** : `GET /api/scanner/status`, `POST /api/scanner/start`, `POST /api/scanner/stop`, `GET /api/scanner/history`, `GET/POST /api/locations`, `PATCH/DELETE /api/locations/{id}`
- **Lecteur** : `GET /api/player/status`, `GET /api/player/engines`, `POST /api/player/engines/select`, `GET/PUT /api/player/queue`, `POST /api/player/queue/add`, `DELETE /api/player/queue/{index}`, `POST /api/player/queue/clear`, `POST /api/player/play`, `POST /api/player/pause`, `POST /api/player/stop`, `POST /api/player/next`, `POST /api/player/previous`, `POST /api/player/seek`, `POST /api/player/volume`, `POST /api/player/shuffle`, `POST /api/player/repeat`
- **Playlists** : `GET/POST /api/playlists`, `GET/PATCH/DELETE /api/playlists/{id}`, `POST /api/playlists/{id}/tracks`, `DELETE /api/playlists/{id}/tracks/{track_id}`, `PUT /api/playlists/{id}/reorder`
- **Paramètres** : `GET /api/settings`, `PUT /api/settings`

---

## 8. Sécurité intégrée

- Écoute restreinte à la boucle locale (`127.0.0.1`) par défaut.
- Validation stricte des en-têtes `Host` et `Origin` sur HTTP et WebSocket (aucun CORS générique `*`).
- Navigation Qt WebEngine restreinte au serveur local (aucune URL distante chargée).
- Interdiction d'indexer la racine `/` et les répertoires système protégés (`/etc`, `/usr`, `/proc`, `/sys`, `/dev`, etc.).
- Confinement strict des chemins (`realpath` + séparateur) pour les flux audio et les ressources statiques `frontend/dist`.
- Accès fichiers strictement en lecture seule (`rb`) ; aucune opération de modification, copie, renommage ou suppression sur vos fichiers musicaux.
- Requêtes SQL exclusivement paramétrées via SQLAlchemy.

---

## 9. Tests automatisés

```bash
./scripts/run_tests.sh
```

La suite couvre les migrations SQLite (`001` et `002`), le scanner récursif sécurisé, l'indexation incrémentale, le watcher Watchdog, les doublons, les API REST/WebSocket, les favoris, les pochettes intégrées locales, la file d'attente hydratée, le service statique hors ligne `frontend/dist` (avec blocage de path traversal) et les utilitaires du lanceur desktop.

---

## 10. Dépannage

- **Aucune fenêtre native / message Qt WebEngine absent** : installez `PySide6` (`pip install -r desktop/requirements.txt` ou les paquets Debian `python3-pyside6.*`) ou utilisez `./scripts/launch.sh --browser`.
- **Erreur `inotify watch limit reached` sur de grandes bibliothèques** : augmentez `fs.inotify.max_user_watches` comme indiqué dans la section 3.
- **Pause/seek moins fluide avec `ffplay`** : installez `vlc`, `libvlc5` et `python-vlc` (recommandé), puis sélectionnez `vlc` dans **Paramètres → Lecture audio**.
- **Interface blanche ou introuvable** : vérifiez que `frontend/dist/index.html` existe (`cd frontend && npm install && npm run build`).
- **Port `8765` déjà occupé** : lancez avec un autre port (`./scripts/launch.sh --port 8766`).
- **Journaux d'erreur** : consultez `~/.local/state/musicotheque/logs/musicotheque.log`.
