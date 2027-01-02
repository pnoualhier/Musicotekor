# 📝 Changelog

Toutes les modifications notables de ce projet sont documentées ici.

Format inspiré de [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/), versionnage [SemVer](https://semver.org/lang/fr/).

---

> Les trois sections « Non publié » ci-dessous formeront la prochaine version. La dernière publiée est la **1.0.2**.

## [Non publié] — 📱 Accès depuis le téléphone

#### ✨ Ajouté
- **Écouter depuis un téléphone** du même réseau Wi-Fi, ou s'en servir de télécommande. Désactivé par défaut ; association par QR code ou par code ; actions limitées. Voir [`docs/PHONE_ACCESS.md`](docs/PHONE_ACCESS.md).
- **« Écouter ici »** : le son passe de l'ordinateur au téléphone, avec la même file et le même historique. Il revient sur l'ordinateur, en pause, si la page se ferme.
- **Téléphones associés** : liste dans les Paramètres, retrait immédiat.
- **Affichage adapté aux écrans étroits** : menu repliable, barre de lecture compacte, listes sans débordement.

#### 🐛 Corrigé
- Le navigateur pouvait garder une ancienne page d'entrée après une mise à jour.
- Une page qui ne répondait plus pouvait retarder les autres.

#### 🔒 Sécurité
- Le serveur habituel reste sur `127.0.0.1`. L'accès passe par une seconde entrée, port 8766, ouverte seulement s'il est activé. Échanges non chiffrés : à réserver à un réseau de confiance.

#### ⚠️ Pas encore essayé
- Un vrai téléphone, un iPhone, l'écoute écran verrouillé.

#### 📝 Documentation
- Point de reprise et liste complète des étapes suivantes dans [`CONTEXT.md`](CONTEXT.md#6--ce-quil-reste-à-faire) ; README complété.
- Conseil corrigé : si le port 8765 est occupé, utiliser 8770, car 8766 sert au téléphone.

---

## [Non publié] — 🎛️ Phase 3

#### ✨ Ajouté
- **Égaliseur** 10 bandes avec profils (VLC, mpv, FFplay). À plat ou désactivé, aucun filtre n'est posé.
- **Playlists intelligentes** : 22 critères, comparaisons, ET, OU, groupes, tri, limite jusqu'à 5 000, aperçu pendant la saisie.
- **Étoiles, tags personnels et annotations**, sur un morceau ou une sélection. Jamais écrits dans les fichiers audio.
- **Statistiques et historique** : période libre, recherche, tri, export CSV et JSON.
- **Apparence** : thème du système, trois couleurs, taille, densité, colonnes.
- **Anglais** : interface, messages, exports et menus de la fenêtre.
- **Son dans le navigateur** : nouveau moteur au choix, avec la même file et le même historique.
- **MPRIS** : ramener la fenêtre (`Raise`) et liste des morceaux autour de celui en cours (`TrackList`).

#### 🐛 Corrigé
- Un morceau présent deux fois dans la file la faisait tourner en boucle.
- Le thème était oublié à chaque fermeture de la fenêtre de bureau.
- Dates affichées avec 1 h ou 2 h de retard ; écoutes d'après minuit comptées la veille.
- Le volume affiché pouvait revenir à une ancienne valeur.
- Des règles de playlist illisibles sélectionnaient toute la bibliothèque.
- Une valeur `NaN` envoyée à l'API donnait une erreur 500.
- Les tags modifiés du morceau en cours n'apparaissaient pas dans le lecteur.

#### 🗄️ Base de données
- Migration **008** (un cache sur la présence de paroles). Sauvegarde automatique avant la mise à jour.

Rapport : [`docs/PHASE_3_FINAL_REPORT.md`](docs/PHASE_3_FINAL_REPORT.md).

## [Non publié] — 🎚️ Phase 2

#### ✨ Ajouté
- **Playlists M3U / M3U8** : import et export, avec rapport des morceaux non retrouvés.
- **Fichiers absents** : liste et purge manuelle confirmée. Aucun fichier musical n'est supprimé.
- **Raccourcis clavier**, **sélection multiple** et navigation au clavier dans les listes.
- **Images d'artistes** locales ou choisies, **paroles** synchronisées ou simples, informations **ReplayGain**.
- **Normalisation** par morceau ou par album, **enchaînement sans blanc**, **fondu** de 1 à 12 s (VLC).
- **MPRIS** : aléatoire et répétition modifiables, position suivie après chaque déplacement.
- **Recherche plein texte** sans accents, à plusieurs mots, par champ, triée par pertinence.
- Listes de toute taille : plus de coupure à 500 morceaux, 100 000 morceaux testés.

#### 🐛 Corrigé
- Accueil de Discovery en erreur 500 sur une bibliothèque jamais écoutée.
- mpv ne détectait pas la fin d'un morceau ; VLC restait bloqué sur un fichier illisible ; le moteur Qt, muet dans le backend, n'est plus proposé.
- Un moteur audio désinstallé empêchait le démarrage.
- Copier beaucoup de fichiers d'un coup saturait la surveillance des dossiers (200 fichiers : de plus de 40 s à 3,2 s).
- Contrastes, libellés et focus ; curseur de volume qui débordait.

#### 🗄️ Base de données
- Migrations **006** et **007** (caches et index seulement). Sauvegarde automatique avant la mise à jour.

Rapport : [`docs/PHASE_2_FINAL_REPORT.md`](docs/PHASE_2_FINAL_REPORT.md).

## [1.0.2] — 2027-01-01 — ℹ️ Écran « Système »

### ℹ️ Écran « Système » (01/01/2027)

#### ✨ Ajouté
- Nouvelle entrée **Système** dans le menu : **version installée**, **date de sortie**, type d'installation (paquet Debian ou copie de développement), emplacement du programme, système, Python, moteur audio, configuration et base de données.
- **« Vérifier les mises à jour »** : lit la dernière release publiée sur GitHub et indique « à jour » ou « nouvelle version disponible », avec le lien de la release et la commande `apt`. **Date de la dernière vérification** conservée (`~/.local/state/musicotekor/update_check.json`) ; sans connexion, message clair et dernier résultat connu conservé. Uniquement sur clic, aucune donnée personnelle envoyée, rien n'est téléchargé ni installé.
- API : `GET /api/system/info`, `POST /api/system/check-updates` (protégée par la vérification d'origine comme les autres écritures).
- Fenêtre desktop : les liens `https` cliqués s'ouvrent dans le navigateur du système (avant : rien ne se passait).

#### 🐛 Corrigé
- **Backend orphelin** : un arrêt du lanceur pendant le démarrage (SIGTERM, fermeture de session) pouvait laisser le backend tourner. Reproduit (2 fois sur 3) puis corrigé ; c'était la cause de l'échec intermittent du test d'installation vu en CI le 31/12/2026.

#### ✅ Vérifié (01/01/2027)
- `pytest` local **71 passed** (dont `test_system_info.py`, 11, et `test_launcher_signals.py`, 3, répété 15 fois) · `tsc` OK · Vitest **8 passed** · build OK.
- Écran vérifié dans l'application (navigateur intégré, dossiers de test) : vraie vérification auprès de GitHub → « Musicotekor est à jour » ; affichage « nouvelle version disponible » simulé.
- Paquet (conteneurs `debian:trixie`) : construction 70 passed + 1 ignoré · inspection 26/26 · **mise à jour depuis la v1.0.1 publiée** → `purge` **41/41** (dont écran Système et « aucune vérification sans clic ») · test graphique **22/22**.


## [1.0.1] — 2026-12-31 — 📜 Licence MIT

### 📜 Licence
- Le projet est désormais distribué sous **licence MIT** (`LICENSE`). `debian/copyright` passe en `Expat` ; le catalogue hors ligne Chansonor (`chansonor_catalog.json`) y est listé à part, comme donnée tierce non couverte par la licence MIT.

### 🔄 Modifié
- Version alignée en **1.0.1** : backend (`__version__`), frontend (`package.json`), paquet Debian (`debian/changelog`).
- Test d'installation : l'arrêt du backend est un contrôle à part entière (30 s maximum), avec temps mesuré et diagnostic en cas d'échec (39 contrôles au lieu de 37).
- `docs/PACKAGING_DEBIAN.md` : procédure de publication manuelle d'une release.

> 🏷️ Le tag **v1.0.0** (commit `e2c889f`, première GitHub Release, paquet de la Phase 1) regroupe tout ce qui figure ci-dessous jusqu'à la Mission 2 ; la 1.0.1 y ajoute la licence.


### 📦 Phase 1 — Paquet Debian et intégration au bureau (31/12/2026)

#### ✨ Ajouté
- 📦 **Paquet Debian natif** `musicotekor_1.0.0_all.deb` (`debian/`, debhelper 13, `dh_python3`) : `sudo apt install ./musicotekor_1.0.0_all.deb`. Dépendances = paquets Debian 13 (FastAPI, SQLAlchemy 2, PySide6/Qt WebEngine, VLC…), frontend précompilé, aucune dépendance téléchargée au lancement. La suite `pytest` tourne pendant la construction contre les bibliothèques Debian.
- 🚀 Lanceur **`musicotekor`** (`--browser`, `--backend-only`, `--paths`, `--version`), entrée de menu **Musicotekor**, **icône** créée pour l'occasion (16 → 512 px + SVG ; le dépôt n'en avait pas).
- 🔒 **Instance unique** : un second lancement restaure la fenêtre existante ; un seul backend par base SQLite. Verrous `flock` libérés par le noyau après un plantage.
- 🔔 **Zone de notification** (titre, lecture/pause, précédent, suivant, afficher, quitter) et option « réduire dans la zone de notification » (désactivée par défaut, grisée si le bureau n'en a pas) ; **notifications** de changement de piste désactivables (menu **Options**).
- 🎛️ **MPRIS** (`org.mpris.MediaPlayer2.musicotekor`) : touches multimédias et panneaux média pilotent le **lecteur Core** (lecture, pause, suivant, précédent, arrêt, position, volume, métadonnées, pochette).
- ⚙️ Service **systemd utilisateur** facultatif (`systemctl --user enable --now musicotekor.service`), jamais activé par le paquet.
- 🔁 CI : jobs `deb` (construction, tests Debian, inspection, artefact `musicotekor-deb`), `deb-install` (installation → mise à jour → remove → purge en conteneur vierge), `deb-gui` (fenêtre Qt sous Xvfb).
- 🧪 `tests/test_desktop_integration.py` (16 tests) et `packaging/tests/` (inspection 26/26, installation → purge 37/37, graphique 22/22).
- 📚 `docs/PACKAGING_DEBIAN.md`, `INSTALLATION_DEBIAN.md`, `DESKTOP_INTEGRATION.md`, `UNINSTALLATION_AND_DATA_PRESERVATION.md`, `PHASE_1_DEBIAN_PACKAGING_REPORT.md` ; section « Installation sur Debian » du README.

#### 🔄 Modifié
- 📁 Dossiers XDG renommés **`musicotekor`** ; les dossiers `musicotheque` existants sont **réutilisés sur place** (rien n'est déplacé).
- 🗄️ Migrations : la sauvegarde préalable est désormais **obligatoire** (sinon aucune migration) et l'échec produit un message explicite (migration en cause, sauvegarde disponible).

#### 🐛 Corrigé
- 🗄️ **Migration en échec à moitié appliquée** : le pilote `sqlite3` validait immédiatement les `CREATE`/`ALTER` ; chaque migration est maintenant atomique (`BEGIN` explicite).
- 🪟 La fenêtre s'annonçait `WM_CLASS "main.py"` et n'était pas reliée à son entrée de menu.
- 🧪 Deux fichiers de tests écrivaient dans les vrais dossiers `~/.cache` et `~/.local/state` de l'utilisateur ; tous les tests sont désormais isolés.

#### ✅ Vérifié (31/12/2026)
- Local : `pytest` **57 passed** · `tsc` OK · Vitest 5 passed · build OK.
- Paquet, conteneurs `debian:trixie` vierges : construction (56 passed, 1 ignoré) · inspection 26/26 · installation → purge **37/37** (données et musique identiques à chaque étape) · test graphique **22/22**.
- Non vérifié : vrai bureau GNOME/KDE, Wayland, zone de notification réelle, touches multimédias physiques, son réel, `lintian`.


### 🎮 Décision — blind test (31/12/2026)
- La lecture des extraits du blind test dans le navigateur (`<audio>` + `/stream`, hors du lecteur Core) est **conservée comme exception** sur décision de l'utilisateur : elle évite de remplacer la file d'attente en cours.
- Exception inscrite dans `CONTEXT.md` (§4 n° 6), commentée dans `DiscoveryGamesView.tsx`, et protégée par le test `test_blind_test_exception_does_not_touch_core_player_or_history` : lecture Core en cours, file d'attente, historique d'écoute et compteurs restent inchangés.
- Suite backend : **41 tests**.

### 🧪 Stabilisation — partie 2 (31/12/2026, mission traitée)

#### 🐛 Corrigé
- ✍️ **Éditeur de tags — fichier protégé en écriture** : renvoyait une erreur 500 (`MutagenError` non interceptée, reproduit sur un fichier `chmod 444`) ; renvoie désormais **403** « Fichier protégé en écriture : les tags n'ont pas été modifiés ». Les autres échecs d'écriture lèvent `TagWriteError` (500 avec message explicite).
- 🔢 **Éditeur de tags — total de pistes/disques** : modifier le numéro écrasait le total (`3/12` → `4`) en MP3, Vorbis et MP4 ; le total existant est conservé (`4/12`).
- 🔗 **Source des écoutes lancées depuis Culture** : enregistrées comme `library` ; les vues Culture envoient maintenant `culture_discovery` (valeur déjà utilisée par le filtre de l'historique).

#### ✨ Ajouté
- 🔁 **CI GitHub Actions** (`.github/workflows/ci.yml`) : job frontend (Node 22 : `npm ci`, `tsc`, Vitest, build, artefact `dist`) puis job backend (Python **3.11** et **3.13**, ffmpeg, pytest, rapports JUnit) ; `push` sur `main`, `pull_request`, déclenchement manuel ; permissions `contents: read` ; actions en versions `node24` (`checkout@v7`, `setup-node@v7`, `setup-python@v7`, `upload-artifact@v7`, `download-artifact@v8`).
- 🧪 `tests/test_tag_policy.py` (4 tests) : scan sans modification du fichier, seuls les champs envoyés écrits, total conservé, fichier protégé → 403, fichier absent → 404.
- 🧪 `tests/test_cross_module_integration.py` (5 tests) : scénarios A (Culture → Core → Discovery), B (radio → file Core → suivant → historique ; mise en file ≠ écoute), C (bibliothèque → Culture, données distinctes), D (données incomplètes), persistance après redémarrage.
- ✅ `docs/VALIDATION_DEBIAN.md` : environnement, commandes, résultats, problèmes, corrections, limites, résultat de la CI.

#### 📚 Documentation
- 🏷️ `Musicotheque/README.md` et `Musicotheque/frontend/README.md` alignés sur la politique des tags (plus d'affirmation « lecture seule stricte » contredite par l'éditeur).
- 🎨 README : badge CI, résultats locaux et CI, nouveaux tests, stabilisation marquée traitée.
- 🧭 `CONTEXT.md` : §3.14, liste §6.0 cochée, points restants.

#### ✅ Vérifié (31/12/2026)
- Local, Debian 13.8 : `pytest` **40 passed** · `npm run lint` OK · Vitest **5 passed** · `npm run build` OK.
- CI GitHub, run `53026648894` : ✅ frontend · ✅ backend Python 3.11 (40 passed) · ✅ backend Python 3.13 (40 passed).
- Les nouveaux tests échouent bien sans les correctifs correspondants (2/4 pour les tags, 4/5 pour la persistance).

#### ⏳ Reste ouvert
- Validations manuelles (fenêtre Qt, moteurs audio réels) · écriture atomique des tags (à discuter).


### 🧪 Stabilisation — partie 1 (30/12/2026)

#### 🐛 Corrigé
- 💾 **Persistance Culture & Discovery** : 19 blocs d'écriture utilisaient `db.session()` sans `write=True`, donc sans `commit()`. L'import Chansonor, les liens de rapprochement, les confirmations manuelles, l'historique d'écoute, les playlists intelligentes, les radios, les jeux et les préférences n'étaient **jamais enregistrés**. Fichiers : `culture/importer.py`, `culture/matcher.py`, `culture/service.py`, `discovery/games.py`, `discovery/history.py`, `discovery/radios.py`, `discovery/smart_playlists.py`, `discovery/stats.py`.
- ✍️ **Éditeur de tags** (`TagEditorModal.tsx`) : n'envoie plus que les champs réellement modifiés (avant : les 11 champs à chaque fois, un champ vide supprimant le tag — risque d'écrire le nom de fichier comme titre ou de perdre le total `3/12`) ; affiche « ancienne → nouvelle valeur » avec les suppressions signalées ; bloque l'envoi si rien n'a changé ou si un nombre est invalide.
- 🔧 **Scripts non exécutables** : `install.sh`, `launch.sh`, `run_backend.sh`, `run_tests.sh`, `uninstall.sh`, `import_chansonor.py` étaient en mode `100644` dans Git (`./scripts/install.sh` → « Permission non accordée » sur un clone neuf) ; passés en `100755`.
- 🧪 **Tests** : import inexistant (`backend.player.null_engine`) dans `test_core_consolidation.py` ; dans `test_discovery_module.py`, moteur passé à `get_applied_versions` (×2), URL `/api/culture/matching/run` → `/api/culture/matches/run`, `.count()` sur un `set` remplacé par un comptage SQL des lignes de `schema_migrations` (vérification renforcée) ; `conftest.py` : alias `year`/`duration_sec` et clé `root` attendus par les tests Culture/Discovery.

#### ✨ Ajouté
- ⚛️ **Vitest 3.2.7** (`npm test`) et premier test frontend : `computeTagChanges` (5 cas).
- 🔒 `Musicotheque/frontend/package-lock.json` versionné (installations reproductibles, `npm ci`).

#### 📚 Documentation
- 🏷️ Nouvelle **politique de modification des tags** (README) : ce qui est lu, stocké, mis en cache, modifiable, quand une confirmation est demandée, comment éviter toute modification. La contrainte « lecture seule absolue » de `CONTEXT.md` est remplacée par une règle cohérente avec l'éditeur de tags.
- 🧭 `CONTEXT.md` : §3.13 (stabilisation : constats, corrections, preuves), dette n° 15 à 19, **§6.0 — liste complète pour la reprise** (objectifs 1 à 4, CI, raccordements, `docs/VALIDATION_DEBIAN.md`).
- 🎨 README : badges pytest/Vitest, état réel des tests, nouveaux fichiers de tests, feuille de route mise à jour.

#### ✅ Vérifié (30/12/2026 — Debian 13.8, Python 3.13.5, Node 22.24.0, npm 10.9.9)
- `./scripts/install.sh --all` → OK (python-vlc, PySide6 6.12.1, build frontend).
- `./scripts/run_tests.sh` → **31 passed, 0 failed, 0 skipped** (avant corrections : erreur de collecte, puis 8 échecs Culture/Discovery ; sans le correctif `write=True` : 8 failed).
- `npm run build` → OK (⚠️ bundle de 587 kB > 500 kB) · `npm test` → **5 passed**.

#### ⏳ Reste à faire (voir `CONTEXT.md` §6.0)
- CI GitHub Actions, raccordements Core/Culture/Discovery, erreurs d'écriture de tags (fichier protégé) et conservation du total de pistes, `docs/VALIDATION_DEBIAN.md`, rapport final.


### ✨ Ajouté — 🛡️ Musicotekor Core (Consolidation)
- 🗄️ **Migration `005_core_consolidation.py`** (idempotente) : ajout de colonnes sur `tracks` (`relative_path`, `track_total`, `composer`, `author`, `comment`, `musicbrainz_track_id`, `musicbrainz_album_id`, `musicbrainz_artist_id`, `isrc`, `has_cover`, `cover_source`), de `files_skipped` et `duration_seconds` sur `scan_history`, et de 5 index (`ix_tracks_isrc`, `ix_tracks_has_cover`, `ix_tracks_year`, `ix_tracks_duration`, `ix_tracks_mb_track`).
- 💾 **Sauvegarde & restauration SQLite** (`Musicotheque/backend/database/backup.py`) : API en ligne SQLite, vérification `PRAGMA integrity_check` avant restauration, instantané automatique `pre-migration-XXX` avant chaque migration et `pre-restore` avant chaque restauration, conservation des 20 dernières sauvegardes, validation stricte du nom de fichier confinée au dossier `backups/`. Routes `GET/POST /api/settings/backups` et `POST /api/settings/backups/restore` (confirmation explicite `confirm_restore: true` requise).
- 🏷️ **Métadonnées étendues & édition opt-in** (`backend/core/metadata.py`) : extraction en lecture seule de `track_total`, `composer`, `author`, `comment`, `isrc`, `musicbrainz_*`, `has_cover` et `cover_source` ; ajout de `write_track_tags(..., confirm_write=False)` strictement opt-in (refus sans `confirm_write: true` via `PATCH /api/library/tracks/{id}/metadata`) et modale `TagEditorModal.tsx` exigeant une case à cocher de confirmation explicite.
- 🖼️ **Cache des pochettes XDG & pochettes de dossier** (`backend/core/cover_cache.py`) : priorité `cache → pochette intégrée → cover/folder/front/album.{jpg,jpeg,png,webp}` (limite 12 Mio, non-symlink), en-tête `X-Cover-Source`, routes `GET /api/library/covers/cache` et `POST /api/library/covers/cache/purge`.
- 💽 **Reliaison de disques externes** : `POST /api/locations/{id}/relink` (`relink_location`) remappant les pistes via `relative_path` tout en préservant identifiants, favoris, playlists, historique et liens Culture.
- 🧬 **Détection de doublons enrichie (lecture seule)** (`backend/core/duplicate_detector.py`) : nouveaux modes `size` et `probable` (artiste/titre normalisés NFKD, tolérance ±2 s) en complément de `metadata` et `exact` (SHA-256), avec panneau dédié dans `SettingsView.tsx`.
- ⏯️ **Restauration de la file & mode muet** (`backend/player/audio_player.py`, `backend/api/routes/player.py`, `backend/main.py`) : persistance de la file via `ApplicationSetting` (`player_queue_state`) sans lecture automatique, avertissement explicite en bannière si des titres sont manquants ou non autorisés, et route `POST /api/player/mute`.
- 🔎 **Filtres de recherche étendus** : `year_min`, `year_max`, `duration_min`, `duration_max`, `has_cover` dans l'API `GET /api/library/tracks` et panneau dépliable « Plus de filtres » dans `AllMusicView.tsx`.
- 🛠️ **Script de désinstallation Debian** (`Musicotheque/scripts/uninstall.sh`) : options `--remove-venv`, `--remove-cache`, `--remove-data` avec confirmation interactive `oui` (ne touche jamais aux fichiers musicaux).
- 🧪 **Tests Core** (`Musicotheque/tests/test_core_consolidation.py`) : 6 tests couvrant sauvegarde/restauration/anti-traversée, scanner (`skipped`/`duration_seconds`/`relink`), cache pochettes & pochettes de dossier, doublons `size`/`exact`, restauration de file avec avertissement + `mute`, et garde-fous API de confirmation explicite.

### ✨ Ajouté — 🧭 Musicotekor Discovery
- 🗄️ **Migration `004_discovery.py`** (+7 tables SQLite) : `listening_history`, `smart_playlists`, `track_discovery_prefs`, `radio_sessions`, `discovery_cache`, `game_sessions`, `discovery_goals` + modèles SQLAlchemy associés.
- 🐍 **Backend Discovery** (`Musicotheque/backend/discovery/`) :
  - `history.py` : enregistrement fiable des sessions d'écoute (hors pauses), distinction écoute significative (≥ 30 s ou ≥ 50 % du titre) vs skip, exclusion des statistiques propagée, notes 1–5 et étiquettes d'ambiance.
  - `stats.py` : statistiques générales, d'écoute et de couverture d'exploration réelles avec cache SQLite (TTL 30 s) invalidé automatiquement à chaque écriture.
  - `smart_playlists.py` : 12 présélections dynamiques + CRUD et évaluateur de règles combinables (aucune copie physique des fichiers audio).
  - `radios.py` : radios locales (`artist` enrichie par Culture, `style`, `decade`, `period`, `mood`, `smart`), mélange anti-répétition, persistance de la session active et exclusion définitive par titre.
  - `recommendations.py` : moteur déterministe explicable (raison + confiance `fort`/`modéré`/`exploration`) + découvertes d'artistes Culture absents localement.
  - `games.py` : Blind test local (flux audio `/api/library/tracks/{id}/stream`, réponse masquée avant soumission), jeu des pochettes, jeu des années, Quiz Culture strictement factuel, score/niveau et 5 objectifs personnels.
- 🔌 **API REST `/api/discovery/*`** (`backend/api/routes/discovery.py`) et hook `on_session_finished` + paramètre `source` dans `AudioPlayer` / `POST /api/player/play`.
- ⚛️ **Interface Discovery** (`Musicotheque/frontend/src/views/DiscoveryView.tsx` et `views/discovery/`) : 7 vues (Accueil, Radios, Playlists intelligentes, Recommandations, Statistiques, Historique, Jeux musicaux), client `discoveryApi.ts`, types `types/discovery.ts`, entrée `Discovery` dans `Sidebar.tsx` et câblage dans `App.tsx`.
- 🧪 **Tests** : `Musicotheque/tests/test_discovery_module.py` couvrant migration idempotente, bibliothèque vide, règles de significativité, historique/stats/exclusions, playlists intelligentes dynamiques, radios + Culture + persistance, recommandations et jeux sans fuite de réponse.

### ✨ Ajouté — 📖 Musicotekor Culture (Chansonor)
- 🗃️ **Snapshot éditorial hors ligne** `Musicotheque/backend/culture/data/chansonor_catalog.json` (1,75 Mo) : 577 artistes, 397 albums, 870 chansons (53 analyses), 13 articles, 27 termes de glossaire, 4 parcours guidés, 21 événements chronologiques, 5 collections et 617 métadonnées de portraits (609 Wikimedia réutilisables). Zéro parole protégée, zéro téléchargement automatique d'image.
- 🗄️ **Migration `003_culture.py`** (+12 tables `culture_*` dans SQLite) et modèles SQLAlchemy associés.
- 🐍 **Backend Culture** (`Musicotheque/backend/culture/`) : `normalization.py`, `importer.py` (idempotent par hash SHA-256, rapport d'import persisté), `matcher.py` (certain / probable / ambigu, multi-versions, liens manuels préservés), `service.py`, routes REST `/api/culture/*` et script CLI `Musicotheque/scripts/import_chansonor.py`.
- ⚛️ **Interface Culture** (`Musicotheque/frontend/src/views/CultureView.tsx` et `views/culture/`) : onglets Accueil, Artistes, Albums, Chansons (avec lecture locale directe et revue des liens ambigus), Chronologie, Encyclopédie, Glossaire, Parcours, Collections, Correspondances ; `CultureMediaFrame` (hors ligne par défaut, opt-in portraits Wikimedia) ; navigation `Sidebar` et recherche transversale `GlobalSearchBar`.
- 🧪 **Tests** : `Musicotheque/tests/test_culture_module.py` couvrant import réel, idempotence, mises à jour, rejets, droits médias, absence de paroles, matching multi-versions, ambiguïté, décisions manuelles et lecture locale.

### 📚 Documentation
- 🎨 `README.md` racine enrichi avec badges (hors ligne, lecture seule), icônes, raccourcis clavier réels (`Ctrl+K`, `Échap`, menus Qt) et liens vers les guides des sous-modules.
- 🔧 `Musicotheque/README.md` enrichi avec badges/icônes et aligné sur le code réel (`sort_by`/`sort_dir`, `is_favorite`, `queue_ids`, `items`+`tracks`, raccourcis clavier exacts).
- ⚛️ `Musicotheque/frontend/README.md` et 🖥️ `Musicotheque/desktop/README.md` mis à jour (remplacent les textes temporaires de la Mission 1).
- 🧭 `CONTEXT.md` complété : contrats d'API exacts, état vérifié sur Python 3.11.2 et 3.13.5, audit statique rapide, liste exhaustive des travaux restants et note sur la synchronisation GitHub depuis AI Studio.
- 📝 Mise à jour de ce `CHANGELOG.md`.

### 🧹 Maintenance
- 🗑️ `Musicotheque/.pytest_cache/` retiré de l'index Git (cache local qui n'aurait jamais dû être versionné).
- 🙈 `.gitignore` racine complété : `__pycache__`, `*.py[cod]`, `.venv`/`venv`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`, couverture, bases SQLite (`*.db`, `-wal`, `-shm`), fichiers d'IDE.
- 📁 `Musicotheque/data/.gitkeep` ajouté : le dossier documenté existe désormais dans tout clone.

### 🐛 Corrigé
- 🧪 `Musicotheque/tests/test_mission2_integration.py` : utilisation stricte de `is_favorite`, `sort_by` et `sort_dir` (remplace `favorite`, `sort` et `order` qui étaient ignorés par FastAPI/Pydantic).

### ✅ Vérifié (28/12/2026)
- 🧪 `pytest` : **16 passed** avec `frontend/dist` compilé (15 passed, 1 skipped sans build) — vérifié sous Python 3.13.5 et dans `.venv` Python 3.11.2.
- ⚛️ `npm run build` / `tsc --noEmit` + Vite : réussi.
- 🐚 `bash -n` sur `install.sh` et `launch.sh` + `launch.sh --help` : réussi.

### ✅ Vérifié (29/12/2026)
- 🧪 `pytest` après intégration de `8799b3e` : **15 passed, 1 skipped** sans build du frontend (Python 3.13.5).

---

## [1.0.0] — 2026-12-28 — 🎨 Mission 2 : interface, desktop, favoris, pochettes

### ✨ Ajouté
- ⚛️ **Frontend** React 19 + TypeScript + Tailwind 4 + Vite 6 dans `Musicotheque/frontend/` :
  - Vues Accueil, Toute la musique, Artistes, Albums, Genres, Playlists, Favoris, Paramètres.
  - Barre de lecture permanente, file d'attente en tiroir, tableau de pistes avec menu contextuel, pochettes avec visuel de repli.
  - Recherche globale `Ctrl+K`, notifications toast, thèmes sombre/clair persistants.
  - Client REST centralisé et client WebSocket avec reconnexion automatique.
  - Dev server sur `127.0.0.1:5173` avec proxy `/api` et `/ws`.
- 🖥️ **Application desktop** PySide6 + Qt WebEngine (`desktop/main.py`) : démarrage/arrêt du backend, attente de `/api/health`, menus natifs (ajout de dossier, actualiser, plein écran, zoom), navigation limitée au local, repli navigateur ; options `--browser`, `--backend-only`, `--no-spawn`, `--host`, `--port`, `--timeout`.
- ❤️ **Favoris** : migration `002_favorites` (`tracks.is_favorite` + index), `GET /api/library/favorites`, `POST /api/library/tracks/{id}/favorite`, filtre `favorite_only`, événement `favorite_updated`.
- 🖼️ **Pochettes intégrées** (FLAC, MP3 `APIC`, MP4 `covr`, OGG/Opus) : `GET /api/library/albums/{id}/cover`.
- 💿 `GET /api/library/albums/{id}` (détail avec pistes ordonnées).
- 📋 File d'attente hydratée (`tracks` dans les réponses) et `DELETE /api/player/queue/{index}`.
- 🔎 Recherche de pistes étendue aux genres ; filtre `played_only` ; tri par `last_played_at`.
- 📊 Stats : `total_favorites`, `total_playlists` ; artistes : `album_count`.
- 🌐 Service du frontend compilé (`frontend/dist`) par le backend, avec fallback SPA et protection anti path traversal.
- 🛠️ Scripts `install.sh` (`--with-desktop`, `--with-vlc`, `--all`, `--install-desktop-entry`), `launch.sh`, modèle `musicotheque.desktop`.
- 🧪 `tests/test_mission2_integration.py` (3 tests).
- 📄 `Musicotheque/README.md` réécrit (installation, lancement, sauvegarde, dépannage).

### 🔄 Modifié
- Racine : `src/App.tsx` et `src/index.css` réexportent désormais `Musicotheque/frontend/src` (aperçu AI Studio) ; `index.html` en français, thème sombre.

---

## [0.1.0] — 2026-12-28 — 🏗️ Mission 1 : fondations techniques & backend

### ✨ Ajouté
- **Backend FastAPI** (`Musicotheque/backend/`) sur `127.0.0.1:8765`, OpenAPI `/docs`, `GET /api/health`.
- **SQLite** WAL + clés étrangères, SQLAlchemy 2.x, migrations ; schéma `001` (9 tables) et index.
- **Scanner** récursif sécurisé : 9 formats, exclusions, cachés ignorés, symlinks non suivis, permissions, annulation.
- **Métadonnées** en lecture seule (Mutagen), tolérantes aux tags manquants.
- **Indexation** incrémentale (taille + mtime), reconstruction complète, déplacements, manquants, historique.
- **Watcher** watchdog : debounce, stabilité d'écriture, resync périodique, déconnexion/reconnexion de disques, backoff, limite inotify.
- **Doublons** par métadonnées ou SHA-256.
- **Lecteur** : file d'attente, aléatoire, répétition off/one/all, seek, volume, compteur de lectures.
- **Moteurs audio** : VLC, Qt Multimedia, mpv, ffplay, null.
- **API REST** : bibliothèque (filtres, tri, pagination, stats, doublons, streaming HTTP Range), scanner, emplacements, lecteur, playlists, paramètres.
- **WebSocket** `/ws` : `scan_progress`, `scan_completed`, `watcher_event`, `player_state`, `library_notification`.
- **Configuration** atomique, conventions **XDG**, journaux rotatifs.
- **Sécurité** : loopback, `Host`/`Origin`, pas de CORS `*`, dossiers système refusés, confinement des chemins, lecture seule, SQL paramétré.
- **Tests** pytest (13) ; scripts `run_backend.sh`, `run_tests.sh`.
- Squelette Vite/React Google AI Studio à la racine.

---

## [0.0.0] — 2026-12-28 — 🌱 Initial commit
- README générique Google AI Studio.

[Non publié]: https://github.com/pnoualhier/Musicotekor/compare/v1.0.2...HEAD
[1.0.2]: https://github.com/pnoualhier/Musicotekor/compare/v1.0.1...v1.0.2
[1.0.1]: https://github.com/pnoualhier/Musicotekor/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/pnoualhier/Musicotekor/compare/b3e95d4...3f9a447
[0.1.0]: https://github.com/pnoualhier/Musicotekor/compare/9fd24e4...b3e95d4
[0.0.0]: https://github.com/pnoualhier/Musicotekor/commit/9fd24e4
