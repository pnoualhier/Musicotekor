# 🎨 Phase 2B — Images, paroles et ReplayGain

## 1. Ce qui existait
Pochettes d'albums locales avec cache disque, images éditoriales de Culture. Ni image d'artiste, ni paroles, ni ReplayGain.

## 2. Images d'artistes
Priorité : **image choisie par l'utilisateur** → fichier `artist.*`, `artiste.*` ou `band.*` dans un dossier **portant le nom de l'artiste** → pochette d'un album représentatif → repère graphique.

- Album représentatif : un album signé par l'artiste d'abord, puis celui qui compte le plus de morceaux, puis le plus récent.
- L'association déduite est mémorisée (table `artist_images`) et recalculée quand la bibliothèque change.
- L'image choisie est une **copie** rangée dans le dossier de données de l'application. Elle est gardée à part : une image déduite ne peut pas l'écraser. Elle est repérée par le nom normalisé de l'artiste et survit à une réindexation.
- Le type est vérifié sur les premiers octets (JPEG, PNG, WebP ; 8 Mo au plus).
- **Aucun téléchargement.** Les images de Culture et Discovery ne sont ni lues ni modifiées.

## 3. Paroles
Sources : fichier `.lrc`, tags (`SYLT`, `USLT`, `LYRICS`, `UNSYNCEDLYRICS`, `©lyr`…), fichier `.txt` du même nom. Des paroles synchronisées passent avant des paroles simples.

- LRC : horodatages multiples, `offset`, métadonnées, horodatage par mot (ignoré), UTF-8, UTF-16 avec BOM, Windows-1252. Les lignes invalides sont ignorées et signalées.
- Le panneau **Paroles** suit la position réelle du lecteur, resynchronisée toutes les 10 s. Cliquer sur une ligne s'y déplace.
- Un fichier de paroles hors des dossiers autorisés (lien symbolique compris) est refusé.
- Lecture seule : ni les fichiers ni les tags ne sont modifiés.

## 4. ReplayGain et normalisation
- Lecture : `REPLAYGAIN_*` (ID3, Vorbis, MP4, APEv2), `RVA2`, `R128_*` d'Opus. Valeurs mémorisées dans `track_replaygain`, relues si le fichier change.
- Affichage : détails du morceau (menu contextuel) et page de l'album.
- Modes : désactivé (par défaut), morceau, album ; préampli ± 12 dB ; protection contre la saturation.

| Situation | Gain appliqué |
|---|---|
| Information absente ou invalide | aucun |
| Mode album, album incomplet ou gains différents | aucun |
| Crête connue, protection active | limité à la marge disponible |
| Crête inconnue, protection active | atténuation seulement |

Le gain est calculé **par morceau** et appliqué par le moteur, séparément du volume de l'utilisateur. Mesures sur une sortie réelle enregistrée :

| Moteur | −6 dB demandés | +6 dB demandés |
|---|---|---|
| VLC | −6,14 dB | +6,02 dB |
| mpv | −6,02 dB | +6,00 dB |
| FFplay | −6,00 dB | +6,00 dB |

## 5. API
`GET /api/library/tracks/{id}/lyrics` · `GET /api/library/tracks/{id}/replaygain` · `GET /api/library/albums/{id}/replaygain` · `GET|PUT|DELETE /api/library/artists/{id}/image`

Réglages (`player`) : `normalization`, `preamp_db`, `prevent_clipping`.

## 6. Migration
**006** `replaygain_and_artist_images` : deux tables de cache ajoutées, aucune donnée existante touchée.

## 7. Fichiers
- **Créés** : `core/{artist_images,lyrics,replaygain}.py`, `utils/textfile.py`, migration 006 ; `LyricsPanel`, `ArtistImage`, `TrackDetailsDialog`, `AudioSettings`, `utils/{audio,playbackPosition}.ts` ; tests.
- **Modifiés** : `models.py`, `migrator.py`, `library_manager.py`, routes `library` et `settings`, `config.py`, moteurs ; `PlayerBar`, `ArtistsView`, `AlbumsView`, `SettingsView`, `App`.

Dépendance d'exécution ajoutée : **aucune**.

## 8. Limites
- Le ReplayGain n'est pas calculé : seuls les morceaux déjà étiquetés sont ajustés.
- Opus : le gain d'en-tête est laissé au décodeur.
- Le moteur Qt ne sait qu'atténuer, et n'est de toute façon pas utilisable aujourd'hui (voir 2C).
