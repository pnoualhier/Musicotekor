# ⭐ Phase 3C — Notes, tags personnels et annotations

## 1. Ce que l'utilisateur obtient
- **Étoiles** de 1 à 5 dans toutes les listes de morceaux. Un clic sur la note actuelle la retire. Au clavier : flèches ou touches 0 à 5.
- **Tags personnels** (20 par morceau, 40 caractères chacun), avec des propositions : calme, énergique, nostalgique, soirée, travail, détente, voyage.
- **Annotation** libre, 1 000 caractères au plus.
- Menu d'un morceau → **Note, tags et annotation…**. Sur une sélection : note et tags pour tous à la fois. Renommer un tag partout = filtrer par ce tag, tout sélectionner, ajouter le nouveau et retirer l'ancien.
- « Toute la musique » : tri par note, filtres par note, sans note et par tag.

**Ces informations ne sont jamais écrites dans les fichiers audio.**

## 2. Où elles servent
| | |
|---|---|
| Playlists intelligentes | critères note, tags, annotation |
| Recommandations | 4 ou 5 étoiles compte comme un favori ; 1 ou 2 étoiles n'est plus proposé ; un tag commun avec vos préférés est une raison de proposer |
| Statistiques | répartition des notes et tags les plus utilisés (phase 3D) |
| Retrait d'un fichier absent | la confirmation annonce les notes, tags et annotations qui disparaîtront |

## 3. Technique
- **Aucune nouvelle table** : `track_discovery_prefs` existait déjà et reste la seule source. `core/personal.py` contient les règles communes, lues par Core et par Discovery.
- Tags comparés sans tenir compte des accents ni des majuscules. Trop de tags : refus avec un message, au lieu d'une coupe silencieuse.
- API : `PUT /api/discovery/tracks/{id}/prefs` (existante), `POST /api/discovery/tracks/prefs` (plusieurs morceaux, tout ou rien), `GET /api/discovery/tags`. Les morceaux portent `rating`, `personal_tags`, `has_note` ; filtres `rating_min`, `unrated`, `personal_tag` ; tri `rating`.

## 4. Tests
`tests/test_phase3c_personal.py` : création, modification, retrait, redémarrage, analyse complète, refus, tri, filtres, plusieurs morceaux, playlists intelligentes, recommandations, purge. Les fichiers audio sont comparés octet par octet avant et après. Interface : Vitest, Playwright, audit axe dans les deux thèmes.

## 5. Limite
Le lecteur en bas de l'écran ne montre pas les étoiles : la note se donne dans les listes.
