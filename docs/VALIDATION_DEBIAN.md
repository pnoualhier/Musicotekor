# ✅ Validation Debian — Musicotekor / Musicothèque

> Rapport de la mission de stabilisation (30 et 31/12/2026).
> Seuls les résultats **réellement exécutés** figurent comme validés. Ce qui n'a pas pu l'être est indiqué explicitement.

---

## 1. 🖥️ Environnement

| Élément | Version |
|---|---|
| Système | Debian **13.8** (trixie), noyau 6.12.122+deb13-amd64 |
| Python | **3.13.5** (`Musicotheque/.venv`, créé par `install.sh`) |
| Node.js / npm | **22.24.0** / **10.9.9** |
| ffmpeg / ffplay | 7.1.6 |
| VLC / libvlc | 3.0.24 |
| Paquets Python clés | fastapi 0.170.8 · starlette 1.11.2 · SQLAlchemy 2.1.10 · mutagen 1.48.1 · watchdog 6.0.0 · pytest 8.4.2 · httpx 0.29.0 · PySide6 6.12.1 · python-vlc 3.0.21203 |
| Paquets frontend clés | React 19 · TypeScript 5 · Vite 6 · Tailwind 4 · Vitest 3.2.7 |

Données de test : uniquement des **répertoires temporaires** (`pytest` `tmp_path`), une **base SQLite temporaire** par test et des **fichiers audio générés par ffmpeg**. Aucune bibliothèque musicale personnelle n'a été utilisée.

---

## 2. ▶️ Commandes exécutées

```bash
cd Musicotheque
./scripts/install.sh --all          # venv, dépendances, python-vlc, PySide6, npm install + build
./scripts/run_tests.sh              # pytest -v tests/
cd frontend
npm run lint                        # tsc --noEmit
npx vitest run                      # tests frontend
npm run build                       # tsc --noEmit && vite build
```

---

## 3. 📊 Résultats de la dernière exécution (31/12/2026)

| Suite | Réussis | Échoués | Ignorés |
|---|---|---|---|
| 🐍 `pytest` — 10 fichiers, 41 tests | **41** | 0 | 0 |
| ⚛️ `npm run lint` (TypeScript) | ✅ | — | — |
| 🧪 Vitest — 1 fichier, 5 tests | **5** | 0 | 0 |
| 📦 `npm run build` | ✅ | — | — |

Détail backend :

| Fichier | Tests | Domaine |
|---|---|---|
| `test_scanner_and_metadata.py` | 4 | Core — scan, exclusions, symlinks, permissions, annulation, métadonnées en lecture seule |
| `test_database_and_indexer.py` | 3 | Core — SQLite, migrations idempotentes, indexation initiale/incrémentale/complète, manquants, doublons |
| `test_watcher_and_drives.py` | 3 | Core — Watchdog (create/modify/move/delete), stabilité d'écriture, disque externe déconnecté/reconnecté |
| `test_player_and_api.py` | 3 | Core — file d'attente, aléatoire/répétition, moteurs, API & sécurité |
| `test_mission2_integration.py` | 3 | Core — favoris, pochettes, file hydratée, service `frontend/dist`, lanceur desktop |
| `test_core_consolidation.py` | 6 | Core — sauvegarde/restauration, reliaison, cache de pochettes, doublons, `restore_queue`, garde de l'éditeur de tags |
| `test_tag_policy.py` | 4 | Core — **politique des tags** : scan sans modification, seuls les champs envoyés écrits, total de pistes conservé, fichier protégé → 403, fichier absent → 404 |
| `test_culture_module.py` | 3 | Culture — import Chansonor réel et idempotent, droits médias, absence de paroles, rapprochement, multi-versions, ambiguïté, confirmation manuelle |
| `test_discovery_module.py` | 6 | Discovery — significativité des écoutes, bibliothèque vide, historique/stats, playlists intelligentes, radios, recommandations, jeux |
| `test_cross_module_integration.py` | 6 | **Raccordements** — scénarios A, B, C, D, persistance après redémarrage, exception du blind test |

Avertissements non bloquants : `StarletteDeprecationWarning` (httpx + `starlette.testclient`) ; bundle JS de 587 kB (> 500 kB) au build Vite.

---

## 4. 🐛 Problèmes découverts et corrections

