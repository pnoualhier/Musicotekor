# 📚 Phase 2A — Bibliothèque, playlists et raccourcis

## 1. Ce qui existait
Playlists (création, édition, ordre), états de disponibilité des pistes, retour automatique d'un fichier à sa place, `Ctrl+K`. Aucun M3U, aucune purge, aucun raccourci de lecture.

## 2. Ce qui a été ajouté

### Import M3U / M3U8
- Deux temps : **rapport** (rien n'est écrit), puis création de la playlist.
- Encodages : UTF-8 (avec ou sans BOM), UTF-16 avec BOM, repli Windows-1252 signalé.
- Chemins absolus, relatifs, `file://`, chemins Windows ; `EXTINF`, `#PLAYLIST`, commentaires, lignes vides.
- Correspondance, du plus sûr au moins sûr : chemin absolu → chemin relatif (dossier d'origine, puis emplacements) → fin de chemin identique → artiste + titre (+ durée à 3 s près). Si plusieurs morceaux conviennent, **rien n'est deviné** : la ligne est signalée.
- Doublons ignorés par défaut et comptés ; une option les conserve. L'ordre est respecté.
- Un nom déjà pris devient « Nom (2) » ; aucune playlist n'est écrasée.

### Export M3U / M3U8
- Écriture dans un dossier choisi (écriture atomique, confirmation avant remplacement), ou téléchargement. Dans la fenêtre Qt, le téléchargement ouvre la boîte « Enregistrer sous ».
- Chemins absolus ou relatifs au dossier de destination. Les deux formats sont écrits en UTF-8 ; `.m3u` porte `#EXTENC:UTF-8`.

### Purge manuelle des fichiers absents
- Vue **Fichiers absents** (entrée de menu visible seulement s'il y en a) : comptage, recherche, filtres, sélection, conséquences chiffrées, confirmation.
- Seul l'état `missing` est purgeable. Un disque débranché ou inaccessible est une absence temporaire : refusé.
- Juste avant la purge, chaque chemin est revérifié ; un fichier revenu est **conservé et remis disponible**.
- Les morceaux présents dans une playlist sont conservés, sauf demande explicite.
- Sauvegarde SQLite obligatoire avant toute purge ; si elle échoue, rien n'est purgé.
- Aucune fonction de suppression de fichier n'est appelée ; rien ne déclenche la purge automatiquement.

### Raccourcis

| Touche | Action |
|---|---|
| Espace | Lecture / pause |
| → / ← | Morceau suivant / précédent |
| Ctrl+→ / Ctrl+← | ± 10 s |
| ↑ / ↓ | Volume ± 5 |
| M | Muet |

Ils se taisent dans un champ, une liste, un curseur, un menu, un tableau navigable ou une fenêtre ouverte. Les touches multimédias du bureau passent toujours par MPRIS.

## 3. Défauts existants corrigés
- Retirer un morceau d'une playlist retirait toutes ses occurrences : le retrait se fait maintenant par position.
- Le bouton « Couper le son » enregistrait un volume à 0 dans la configuration : il utilise maintenant `/api/player/mute`.
- La barre de progression ignorait le clavier (flèches, Page, Début, Fin fonctionnent).
- Une playlist venant d'être créée n'était pas sélectionnée.

## 4. Choix techniques
- `core/m3u.py` : fonctions pures, sans accès disque. `core/playlist_io.py` : comparaison avec la base. Un chemin lu dans une playlist n'est jamais ouvert ni testé sur le disque (vérifié par un test qui espionne `open`, `stat`, `lstat`, `scandir`).
- Le contenu est envoyé en JSON (base64) : pas de dépendance `python-multipart`.
- Limites : 5 Mo, 20 000 morceaux, 4 096 caractères par ligne.

## 5. API

| Route | Rôle |
|---|---|
| `POST /api/playlists/import` | Rapport (`dry_run`, par défaut) ou import |
| `GET /api/playlists/{id}/export` | Téléchargement |
| `POST /api/playlists/{id}/export` | Écriture dans un dossier |
| `DELETE /api/playlists/{id}/entries/{position}` | Retrait d'une occurrence |
| `GET /api/library/missing` | Liste, filtres, compteurs |
| `POST /api/library/missing/preview` · `/purge` | Conséquences · purge confirmée |

## 6. Fichiers
- **Créés** : `backend/core/{m3u,playlist_io,missing_tracks}.py`, `frontend/src/components/{Dialog,PlaylistImportDialog,PlaylistExportDialog}.tsx`, `frontend/src/views/MissingTracksView.tsx`, `frontend/src/utils/shortcuts.ts`, `frontend/src/test/*`, tests.
- **Modifiés** : routes `playlists`, `library` ; `library_manager.py`, `audio_player.py` ; `desktop/main.py` ; `App`, `PlayerBar`, `QueueDrawer`, `Sidebar`, `TrackTable`, `PlaylistsView`, `PlaylistPickerModal`, `TagEditorModal`, `api.ts`, types.

Migration : **aucune**. Dépendance d'exécution : **aucune**.

## 7. Limites
- Une purge supprime aussi l'historique, les liens Culture et les entrées de playlist des morceaux retirés. C'est annoncé avant confirmation ; la sauvegarde permet de revenir en arrière.
- Un nom de fichier contenant un saut de ligne n'est pas représentable en M3U : il est ignoré et signalé.
- L'enregistrement par la boîte de dialogue Qt n'est pas couvert par un test automatique.
