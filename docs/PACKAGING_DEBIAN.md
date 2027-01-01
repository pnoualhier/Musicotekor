# 📦 Packaging Debian — Musicotekor

> Comment le paquet `musicotekor` est construit, ce qu'il contient et pourquoi.
> Installation : [`INSTALLATION_DEBIAN.md`](INSTALLATION_DEBIAN.md) · Données : [`UNINSTALLATION_AND_DATA_PRESERVATION.md`](UNINSTALLATION_AND_DATA_PRESERVATION.md).

---

## 1. Stratégie

| Choix | Décision | Raison |
|---|---|---|
| Format | Paquet Debian **natif** (`debian/`, `3.0 (native)`), construit avec `dpkg-buildpackage` + debhelper 13 + `dh_python3` | Outils standard, maintenable, installable avec `apt install ./…deb` |
| Bibliothèques Python | **Paquets Debian** (`python3-fastapi`, `python3-sqlalchemy`, `python3-pyside6.*`…), déclarés dans `Depends` | Mises à jour de sécurité par APT, rien n'est téléchargé au premier lancement, pas d'environnement pip embarqué |
| Frontend | Compilé **avant** le paquet (`npm ci && npm run build`) ; seul `frontend/dist` est installé | Pas de Node.js à l'exécution ; l'interface fonctionne hors ligne |
| Architecture | **`all`** | Code Python et ressources web, aucun binaire compilé : le même paquet sert à toutes les architectures ayant les dépendances (testé sur amd64) |
| Données utilisateur | Jamais dans le paquet : uniquement dans les dossiers XDG de chaque utilisateur, créés par l'application elle-même | Une mise à jour ou une désinstallation ne peut pas les toucher |
| Scripts de maintenance | **Aucun script écrit à la main.** Seuls ceux générés par `dh_python3` (compilation/suppression du bytecode de `/usr/lib/musicotekor`) | Rien ne s'exécute dans `$HOME`, aucun `postrm` |

## 2. Compatibilité (vérifiée)

| | Debian 13 « trixie » | Debian 12 « bookworm » |
|---|---|---|
| Python | 3.13.5 ✅ | 3.11.2 |
| python3-fastapi / starlette | 0.115.11 / 0.46.1 ✅ | 0.92 / 0.26 |
| python3-sqlalchemy | 2.0.40 ✅ | **1.4.46 ❌** (le code exige SQLAlchemy 2) |
| python3-pydantic | 2.10.6 ✅ | **1.10.4 ❌** (le code exige Pydantic 2) |
| python3-pyside6 (Qt WebEngine) | 6.8.2 ✅ | **absent ❌** |
| python3-vlc / mpv / ffmpeg | 3.0.21203 / 0.40 / 7.1.6 ✅ | — |
| python3-dbus-fast (MPRIS) | 2.44 ✅ | — |

➡️ **Version minimale : Debian 13 (trixie).** Debian 12 n'est pas prise en charge par ce paquet : il faudrait embarquer un environnement pip complet (PySide6 compris, plusieurs centaines de Mo), ce qui a été écarté.
Architecture testée : **amd64**. Les autres architectures (arm64…) devraient fonctionner si les dépendances existent, **sans que cela ait été vérifié**.

