<div align="center">

# 🎵 Musicotekor — Musicothèque

**Bibliothèque et lecteur musical local, hors ligne, pour Debian Linux — respectueux de vos fichiers : rien n'est jamais écrit dans un fichier audio sans votre confirmation explicite.**

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-WAL-003B57?logo=sqlite&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?logo=typescript&logoColor=white)
![Tailwind](https://img.shields.io/badge/Tailwind-4-06B6D4?logo=tailwindcss&logoColor=white)
![Qt](https://img.shields.io/badge/PySide6-Qt%20WebEngine-41CD52?logo=qt&logoColor=white)
![Debian](https://img.shields.io/badge/Debian-Linux-A81D33?logo=debian&logoColor=white)
[![CI](https://github.com/pnoualhier/Musicotekor/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/pnoualhier/Musicotekor/actions/workflows/ci.yml)
![Tests backend](https://img.shields.io/badge/pytest-336%20passed-brightgreen?logo=pytest&logoColor=white)
![Debian](https://img.shields.io/badge/paquet-.deb%20Debian%2013-A81D33?logo=debian&logoColor=white)
![Tests frontend](https://img.shields.io/badge/vitest-104%20passed-brightgreen?logo=vitest&logoColor=white)
![Offline](https://img.shields.io/badge/mode-100%25%20hors%20ligne-2E7D32)
![Tags](https://img.shields.io/badge/tags-%C3%A9criture%20sur%20confirmation-455A64)
![Stabilisation](https://img.shields.io/badge/stabilisation-termin%C3%A9e-success)
![Version](https://img.shields.io/badge/version-1.0.2-blue)
[![Licence MIT](https://img.shields.io/badge/licence-MIT-yellow)](LICENSE)

</div>

---

## 📖 Sommaire

- [✨ Présentation](#-présentation)
- [🚦 État d'avancement](#-état-davancement)
- [🖼️ Interface](#️-interface)
- [🗂️ Structure du dépôt](#️-structure-du-dépôt)
- [🧰 Stack technique](#-stack-technique)
- [📦 Installation sur Debian](#-installation-sur-debian)
- [⚙️ Installation de développement](#️-installation-de-développement)
- [▶️ Lancement](#️-lancement)
- [🔌 API REST & WebSocket](#-api-rest--websocket)
- [🔊 Moteurs audio](#-moteurs-audio)
- [📁 Données & sauvegarde (XDG)](#-données--sauvegarde-xdg)
- [🏷️ Politique des tags](#️-politique-de-modification-des-tags)
- [🔒 Sécurité](#-sécurité)
- [🧪 Tests](#-tests)
- [🩺 Dépannage](#-dépannage)
- [🗺️ Feuille de route](#️-feuille-de-route)
- [📚 Documentation](#-documentation)
- [📜 Licence](#-licence)

---

## ✨ Présentation

**Musicothèque** indexe et lit votre collection musicale locale (disques internes, externes, montages) **sans jamais** déplacer, copier, renommer ni supprimer un fichier audio. Le scan, l'indexation, la lecture et l'analyse ne modifient **jamais** un fichier ; seul l'**éditeur de tags**, sur action volontaire et confirmée, peut écrire les tags que vous avez changés (voir [🏷️ Politique des tags](#️-politique-de-modification-des-tags)). Aucune connexion Internet n'est utilisée.

> 📦 **Dernière version publiée : 1.0.2.** Les lignes égaliseur, notes, apparence, anglais, navigateur et téléphone, ainsi que toute la Phase 2, sont dans le code mais **pas encore dans une version publiée**. Pour les essayer, construire le paquet : `packaging/docker-build.sh`.

| | Fonctionnalité |
|---|---|
| 🔍 | **Scan récursif** sécurisé, annulable, sans suivi des liens symboliques |
| 🗃️ | **Indexation incrémentale** persistante (SQLite WAL) + reconstruction complète |
| 🏷️ | **Métadonnées** et **pochettes intégrées** lues en lecture seule (Mutagen) ; **éditeur de tags** optionnel, sur confirmation |
| 👀 | **Surveillance temps réel** (watchdog/inotify) : ajouts, modifications, déplacements, suppressions |
| 💽 | **Disques externes** : déconnexion / reconnexion détectées, pistes marquées « manquantes » sans être supprimées |
| ❤️ | **Favoris** persistés en base |
| 🧬 | **Doublons** par métadonnées ou empreinte SHA-256 exacte (lecture seule) |
| ▶️ | **Lecteur** permanent : file d'attente, aléatoire, répétition, seek, volume/muet |
| 🎚️ | **Moteurs audio** interchangeables : VLC, mpv, FFplay, navigateur |
| 📜 | **Playlists** : création, renommage, suppression, ajout/retrait, réorganisation |
| 🔎 | **Recherche globale** instantanée `Ctrl+K` (morceaux, artistes, albums, genres, fichiers) |
| 🎛️ | **Égaliseur** 10 bandes, 8 profils fournis et profils personnels (VLC, mpv, FFplay) |
| ⭐ | **Notes**, tags personnels et annotations, jamais écrits dans les fichiers audio |
| 🌗 | **Apparence** : thème clair, sombre ou du système, couleur, taille, colonnes |
| 🌍 | **Français et anglais** |
| 🎧 | **Son dans le navigateur** au choix, avec la même file et le même historique |
| 📱 | **Depuis le téléphone**, sur le même Wi-Fi : parcourir, écouter ou télécommander. Désactivé par défaut ([mise en route](docs/PHONE_ACCESS.md)) |
| ℹ️ | **Système** : version installée, date de sortie, et bouton **« Vérifier les mises à jour »** (uniquement sur clic, rien n'est installé automatiquement) |
| 🖥️ | **Application desktop** PySide6 + Qt WebEngine, avec repli automatique vers le navigateur |
| 📡 | **WebSocket** : progression des scans, watcher, état du lecteur, notifications |
| 📖 | **Culture musicale (Chansonor)** : 577 artistes, 397 albums, 870 chansons, 53 analyses, encyclopédie, glossaire, chronologie, parcours guidés — reliés directement à vos fichiers locaux |
| 🧭 | **Discovery** : tableau de bord personnalisé, radios locales intelligentes, 12 playlists dynamiques, éditeur de règles à 22 critères (ET, OU, groupes), recommandations explicables, statistiques et historique sur la période choisie, export CSV et JSON, et 4 jeux musicaux hors ligne |

**Formats :** `MP3` · `FLAC` · `OGG` · `OGA` · `WAV` · `M4A` · `AAC` · `OPUS` · `WMA`

---

## 🚦 État d'avancement

| Étape | Périmètre | Statut |
|---|---|---|
| 🏗️ **Mission 1** | Fondations techniques & backend FastAPI | ✅ Terminée |
| 🎨 **Mission 2** | Frontend React/TypeScript, application desktop PySide6, favoris, pochettes, installation | ✅ Terminée |
| 📖 **Culture (Chansonor)** | Catalogue culturel hors ligne (migration 003), import idempotent, rapprochement local, UI complète & recherche transversale | ✅ Implémentée |
| 🧭 **Discovery** | Historique fiable, statistiques, 12 playlists intelligentes, radios locales, recommandations explicables & 4 jeux hors ligne (migration 004) | ✅ Implémentée |
| 🛡️ **Core (consolidation)** | Cache de pochettes, pochettes de dossier, sauvegardes, doublons UI, `restore_queue`, filtres avancés, reliaison, éditeur de tags (migration 005) | ✅ Implémentée |
| 🧪 **Stabilisation** | Politique des tags, tests réels sous Debian, CI GitHub Actions, raccordements Core/Culture/Discovery | ✅ **Traitée** — rapport : [`docs/VALIDATION_DEBIAN.md`](docs/VALIDATION_DEBIAN.md) (reste : validations manuelles) |
| 📦 **Phase 1 — Paquet Debian** | Paquet `.deb`, lanceur `musicotekor`, menu & icônes, instance unique, zone de notification, notifications, MPRIS, service utilisateur facultatif, CI | ✅ **Terminée** — rapport : [`docs/PHASE_1_DEBIAN_PACKAGING_REPORT.md`](docs/PHASE_1_DEBIAN_PACKAGING_REPORT.md) (1.0.2 validée sur un vrai bureau) |
| 🎚️ **Phase 2** | Playlists M3U, purge manuelle, raccourcis, images d'artistes, paroles, ReplayGain, enchaînement et fondu, MPRIS complet, recherche FTS5, listes de plus de 50 000 morceaux, tests et accessibilité | ✅ Implémentée, dans `main`, non publiée — rapport : [`docs/PHASE_2_FINAL_REPORT.md`](docs/PHASE_2_FINAL_REPORT.md) |
| 🎛️ **Phase 3** | Égaliseur, playlists intelligentes avancées, notes et tags personnels, statistiques et exports, apparence, anglais, son dans le navigateur, MPRIS complété | ✅ Implémentée, branche `phase-3`, non publiée — rapport : [`docs/PHASE_3_FINAL_REPORT.md`](docs/PHASE_3_FINAL_REPORT.md) |
| 📱 **Accès depuis le téléphone** | Parcourir et écouter depuis un téléphone du même Wi-Fi, affichage adapté au petit écran | ✅ Implémenté, branche `phase-3`, non publié, à essayer sur un vrai téléphone — [`docs/PHONE_ACCESS.md`](docs/PHONE_ACCESS.md) |
| ✨ **Suite** | CI et fusion, essais réels, publication, puis idées à cadrer | 📝 [Étapes détaillées](CONTEXT.md#6--ce-quil-reste-à-faire) |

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
| ⚙️ **Paramètres** | Emplacements, scan et historique, moteur audio, égaliseur, apparence, langue, accès depuis le téléphone, sauvegardes |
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
│   │   ├── database/               # SQLite WAL, modèles ORM, migrations 001 à 008
│   │   ├── culture/                # Import Chansonor, snapshot JSON (1,75 Mo), normalisation, matching & service
│   │   ├── discovery/              # Historique, stats (cache SQLite), playlists dynamiques, radios, recommandations & jeux
│   │   ├── player/                 # Lecteur, file d'attente, moteurs audio, égaliseur, MPRIS
│   │   ├── remote/                 # Accès depuis le téléphone : association, droits, seconde entrée réseau
│   │   └── utils/                  # Config, chemins XDG, sécurité, logs
│   ├── frontend/                   # ⚛️ React 19 + TypeScript + Tailwind 4 + Vite 6
│   │   └── src/                    # App, components/, views/ (dont culture/ et discovery/), services/ (api, cultureApi, discoveryApi, websocket), types/, utils/
│   ├── desktop/                    # 🖥️ Fenêtre PySide6 + Qt WebEngine (main.py)
│   ├── config/config.json          # Configuration par défaut
│   ├── scripts/                    # install.sh, launch.sh, run_backend.sh, run_tests.sh, import_chansonor.py, musicotheque.desktop
│   ├── tests/                      # Suite pytest (336 tests)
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
| 🏷️ Audio / tags | Mutagen (lecture ; écriture uniquement via l'éditeur de tags, sur confirmation), watchdog (inotify) |
| 🔊 Lecture | python-vlc · PySide6 QtMultimedia · mpv · ffplay |
| ⚛️ Frontend | React 19, TypeScript 5, Vite 6, Tailwind CSS 4, lucide-react |
| 🖥️ Desktop | PySide6 + Qt WebEngine |
| 🧪 Tests | pytest, pytest-asyncio, httpx, fichiers audio générés par ffmpeg |

---

## 📦 Installation sur Debian

> Debian **13 (trixie)** ou plus récent (amd64 testé). Debian 12 n'est pas prise en charge : ses bibliothèques (SQLAlchemy 1.4, Pydantic 1, pas de PySide6) sont trop anciennes.

**1. Récupérer le paquet** : page des [**Releases**](https://github.com/pnoualhier/Musicotekor/releases/latest) → `musicotekor_<version>_all.deb` (et sa somme `.sha256` : `sha256sum -c musicotekor_<version>_all.deb.sha256`) ; ou l'artefact `musicotekor-deb` d'un run *CI* ; ou le construire : `packaging/docker-build.sh` (→ `dist-deb/`).

**2. Installer** (APT installe les dépendances : Qt WebEngine, FastAPI, VLC…) :

```bash
sudo apt install ./musicotekor_1.0.2_all.deb
```

**3. Lancer** : menu **Musicotekor**, ou `musicotekor` dans un terminal (`musicotekor --browser` pour le navigateur, `musicotekor --paths` pour voir où sont vos données).

**Mettre à jour** : `sudo apt install ./musicotekor_<nouvelle_version>_all.deb` — base, réglages, playlists et historique conservés, sans réindexation ; sauvegarde automatique avant toute migration de la base.

**Désinstaller** :

```bash
sudo apt remove musicotekor    # ou : sudo apt purge musicotekor
```

> 🛡️ **La désinstallation conserve vos données personnelles** (base SQLite, réglages, playlists, historique, données Culture et Discovery) **et ne touche jamais à vos fichiers musicaux**, y compris avec `purge`. Vérifié dans un conteneur Debian vierge : [`docs/UNINSTALLATION_AND_DATA_PRESERVATION.md`](docs/UNINSTALLATION_AND_DATA_PRESERVATION.md).

Bureau : instance unique, icône de zone de notification (si le bureau en a une), notifications de piste désactivables, **MPRIS** (touches multimédias, panneau média de GNOME/KDE), service systemd utilisateur **facultatif et non activé** → [`docs/DESKTOP_INTEGRATION.md`](docs/DESKTOP_INTEGRATION.md).
Guides : [installation](docs/INSTALLATION_DEBIAN.md) · [construction du paquet](docs/PACKAGING_DEBIAN.md).

---

## ⚙️ Installation de développement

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
| ⚛️ Interface web | `Espace` · `←` `→` · `M` | Lecture / pause · morceau précédent, suivant · couper le son |
| ⚛️ Interface web | `↑` `↓` · `Ctrl+←` `Ctrl+→` | Volume · reculer, avancer de 10 s |
| ⚛️ Liste de morceaux | `↑` `↓` · `Entrée` | Changer de ligne · lire |
| ⚛️ Liste de morceaux | `Maj+↑` `Maj+↓` · `Ctrl+Espace` · `Ctrl+A` | Étendre la sélection · ajouter la ligne · tout sélectionner |
| ⚛️ Interface web | `Échap` | Fermer la recherche, un menu, une fenêtre ; vider la sélection |
| 🖥️ Fenêtre desktop Qt | `Ctrl+O` | Ajouter un dossier musical (`QFileDialog`) |
| 🖥️ Fenêtre desktop Qt | `F5` · `F11` · `Ctrl+0` · `Ctrl+Q` | Actualiser · Plein écran · Taille réelle · Quitter |

> 💡 Les touches multimédias et les applications MPRIS pilotent aussi le lecteur. La liste des raccourcis est affichée dans **Paramètres**.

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
| GET | `/status`, `/engines`, `/equalizer` |
| PUT | `/equalizer` |
| POST / DELETE | `/equalizer/profiles`, `/equalizer/profiles/{nom}` |
| POST | `/browser/claim`, `/browser/report`, `/browser/release` (réservées à la page qui joue le son) |
| POST | `/output/computer` (ramener le son sur l'ordinateur) |
| POST | `/engines/select` |
| GET / PUT | `/queue` (file « hydratée » avec le détail des pistes) |
| POST | `/queue/add`, `/queue/clear` |
| DELETE | `/queue/{index}` |
| POST | `/play`, `/pause`, `/stop`, `/next`, `/previous`, `/seek`, `/volume`, `/mute`, `/shuffle`, `/repeat` |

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
| POST | `/api/playlists/import` · GET / POST `/api/playlists/{id}/export` (M3U) |
| GET / POST | `/api/settings/backups` · POST `/api/settings/backups/restore` |

</details>

<details>
<summary>🧭 <b>Discovery</b> — <code>/api/discovery</code></summary>

| Méthode | Route |
|---|---|
| GET | `/home`, `/recommendations`, `/tags` |
| GET | `/stats`, `/stats/export` · `/history`, `/history/export` |
| PATCH / DELETE | `/history/{id}` |
| GET / POST | `/smart-playlists` · POST `/smart-playlists/preview` · GET / PATCH / DELETE `/smart-playlists/{id}` |
| GET / PUT | `/tracks/{id}/prefs` · POST `/tracks/prefs` (sur une sélection) |
| GET / POST | `/radios` · GET `/radios/active`, `/radios/facets` · POST `/radios/{id}/exclude` |
| GET / POST | `/games/…` |

</details>

<details>
<summary>📱 <b>Accès depuis le téléphone</b> — <code>/api/remote</code></summary>

| Méthode | Route | Description |
|---|---|---|
| GET / PUT | `/api/remote` | État ; activer ou désactiver |
| POST / DELETE | `/api/remote/code` | Créer ou annuler un code d'association |
| DELETE | `/api/remote/devices/{id}` | Retirer un téléphone |
| POST | `/api/remote/listen` | Écouter ici (téléphone seulement) |
| POST | `/api/remote/pair` | Associer avec un code (seconde entrée, port 8766) |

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
| `track_played` | Une écoute vient d'être enregistrée |
| `library_notification` | Emplacement ajouté / modifié, scan terminé, disque indisponible / reconnecté, favori modifié |

---

## 🔊 Moteurs audio

Le son est joué **par le backend sur la machine**, sauf si vous choisissez le moteur **Navigateur** : il sort alors dans une page de Musicotekor. Sélection automatique (`auto`), modifiable dans **Paramètres → Lecture audio** ou via `MUSICOTHEQUE_AUDIO_ENGINE` :

| Moteur | Enchaînement | Fondu | ReplayGain | Égaliseur | Notes |
|---|---|---|---|---|---|
| 🥇 `vlc` | court blanc (0 à 90 ms selon le format) | ✅ | ✅ | ✅ | Choix automatique |
| 🎛️ `mpv` | ✅ exact | — | ✅ | ✅ | IPC JSON via socket Unix |
| 🎞️ `ffplay` | — | — | ✅ | ✅ | Repli léger ; pause/seek relancent le flux |
| 🎧 `browser` | blanc d'environ 0,1 s | — | baisse seulement | — | Jamais choisi automatiquement ; WMA non lu |
| 🟦 `qt` | — | — | — | — | Indisponible : il lui faut une boucle d'évènements Qt dans le backend |
| 🔇 `null` | simulé | simulé | simulé | simulé | Sans son — tests / headless |

Mesures : [`docs/PHASE_2C_GAPLESS_CROSSFADE_MPRIS.md`](docs/PHASE_2C_GAPLESS_CROSSFADE_MPRIS.md), [`3A`](docs/PHASE_3A_AUDIO_EQUALIZER.md) et [`3G`](docs/PHASE_3G_BROWSER_MPRIS.md).

---

## 📁 Données & sauvegarde (XDG)

| Type | Variable / override | Défaut |
|---|---|---|
| ⚙️ Configuration | `XDG_CONFIG_HOME` / `MUSICOTHEQUE_CONFIG_DIR` | `~/.config/musicotekor/config.json` |
| 🗄️ Base SQLite | `XDG_DATA_HOME` / `MUSICOTHEQUE_DATA_DIR` | `~/.local/share/musicotekor/musicotheque.db` |
| 🖼️ Cache | `XDG_CACHE_HOME` / `MUSICOTHEQUE_CACHE_DIR` | `~/.cache/musicotekor/covers/` |
| 📜 Journaux | `XDG_STATE_HOME` / `MUSICOTHEQUE_LOG_DIR` | `~/.local/state/musicotekor/logs/musicotheque.log` |

> ♻️ Si un dossier à l'ancien nom `musicotheque` existe déjà (installation de développement), il est **réutilisé sur place** — rien n'est déplacé. `musicotekor --paths` affiche les emplacements réels.

💾 Sauvegarder playlists, favoris, compteurs et paramètres (sans toucher à la musique) :

```bash
tar -czf musicotekor-backup-$(date +%F).tar.gz -C ~ .config/musicotekor .local/share/musicotekor   # ou « musicotheque » (voir --paths)
```

---

## 🏷️ Politique de modification des tags

| | Ce que fait Musicothèque |
|---|---|
| 👀 **Lit** dans les fichiers | Tags (titre, artiste, album, artiste d'album, genre, année, n° de piste/disque, compositeur, auteur, commentaire, ISRC, identifiants MusicBrainz), propriétés audio (durée, débit, fréquence, canaux), pochettes intégrées. Lecture seule, via Mutagen. |
| 🗄️ **Stocke** dans SQLite (`~/.local/share/musicotheque/`) | Index de la bibliothèque, favoris, playlists, compteurs et historique d'écoute, préférences Discovery, catalogue Culture et liens de rapprochement, paramètres. Corriger une donnée en base **ne touche jamais** le fichier. |
| 🧊 **Met en cache** (XDG) | Pochettes extraites (intégrées ou `cover.jpg`/`folder.jpg`…), jamais écrites à côté de la musique ; purge depuis les Paramètres. |
| ✍️ **Peut modifier** dans un fichier | Uniquement les tags texte listés ci-dessus (11 champs), uniquement via l'**éditeur de tags**, uniquement les champs que vous avez changés. Jamais les données sonores, jamais le nom ni l'emplacement du fichier. |
| ✅ **Demande confirmation** | Toujours : l'éditeur affiche la liste « ancienne valeur → nouvelle valeur » (suppressions signalées en rouge), exige de cocher une case de confirmation, puis l'API exige `confirm_write: true`. Aucune synchronisation automatique n'écrit dans les fichiers. |
| 🚫 **Pour n'avoir aucune modification** | N'ouvrez simplement pas l'éditeur de tags : aucune autre fonction (scan, watcher, Culture, Discovery, doublons, sauvegardes) n'écrit dans un fichier audio. Pour une garantie matérielle, montez vos disques musicaux en lecture seule (`ro`). |

> 🛡️ Erreurs gérées : fichier protégé en écriture → message clair (403), fichier absent → 404, format non pris en charge → 400, sans aucune modification du fichier. Le total de pistes existant (`3/12`) est conservé quand seul le numéro change. Vérifié par `tests/test_tag_policy.py`.

---

## 🔒 Sécurité

- 🏠 Écoute sur `127.0.0.1` uniquement (backend **et** serveur de dev Vite)
- 📱 **Seule exception, à votre demande** : l'accès depuis le téléphone, désactivé par défaut, avec code d'association et actions limitées ([détail](docs/PHONE_ACCESS.md#sécurité))
- 🛡️ Validation stricte de `Host` et `Origin` (HTTP + WebSocket), pas de CORS `*`
- 🧭 Navigation Qt WebEngine limitée au serveur local
- 🚫 Refus d'indexer `/` et les répertoires système (`/etc`, `/usr`, `/proc`, `/sys`, `/dev`…)
- 📏 Confinement `realpath` pour les flux audio, les pochettes et les fichiers statiques du frontend (anti path traversal)
- 🔐 Fichiers audio ouverts en `rb` pour le scan, l'indexation, la lecture et le streaming ; **une seule** route peut écrire dans un fichier : `PATCH /api/library/tracks/{id}/metadata`, refusée (400) sans `confirm_write: true`, limitée aux emplacements autorisés (403)
- 🌐 100 % hors ligne : aucune police, image ou pochette téléchargée. **Seule exception, à votre demande** : le bouton « Vérifier les mises à jour » (menu Système) lit la liste publique des versions sur GitHub, sans donnée personnelle, et n'installe rien
- 💉 SQL paramétré via l'ORM

---

## 🧪 Tests

```bash
cd Musicotheque && ./scripts/run_tests.sh
```

✅ **Dernière exécution locale — 02/01/2027, Debian 13, Python 3.13** (Phase 3 et téléphone ; CI pas encore passée) :

| Suite | Résultat |
|---|---|
| 🐍 `pytest` | **336 passed** ; 334 avec les bibliothèques de Debian 13 |
| 🔊 Audio réel, sortie virtuelle enregistrée | VLC 18 · mpv 10 · FFplay 9 |
| 🧪 Vitest | **104 passed** |
| 🌐 Playwright | 28 parcours, dont 5 avec le son joué par le navigateur et 6 depuis un téléphone simulé · 36 audits d'accessibilité |
| 📦 Paquet | contenu 29 · mise à jour et purge 45 · fenêtre 25 |

Détail : [`docs/PHASE_3_FINAL_REPORT.md`](docs/PHASE_3_FINAL_REPORT.md#e-qualité) ; commandes : [`docs/PHASE_2E_TESTS_ACCESSIBILITY.md`](docs/PHASE_2E_TESTS_ACCESSIBILITY.md).

> Avant la stabilisation : la collecte s'arrêtait sur une erreur d'import, puis **8 tests Culture/Discovery échouaient** — dont un vrai bug : les écritures Culture et Discovery n'étaient jamais enregistrées en base. Rapport complet : [`docs/VALIDATION_DEBIAN.md`](docs/VALIDATION_DEBIAN.md).

| Fichier | Couvre |
|---|---|
| `test_scanner_and_metadata.py` | Formats, exclusions, cachés, symlinks, permissions, annulation, métadonnées en lecture seule |
| `test_database_and_indexer.py` | Migrations idempotentes, indexation initiale/incrémentale/complète, manquants, doublons |
| `test_watcher_and_drives.py` | Create/modify/move/delete, stabilité d'écriture, déconnexion/reconnexion de disque |
| `test_player_and_api.py` | File d'attente, aléatoire/répétition, moteurs, API de bout en bout & sécurité |
| `test_mission2_integration.py` | Favoris, artistes/genres, pochettes intégrées, file hydratée, service `frontend/dist` & anti-traversal, utilitaires du lanceur desktop |
| `test_core_consolidation.py` | Sauvegarde/restauration & anti-traversal, reliaison, cache de pochettes, doublons, `restore_queue`, garde de l'éditeur de tags |
| `test_culture_module.py` | Import Chansonor réel & idempotent, droits médias, absence de paroles, rapprochement multi-versions, confirmation manuelle, lecture |
| `test_discovery_module.py` | Sessions d'écoute, bibliothèque vide, historique/stats, playlists intelligentes, radios, recommandations, jeux |
| `test_tag_policy.py` | Politique des tags : scan sans modification, seuls les champs envoyés écrits, total conservé, fichier protégé → 403, absent → 404 |
| `test_cross_module_integration.py` | Raccordements Core ↔ Culture ↔ Discovery : scénarios A–D et persistance après redémarrage |
| `test_desktop_integration.py` | Phase 1 : dossiers XDG (ancien nom réutilisé sans déplacement), verrou du backend après plantage, migrations (sauvegarde obligatoire, échec atomique), MPRIS ↔ lecteur Core sur D-Bus privé, notifications, instance unique, fichiers de packaging |
| `test_phase2a_*.py` … `test_phase2e_*.py` | Phase 2 : playlists M3U, purge, paroles, ReplayGain, transitions, MPRIS, FTS5, migration depuis 1.0.2, WebSocket |
| `test_phase3a_*.py` … `test_phase3g_*.py` | Phase 3 : égaliseur, règles, notes, statistiques, apparence, langues, son dans le navigateur |
| `test_phone_access.py` | Téléphone : association, droits, retrait, son prêté puis rendu, adresses acceptées |
| `test_audio_real_output.py` | Son réellement joué, enregistré et mesuré (`scripts/run_audio_tests.sh`) |
| `frontend/e2e/` | Parcours dans un vrai navigateur et accessibilité |
| `test_system_info.py` | Écran Système : version et date de sortie cohérentes avec le paquet, vérification des mises à jour contre un faux GitHub local (à jour, nouvelle version, hors ligne, erreurs HTTP), aucune requête sans clic, aucune donnée personnelle envoyée |
| `test_launcher_signals.py` | Le lanceur arrêté pendant le démarrage ne laisse jamais de backend orphelin |
| `packaging/tests/*.sh` | Paquet : structure, installation, mise à jour, remove, purge, fenêtre Qt (Xvfb) |
| `frontend/src/components/__tests__/` | Vitest : seuls les champs modifiés sont envoyés à l'éditeur de tags |

---

## 🩺 Dépannage

| Symptôme | Solution |
|---|---|
| 🪟 Pas de fenêtre native | Installer PySide6 (`desktop/requirements.txt` ou paquets `python3-pyside6.*`), ou `./scripts/launch.sh --browser` |
| ⚠️ `inotify watch limit reached` | Augmenter `fs.inotify.max_user_watches` (voir Installation) |
| ⏯️ Pause/seek saccadés | Installer `vlc` + `libvlc5` + `python-vlc`, choisir `vlc` dans les Paramètres |
| ⬜ Interface blanche | Vérifier `frontend/dist/index.html` (`cd frontend && npm install && npm run build`) |
| 🔌 Port 8765 occupé | `./scripts/launch.sh --port 8770` (8766 sert au téléphone) |
| 📱 Le téléphone n'ouvre pas la page | Même Wi-Fi, VPN, pare-feu : [`docs/PHONE_ACCESS.md`](docs/PHONE_ACCESS.md#si-le-téléphone-nouvre-pas-la-page) |
| 📜 Erreurs | `~/.local/state/musicotheque/logs/musicotheque.log` |

---

## 🗺️ Feuille de route

- [x] 🏗️ Mission 1 — backend, base, scanner, watcher, lecteur, API, tests
- [x] 🎨 Mission 2 — frontend React, desktop PySide6, favoris, pochettes, installation
- [x] 📖 Culture (Chansonor) · 🧭 Discovery · 🛡️ Core (consolidation)
- [x] 🧬 Écran Doublons · ⏸️ `restore_queue` · 🖼️ cache de pochettes & `cover.jpg`
- [x] 🧪 **Stabilisation** : politique des tags · tests réels Debian · CI GitHub Actions · raccordements Core/Culture/Discovery · [`docs/VALIDATION_DEBIAN.md`](docs/VALIDATION_DEBIAN.md)
- [x] 🎮 Blind test : lecture d'extraits dans le navigateur conservée comme exception (n'affecte ni la file, ni l'historique)
- [x] 📦 **Phase 1** : paquet `.deb`, menu & icônes, instance unique, 🔔 zone de notification & notifications, 🎛️ MPRIS / touches multimédias, service systemd utilisateur facultatif, CI du paquet
- [x] ✋ Version 1.0.2 validée sur un vrai bureau
- [x] 🎚️ **Phase 2** : [`docs/PHASE_2_FINAL_REPORT.md`](docs/PHASE_2_FINAL_REPORT.md)
- [x] 🎛️ **Phase 3** : [`docs/PHASE_3_FINAL_REPORT.md`](docs/PHASE_3_FINAL_REPORT.md)
- [x] 📱 **Accès depuis le téléphone** : [`docs/PHONE_ACCESS.md`](docs/PHONE_ACCESS.md)
- [ ] 1️⃣ Faire passer la CI et fusionner `phase-3`
- [ ] 2️⃣ Essayer l'accès depuis un vrai téléphone, écran verrouillé compris
- [ ] 3️⃣ Essayer les Phases 2 et 3 sur un vrai bureau : égaliseur, fondu, MPRIS, autres environnements
- [ ] 4️⃣ Publier une nouvelle version
- [ ] 5️⃣ Défauts mineurs connus
- [ ] 6️⃣ Tests manquants : Firefox, Orca, relecture de l'anglais, outils de qualité du code
- [ ] 7️⃣ Paquet : mainteneur réel, `lintian`, enveloppe AI Studio à la racine
- [ ] 8️⃣ Idées à cadrer avant toute Phase 4

👉 Chaque étape en détail : [`CONTEXT.md`](CONTEXT.md#6--ce-quil-reste-à-faire).

---

## 📚 Documentation

| Document | Contenu |
|---|---|
| 🧭 [`CONTEXT.md`](CONTEXT.md) | Contexte complet, décisions, contrats API, état, travaux restants |
| 📝 [`CHANGELOG.md`](CHANGELOG.md) | Historique des versions |
| ✅ [`docs/VALIDATION_DEBIAN.md`](docs/VALIDATION_DEBIAN.md) | Rapport de validation Debian & CI |
| 📦 [`docs/PHASE_1_DEBIAN_PACKAGING_REPORT.md`](docs/PHASE_1_DEBIAN_PACKAGING_REPORT.md) | Rapport de la Phase 1 (paquet Debian) |
| 🎚️ [`docs/PHASE_2_FINAL_REPORT.md`](docs/PHASE_2_FINAL_REPORT.md) | Rapport de la Phase 2, avec les liens vers chaque sous-phase |
| 🎛️ [`docs/PHASE_3_FINAL_REPORT.md`](docs/PHASE_3_FINAL_REPORT.md) | Rapport de la Phase 3, avec les liens vers chaque sous-phase |
| 📱 [`docs/PHONE_ACCESS.md`](docs/PHONE_ACCESS.md) | Écouter depuis un téléphone du même réseau : mise en route, limites, sécurité |
| 💿 [`docs/INSTALLATION_DEBIAN.md`](docs/INSTALLATION_DEBIAN.md) | Installer, lancer, mettre à jour, dépanner |
| 🛠️ [`docs/PACKAGING_DEBIAN.md`](docs/PACKAGING_DEBIAN.md) | Construire le paquet, dépendances, compatibilité |
| 🖥️ [`docs/DESKTOP_INTEGRATION.md`](docs/DESKTOP_INTEGRATION.md) | Menu, instance unique, zone de notification, notifications, MPRIS, systemd, inotify |
| 🛡️ [`docs/UNINSTALLATION_AND_DATA_PRESERVATION.md`](docs/UNINSTALLATION_AND_DATA_PRESERVATION.md) | Désinstallation et préservation des données |
| 🔧 [`Musicotheque/README.md`](Musicotheque/README.md) | Documentation technique détaillée |
| ⚛️ [`Musicotheque/frontend/README.md`](Musicotheque/frontend/README.md) | Guide du frontend React/TypeScript |
| 🖥️ [`Musicotheque/desktop/README.md`](Musicotheque/desktop/README.md) | Guide du lanceur PySide6 + Qt WebEngine |

<div align="center">

---

🎶 *Fait pour écouter sa musique, pas pour la toucher.* 🎶

</div>

---

## 📜 Licence

Musicotekor est distribué sous **licence MIT** : voir [`LICENSE`](LICENSE).
Le catalogue hors ligne `Musicotheque/backend/culture/data/chansonor_catalog.json` contient des métadonnées éditoriales attribuées à [Chansonor](https://chansonor.swinux.ch/) : il n'est pas couvert par la licence MIT (détails dans [`debian/copyright`](debian/copyright)).
