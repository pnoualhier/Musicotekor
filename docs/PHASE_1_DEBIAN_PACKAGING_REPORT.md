# 📦 Phase 1 — Rapport : packaging Debian et intégration au bureau

> Date : 31/12/2026 · Machine : Debian 13.8 (noyau 6.12, amd64) · Tests d'installation : conteneurs `debian:trixie` vierges (Docker), **jamais sur le système hôte**.
> Règle suivie : un test n'est déclaré « réussi » que s'il a réellement été exécuté.

---

## A. État initial

**Architecture constatée** (conforme au code, pas seulement à la documentation) :
- `Musicotheque/backend/` : FastAPI + SQLite (WAL, SQLAlchemy 2, 5 migrations), Mutagen, watchdog, lecteur Core (`AudioPlayer`, moteurs vlc / qt / mpv / ffplay / null).
- `Musicotheque/frontend/` : React 19 + Vite 6, compilé dans `frontend/dist`, servi par le backend.
- `Musicotheque/desktop/main.py` : fenêtre PySide6 + Qt WebEngine qui lance le backend (sous-processus) puis l'affiche ; repli navigateur (`--browser`) ; mode `--backend-only`.
- Pas de `pyproject.toml` ; dépendances dans `backend/requirements.txt` et `desktop/requirements.txt`.

**Lancement initial** : `scripts/install.sh` (venv + `npm` + raccourci `~/.local/share/applications/musicotheque.desktop`), puis `scripts/launch.sh` → `.venv/bin/python -m desktop.main`.

**Données** : déjà XDG, sous le nom `musicotheque` : `~/.config/musicotheque/config.json`, `~/.local/share/musicotheque/musicotheque.db` (+ `backups/`), `~/.cache/musicotheque/covers`, `~/.local/state/musicotheque/logs`.

**Difficultés identifiées** :
1. Nom des dossiers `musicotheque` ≠ `musicotekor` demandé.
2. Aucune identité graphique (marque textuelle seulement) ; `.desktop` avec `Icon=audio-x-generic`.
3. Pas d'instance unique : un second lancement ouvrait une seconde fenêtre.
4. Pas de MPRIS, pas de zone de notification, pas de notifications.
5. Sauvegarde pré-migration **non bloquante** : la migration continuait sans filet si la sauvegarde échouait.
6. Debian 12 incompatible (SQLAlchemy 1.4, Pydantic 1, pas de PySide6) — vérifié dans un conteneur `debian:bookworm`.
7. Deux tests (`test_core_consolidation.py`, `test_scanner_and_metadata.py`) utilisaient les **vrais** dossiers XDG de l'utilisateur (cache des pochettes, journaux).
8. Le réseau Docker « bridge » de la machine n'a pas d'accès sortant (IPv6 seulement) : les conteneurs utilisent `--network host`.

## B. Modifications effectuées

### Fichiers créés