| # | Problème constaté | Type | Correction | Preuve |
|---|---|---|---|---|
| 1 | `./scripts/install.sh` → « Permission non accordée » : scripts en mode `100644` dans Git | Configuration | Scripts passés en `100755` | `install.sh --all` → exit 0 |
| 2 | Collecte pytest interrompue : import de `backend.player.null_engine` (inexistant) | Test | Import vers `backend.player.engine_factory` | collecte OK |
| 3 | **Écritures Culture/Discovery jamais enregistrées** : 19 blocs `db.session()` sans `write=True` (pas de `commit()`) | **Code** | `write=True` sur les 19 blocs | sans correctif : 8 échecs (puis 4 dans les tests de raccordement) ; avec : 0 |
| 4 | Tests Culture/Discovery écrits contre d'autres fixtures (`year=`, `duration_sec=`, `root`) | Test | Alias rétrocompatibles dans `conftest.py` | — |
| 5 | `get_applied_versions(db)` au lieu de `db.engine` ; `.count()` sur un `set` ; URL `/matching/run` | Test | Corrigés ; idempotence vérifiée par comptage SQL (assertion renforcée) | — |
| 6 | Éditeur de tags : 11 champs envoyés à chaque fois, champ vide = suppression du tag | **Code** | Seuls les champs modifiés sont envoyés ; récapitulatif « avant → après » | Vitest 5/5 |
| 7 | Fichier protégé en écriture → `MutagenError` non interceptée (**500**) | **Code** | Vérification `os.access` + conversion en `PermissionError` (**403**, message clair) ; autres échecs → `TagWriteError` (500 explicite) | `test_tag_policy` |
| 8 | Modifier le n° de piste/disque écrasait le total (`3/12` → `4`) en MP3/Vorbis/MP4 | **Code** | Total existant conservé (`4/12`) | `test_tag_policy` |
| 9 | Lecture lancée depuis Culture enregistrée avec la source `library` | **Code** (raccordement) | Les vues Culture passent `source: 'culture_discovery'` (valeur déjà utilisée par le filtre de l'historique) | build OK ; scénario A |

Aucun test n'a été désactivé, aucune assertion n'a été affaiblie.

---

## 5. 🔗 Raccordements vérifiés (objectif 4)

| Raccordement | Vérification | Résultat |
|---|---|---|
| Culture → Core | Fiche chanson → `local_matches` → lecture par le lecteur Core (`POST /api/player/play`) | ✅ scénario A |
| Core → Discovery | Fin réelle de piste (moteur `null` en temps réel) → **une seule** entrée d'historique, `completed`, significative, source conservée | ✅ scénarios A et C |
| Discovery → Core | Radio → pistes `present` uniquement → file d'attente Core identique → `suivant` | ✅ scénario B |
| File d'attente ≠ écoute | `queue/add` ne crée aucune entrée d'historique ; une écoute interrompue immédiatement est non significative | ✅ scénario B |
| Core → Culture | Piste locale → informations Culture via la recherche transversale ; piste Core sans champ éditorial, genre local conservé ; fiche Culture sans chemin de fichier | ✅ scénario C |
| Données incomplètes | Discovery vide, piste sans correspondance Culture lisible, album sans pochette (404 + détail OK), playlist avec fichier disparu (`missing`, lecture refusée en 4xx avec message) | ✅ scénario D |
| Persistance | Après redémarrage : catalogue, liens, historique, playlist intelligente, radio, note | ✅ |
| Blind test (exception conservée, décision du 31/12/2026) | Génération, extrait lu par HTTP Range (206) comme le fait `<audio>`, réponse : lecture Core en cours, file, historique et compteurs **inchangés** | ✅ `test_blind_test_exception_does_not_touch_core_player_or_history` |
| Interface | Les vues Discovery passent leurs sources (`radio`, `smart_playlist`, `recommendation`, `history`, `culture_discovery`) ; aucune n'écrit l'historique directement (pas de double comptage) | ✅ lecture du code |

---

## 6. ⚠️ Limites de cette validation

| Non validé automatiquement | Raison | Validation à faire |
|---|---|---|
| Sortie audio réelle (`vlc`, `qt`, `mpv`, `ffplay`) | Les tests utilisent le moteur `null` (pas de carte son en CI) | Manuelle : `./scripts/launch.sh`, Paramètres → Lecture audio, lire un titre avec chaque moteur |
| Fenêtre PySide6 / Qt WebEngine | Nécessite une session graphique | Manuelle : `./scripts/launch.sh` (menus, ajout de dossier, fermeture propre) |
| Rendu des écrans React (états de chargement, erreurs, écrans vides) | Pas de tests de composants (jsdom/Testing Library) ni E2E | Manuelle, ou Playwright plus tard |
| Python 3.11 (Debian 12) | Non installé sur cette machine | Couvert par la CI (matrice 3.11 / 3.13) |

---

## 7. 🔁 Intégration continue

Workflow : [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) — `push` sur `main`, `pull_request`, déclenchement manuel ; permissions `contents: read`.

| Job | Étapes |
|---|---|
| Frontend (Node 22) | `npm ci` → `npm run lint` → Vitest (rapport JUnit) → `npm run build` → artefact `frontend-dist` |
| Backend (Python 3.11 et 3.13) | ffmpeg → `pip install -r backend/requirements.txt` → récupération de `frontend-dist` → `pytest` (rapport JUnit), moteur `null` |

Résultat de l'exécution distante : voir §8 (✅ vert sur Python 3.11 et 3.13).

## 8. 📡 Résultat de la CI distante

Exécution observée réellement (`gh run watch`) :

| Run | Commit | Job | Résultat |
|---|---|---|---|
| [53026648894](https://github.com/pnoualhier/Musicotekor/actions/runs/53026648894) | `9433162` | Frontend (Node 22) | ✅ `npm ci`, `tsc`, **Vitest 5 passed**, build |
| | | Backend Python **3.11** | ✅ **40 passed**, 0 skipped (18,5 s) |
| | | Backend Python **3.13** | ✅ **40 passed**, 0 skipped (14,6 s) |

0 test ignoré en CI : le build `frontend-dist` est bien transmis au job backend, donc le test du service statique s'exécute.

Annotation GitHub sur ce run : les actions `@v4` ciblent Node 20, déprécié. Le commit suivant passe à `actions/checkout@v7`, `setup-node@v7`, `setup-python@v7`, `upload-artifact@v7`, `download-artifact@v8` (dernières versions publiées, toutes en `node24`, entrées utilisées vérifiées dans leur `action.yml`). Le résultat de ce run est visible dans l'onglet **Actions** et via le badge CI du README.