La suite de tests (`pytest`) est exécutée **pendant la construction**, contre les bibliothèques Debian réelles (et non celles d'un environnement de développement).

## 3. Contenu du paquet

```
/usr/bin/musicotekor                          lanceur (script shell)
/usr/lib/musicotekor/backend/                 backend FastAPI (Core, Culture, Discovery, MPRIS)
/usr/lib/musicotekor/desktop/                 fenêtre PySide6, instance unique, zone de notification
/usr/lib/musicotekor/frontend/dist/           interface React compilée
/usr/lib/musicotekor/config/config.json       modèle de configuration (copié au premier lancement)
/usr/share/applications/musicotekor.desktop   entrée du menu
/usr/share/icons/hicolor/{16…512}/apps/       icônes PNG + scalable/apps/musicotekor.svg
/usr/lib/systemd/user/musicotekor.service     service utilisateur FACULTATIF (jamais activé)
/usr/share/doc/musicotekor/                   README, CHANGELOG, guides, copyright
```

Exclus : tests, `scripts/` de développement, sources TypeScript, `node_modules`, `.venv`, `__pycache__`, `requirements.txt` (vérifié par `packaging/tests/inspect-deb.sh`).

## 4. Dépendances

| Champ | Paquets | Pourquoi |
|---|---|---|
| `Depends` | python3, python3-fastapi (≥ 0.110), python3-starlette, python3-uvicorn, python3-websockets, python3-pydantic (≥ 2), python3-sqlalchemy (≥ 2.0), python3-mutagen (≥ 1.45), python3-watchdog (≥ 4) | Backend (chaque import est vérifié par `test_every_runtime_import_is_a_declared_debian_dependency`) |
| `Depends` | python3-pyside6.qtcore, qtgui, qtwidgets, qtnetwork, qtwebenginecore, qtwebenginewidgets | Fenêtre de bureau, instance unique (QtNetwork) |
| `Depends` | `python3-vlc \| mpv \| ffmpeg` | Au moins un moteur audio réel (sinon le lecteur serait muet) |
| `Recommends` | python3-vlc, vlc-plugin-base, python3-dbus-fast | Moteur recommandé ; MPRIS et notifications (facultatifs : sans eux l'application fonctionne) |
| `Suggests` | mpv, python3-pyside6.qtmultimedia | Moteurs alternatifs |
| Construction | debhelper-compat (= 13), dh-python, python3 ; pour les tests (`<!nocheck>`) : pytest, httpx, ffmpeg, dbus-daemon, python3-dbus-fast et les dépendances backend | Tests exécutés à la construction |

Une installation complète sur un Debian 13 minimal (conteneur `debian:trixie`) installe environ **530 paquets**, essentiellement Qt 6 / Qt WebEngine.

## 5. Construire le paquet

### Sur Debian 13

```bash
sudo apt install dpkg-dev debhelper dh-python nodejs npm
sudo apt build-dep ./              # dépendances de construction et de test (debian/control)
packaging/build-deb.sh             # npm ci + build, puis dpkg-buildpackage (tests inclus)
packaging/build-deb.sh --nocheck   # sans la suite de tests
```

### Dans un conteneur (sans rien installer sur la machine)

```bash
packaging/docker-build.sh               # à partir du dernier commit (git archive)
packaging/docker-build.sh --worktree    # à partir de la copie de travail
```

Résultat : `dist-deb/musicotekor_<version>_all.deb` (+ `.buildinfo`, `.changes`).

> Le réseau Docker « bridge » n'étant pas fonctionnel sur toutes les machines, les scripts utilisent `--network host` (variable `MUSICOTEKOR_DOCKER_NETWORK` pour changer).

### Vérifier

```bash
packaging/tests/inspect-deb.sh dist-deb/musicotekor_1.0.0_all.deb       # structure, dépendances, scripts
packaging/tests/run-container-tests.sh ANCIEN.deb NOUVEAU.deb           # installation → purge (conteneur vierge)
```

## 6. Fichiers `debian/`

| Fichier | Rôle |
|---|---|
| `control` | Métadonnées, dépendances d'exécution et de construction |
| `rules` | `dh` + `dh_python3 /usr/lib/musicotekor` ; vérifie la présence de `frontend/dist` ; lance `pytest` ; **n'active pas** le service utilisateur (`override_dh_installsystemduser` vide) |
| `musicotekor.install` | Ce qui est copié et où |
| `musicotekor.docs` | Documentation installée |
| `changelog` | Version du paquet (source de vérité de la version Debian) |
| `copyright` | Licence **MIT** (`Expat`, comme `LICENSE`) ; le catalogue Chansonor est listé à part (données tierces, hors MIT) |
| `source/format`, `source/options` | Paquet natif ; exclusions `.git`, `.venv`, `node_modules`… |

## 7. Publier une nouvelle version

1. Mettre à jour la version partout : `Musicotheque/backend/__init__.py` (`__version__` **et** `__release_date__`, affichée dans l'écran **Système**), `Musicotheque/frontend/package.json` et `package-lock.json`, entrée en tête de `debian/changelog` (même version, même date), `CHANGELOG.md`. `tests/test_system_info.py` vérifie que les quatre concordent.
2. Si le schéma change : nouvelle migration dans `backend/database/migrations/` (jamais de modification d'une migration existante).
3. Pousser : la CI construit, inspecte et teste le paquet ; il est téléchargeable dans l'onglet **Actions** (artefact `musicotekor-deb`, 14 jours).
4. **Aucune GitHub Release n'est créée automatiquement** : la publication reste une décision manuelle, après validation. Procédure suivie pour v1.0.0 et v1.0.1 : attendre que **tous** les jobs de la CI soient verts sur le commit à publier ; télécharger l'artefact (`gh run download <run> --name musicotekor-deb`) ; le réinspecter (`packaging/tests/inspect-deb.sh`) ; calculer `sha256sum` ; `gh release create vX.Y.Z --target <SHA complet du commit> musicotekor_X.Y.Z_all.deb musicotekor_X.Y.Z_all.deb.sha256`.

## 8. Reproductibilité

`dpkg-buildpackage` fixe `SOURCE_DATE_EPOCH` à partir de `debian/changelog` et `dh_strip_nondeterminism` normalise les fichiers ; les icônes sont des fichiers versionnés (régénérables avec `packaging/icons/render_icons.py`). La reproductibilité bit à bit **n'a pas été mesurée** (pas de `reprotest`).