| Fichier | Rôle |
|---|---|
| `debian/control`, `rules`, `changelog`, `copyright`, `musicotekor.install`, `musicotekor.docs`, `source/format`, `source/options` | Paquet Debian natif (`dpkg-buildpackage`, debhelper 13, `dh_python3`) |
| `packaging/musicotekor` | Lanceur `/usr/bin/musicotekor` (vérifie l'installation, n'utilise que les bibliothèques Debian) |
| `packaging/musicotekor.desktop` | Entrée de menu |
| `packaging/musicotekor.service` | Service systemd **utilisateur** facultatif, non activé |
| `packaging/icons/musicotekor.svg`, `render_icons.py`, `hicolor/…` | Icône (créée : le dépôt n'en avait pas) en 16 → 512 px + SVG |
| `packaging/build-deb.sh`, `packaging/docker-build.sh` | Construction (Debian 13 / conteneur) |
| `packaging/tests/inspect-deb.sh`, `install-upgrade-remove.sh`, `run-container-tests.sh`, `gui-smoke.sh` | Tests du paquet |
| `Musicotheque/backend/player/mpris.py` | Pont MPRIS ↔ lecteur Core |
| `Musicotheque/backend/utils/instance_lock.py` | Un seul backend par base (`flock`) |
| `Musicotheque/desktop/integration.py` | Instance unique, notifications, préférences du bureau |
| `Musicotheque/tests/test_desktop_integration.py` | 16 tests |
| `docs/PACKAGING_DEBIAN.md`, `INSTALLATION_DEBIAN.md`, `DESKTOP_INTEGRATION.md`, `UNINSTALLATION_AND_DATA_PRESERVATION.md`, ce rapport | Documentation |

### Fichiers modifiés (justification)

| Fichier | Modification | Besoin |
|---|---|---|
| `backend/utils/paths.py` | Dossiers `musicotekor` ; **réutilisation sur place** des dossiers `musicotheque` existants ; `describe_paths()` sans effet de bord | XDG `musicotekor` sans déplacer de données |
| `backend/database/migrations/migrator.py` | Sauvegarde pré-migration **obligatoire** ; `MigrationError` explicite ; **`BEGIN` explicite** pour que chaque migration soit atomique | §9 : jamais de perte de données en mise à jour |
| `backend/main.py` | Verrou d'instance ; migrations vérifiées avant de servir (codes de sortie 3 / 4) ; observateurs de l'état du lecteur (WebSocket + MPRIS) ; MPRIS activé par le point d'entrée serveur uniquement | Instance unique, MPRIS, erreurs compréhensibles |
| `desktop/main.py` | Instance unique, zone de notification, menu **Options**, notifications, messages d'erreur au démarrage, `WM_CLASS`/`desktopFileName` = `musicotekor`, `--paths`, `--version` | Intégration au bureau (interface inchangée) |
| `backend/core/watcher.py` | Nom du fichier sysctl conseillé | Cohérence de la documentation |
| `backend/requirements.txt` | `dbus-fast` (facultatif à l'exécution) | Tests MPRIS en développement et en CI |
| `tests/conftest.py` | Fixture `autouse` : **aucun test n'accède aux vrais dossiers de l'utilisateur** ; MPRIS désactivé par défaut | Correction de la difficulté n° 7 |
| `.github/workflows/ci.yml` | Jobs `deb`, `deb-install`, `deb-gui` ; `dbus` pour les tests backend | §13 |
| `.gitignore` | Produits de construction Debian | — |

Rien n'a été modifié dans Culture, Discovery, le frontend ni le comportement du lecteur Core.

### Bogues réels trouvés et corrigés pendant la phase

| # | Constat | Preuve | Correction |
|---|---|---|---|
| 1 | Une migration en échec laissait ses tables à moitié créées : le pilote `sqlite3` n'ouvre pas de transaction avant un `CREATE`/`ALTER` | `test_failed_migration_is_rolled_back_and_backup_exists` échouait (table `half_done` restante) | `BEGIN` explicite dans le migrateur |
| 2 | Sauvegarde pré-migration non bloquante | lecture du code + `test_migration_never_runs_without_safety_backup` | Sauvegarde obligatoire, sinon aucune migration |
| 3 | `WM_CLASS = ("main.py", "Musicotekor")` : fenêtre non reliée à l'entrée du menu | `xprop` dans le test graphique | `argv[0] = "musicotekor"` |
| 4 | Des tests écrivaient dans `~/.cache/musicotheque` et `~/.local/state/musicotheque` de l'utilisateur (une purge de cache de test a vidé `~/.cache/musicotheque/covers`, qui ne contenait que des restes de tests précédents) | horodatage des fichiers | Isolation `autouse` ; vérifié : plus aucune écriture dans les dossiers réels |

### Dépendances

Voir [`PACKAGING_DEBIAN.md` §4](PACKAGING_DEBIAN.md#4-dépendances). Aucune dépendance Python téléchargée à l'installation ni au lancement ; aucune dépendance réseau.

### CI

`.github/workflows/ci.yml` (déclencheurs inchangés : push `main`, pull request, manuel ; `permissions: contents: read`) :
- `deb` (conteneur `debian:trixie`) : construit le paquet avec le `frontend/dist` du job frontend, **pytest à la construction contre les bibliothèques Debian**, inspection, artefact **`musicotekor-deb`** (14 jours) ;
- `deb-install` (conteneur vierge) : installation → utilisation → mise à jour → remove → réinstallation → purge ;
- `deb-gui` (conteneur vierge) : test graphique Xvfb.
Aucune GitHub Release n'est publiée automatiquement.

## C. Paquet Debian

| | |
|---|---|
| Nom | `musicotekor` |
| Version | `1.0.0` (paquet natif) |
| Architecture | `all` (aucun binaire compilé) — testé sur amd64 |
| Taille | 596 Kio (`.deb`), 3 215 Kio installés ; ≈ 530 paquets de dépendances sur un Debian 13 minimal (Qt 6 / WebEngine surtout) |
| SHA-256 (construction locale finale) | `bffee974f6ed96b890c2a70e4ab28deea876cc8a064faea3123cd6910013f14d` |
| Artefact | local : `dist-deb/musicotekor_1.0.0_all.deb` ; CI : artefact `musicotekor-deb` du workflow *CI* |
| Méthode | `dpkg-buildpackage -us -uc -b` (debhelper 13, `dh_python3`), via `packaging/build-deb.sh` ou `packaging/docker-build.sh` |

## D. Tests

| Test | Résultat | Détail |
|---|---|---|
| Suite backend existante + nouvelle (venv, Python 3.13.5) | ✅ **57 réussis**, 0 échec | 41 existants + 16 nouveaux |
| Suite backend **pendant la construction**, bibliothèques Debian 13 | ✅ **56 réussis, 1 ignoré** | ignoré : instance unique de la fenêtre (PySide6 n'est pas une dépendance de construction) — couvert par le test graphique |
| Frontend : `tsc`, Vitest, build | ✅ OK, 5/5, OK | inchangé |
| Construction du `.deb` | ✅ | conteneur `debian:trixie` |
| Structure, dépendances, absence de fichiers de développement, scripts de maintenance | ✅ **26/26** | `inspect-deb.sh` |
| Installation propre, commande, menu, icônes, backend local, accès bibliothèque | ✅ | `install-upgrade-remove.sh` |
| Mise à jour (données, réglages, playlists, musique conservés ; pas de réindexation) | ✅ | vers une version de test supérieure construite du même code |
| `apt remove` puis réinstallation (données retrouvées) | ✅ | |
| `apt purge` (données et musique intactes) | ✅ | **37/37** vérifications pour tout le scénario |
| Fenêtre, WM_CLASS, taille, plein écran, réduction/restauration, instance unique, MPRIS, fermeture et arrêt du backend, relance après `kill -9` | ✅ **22/22** | `gui-smoke.sh`, Xvfb + openbox, D-Bus privé |
| MPRIS ↔ lecteur Core, historique sans doublon | ✅ | D-Bus privé (`dbus-daemon`) |
| Notifications de piste | ✅ | faux service de notification sur D-Bus privé |
| Migration : sauvegarde obligatoire, échec atomique | ✅ | |
| Verrou backend libéré après plantage | ✅ | |
| CI GitHub (6 jobs dont `deb`, `deb-install`, `deb-gui`) | ✅ 6/6 | run 53043809034, voir §I |
| Zone de notification réelle (icône, menu) | ⏹️ **non exécuté** | Xvfb n'a pas de zone de notification ; seul le cas « absente → option grisée » est exercé |
| GNOME / KDE réels, Wayland, touches multimédias physiques, son réel | ⏹️ **non exécuté** | pas de session graphique ni de carte son dans les tests automatisés : validation manuelle |
| Mise à jour depuis une **version publiée antérieure** | ⏹️ **non exécuté** | il n'en existe pas (premier paquet) ; simulée avec une version supérieure construite du même code |
| Debian 12 | ❌ **non pris en charge** | dépendances trop anciennes (vérifié) |
| `lintian` | ⏹️ **non exécuté** | non installé sur la machine (pas de modification du système hôte) |

## E. Préservation des données

| | |
|---|---|
| Base | `~/.local/share/musicotekor/musicotheque.db` (ou `~/.local/share/musicotheque/` si ce dossier existe déjà) |
| Configuration | `~/.config/musicotekor/config.json` (+ `desktop.json`) |
| Mise à jour | seuls `/usr/...` sont remplacés ; migration éventuelle au premier lancement, **après sauvegarde obligatoire**, atomique |
| `apt remove` | supprime `/usr/bin/musicotekor`, `/usr/lib/musicotekor`, `.desktop`, icônes, documentation, unité utilisateur ; **aucune donnée personnelle** |
| `apt purge` | identique : le paquet n'a ni fichier `/etc`, ni script `postrm` |
| Fichiers musicaux | jamais lus en écriture, déplacés, copiés ou supprimés par l'installation, la mise à jour ou la désinstallation (sommes SHA-256 identiques à chaque étape du test) |

## F. Fonctionnalités desktop

| Opérationnelles (vérifiées) | Partiellement opérationnelles | Non implémentées | Environnement particulier requis |
|---|---|---|---|
| Menu, icônes, lanceur, instance unique, fenêtre (taille, plein écran, réduction/restauration, fermeture), arrêt propre du backend, MPRIS (lecture/pause/reprise/suivant/précédent/arrêt, métadonnées, état), notifications, service utilisateur facultatif, mode navigateur | MPRIS : `LoopStatus`/`Shuffle` en lecture seule ; pochette par URL HTTP locale | MPRIS `TrackList`, `OpenUri`, `Raise`, `Quit` ; ouverture de fichiers depuis le gestionnaire de fichiers (non pertinente) | Zone de notification (KDE/Xfce, ou GNOME + AppIndicator) ; mise au premier plan sous Wayland ; touches multimédias physiques |

## G. Points restant à traiter (constatés)

1. **Licence** : le dépôt n'en a pas ; `debian/copyright` l'indique. À choisir par l'auteur avant toute diffusion.
2. **Mainteneur** : `debian/control` et `debian/changelog` utilisent une adresse de remplacement (`maintainers@musicotekor.invalid`) à remplacer par l'auteur.
3. **Validation manuelle** sur un vrai bureau : zone de notification, GNOME/KDE, Wayland, touches multimédias, son réel.
4. `~/.cache/musicotheque` et `~/.local/state/musicotheque` existent sur la machine de développement (créés par d'anciens tests) : l'application les réutilise comme dossiers « anciens ». Sans conséquence ; l'utilisateur peut les supprimer s'il le souhaite.

## H. Conclusion

**Phase 1 : terminée — validée automatiquement, sous réserve de la validation manuelle sur un vrai bureau** (point G.3). La CI distante est verte (§I).
Tous les critères de la section 16 vérifiables automatiquement sont remplis : paquet réel, installable sur Debian 13, dépendances gérées, menu, lanceur, backend local, fenêtre desktop, mode navigateur conservé, données conservées en mise à jour / remove / purge, musique intacte, tests existants verts, CI qui construit le paquet, documentation complète.

## Commandes

```bash
# Construire
packaging/docker-build.sh                         # conteneur Debian 13 → dist-deb/
packaging/build-deb.sh                            # directement sur Debian 13 (voir PACKAGING_DEBIAN.md)
# Installer / mettre à jour
sudo apt install ./dist-deb/musicotekor_1.0.0_all.deb
# Lancer
musicotekor            # ou le menu « Musicotekor » ; musicotekor --browser ; musicotekor --paths
# Désinstaller (données conservées dans les deux cas)
sudo apt remove musicotekor
sudo apt purge musicotekor
# Tester le paquet sans toucher au système
packaging/tests/inspect-deb.sh dist-deb/musicotekor_1.0.0_all.deb
packaging/tests/run-container-tests.sh dist-deb/musicotekor_1.0.0_all.deb dist-deb/<version_supérieure>.deb
```

## I. CI distante

Exécution réelle observée : run [53043809034](https://github.com/pnoualhier/Musicotekor/actions/runs/53043809034), commit `3d8af02` — **✅ succès, 6 jobs sur 6**.

| Job | Résultat |
|---|---|
| Frontend (Node 22) | ✅ `tsc`, Vitest **5 passed**, build |
| Backend Python 3.11 | ✅ **56 passed, 1 skipped** (instance unique de la fenêtre : PySide6 absent de ce job) |
| Backend Python 3.13 | ✅ **56 passed, 1 skipped** (idem) |
| Paquet Debian — construction (`debian:trixie`) | ✅ pytest à la construction **56 passed, 1 skipped** ; inspection OK ; paquet 600 Kio, 3 218 Kio installés |
| Paquet Debian — installation → purge (conteneur vierge) | ✅ **37 réussis, 0 échec** |
| Paquet Debian — test graphique Xvfb | ✅ **22 réussis, 0 échec** |

Artefacts publiés : `musicotekor-deb` (le paquet, 14 jours), `gui-screenshot`, rapports JUnit. Aucune GitHub Release créée.
