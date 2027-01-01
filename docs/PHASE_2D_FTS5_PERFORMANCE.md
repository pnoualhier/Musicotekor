# 🔎 Phase 2D — Recherche FTS5 et performances

## 1. Ce qui existait
Recherche `LIKE '%texte%'` (sensible aux accents, un seul terme), pages de 50 morceaux, listes d'artistes, genres et favoris **coupées à 500 morceaux**, watcher traitant les fichiers un par un.

## 2. Recherche plein texte
Table FTS5 `tracks_fts` **dans la même base** : titre, artiste, artiste de l'album, album, genre, fichier.

- Mise à jour par des déclencheurs SQLite, dans la même transaction que les morceaux. Un artiste, un album ou un genre renommé est suivi aussi.
- Plusieurs mots (tous présents, dans n'importe quel champ), débuts de mots, sans accents ni casse.
- `"phrase exacte"`, et `artiste:`, `titre:`, `album:`, `genre:`, `fichier:`.
- Ce que tape l'utilisateur est toujours cité : aucun opérateur FTS5 n'est interprété.
- Tri par pertinence (titre, puis artiste, puis album…) dès qu'on cherche, sauf si une colonne est choisie.
- Aucun mot ne commence ainsi : recherche `LIKE` à l'intérieur des mots.

**Solidité** : au démarrage, l'index est comparé à la bibliothèque et reconstruit s'il diffère. Sans FTS5, les déclencheurs sont retirés et la recherche simple prend le relais. Reconstruction manuelle : *Paramètres → Reconstruire l'index de recherche*.

## 3. Listes de toute taille
- `GET /api/library/track-ids` donne tous les identifiants dans l'ordre ; les lignes arrivent par pages de 100, là où l'on s'arrête.
- `TrackTable` ne crée que les lignes visibles au-delà de 150 morceaux.
- Nouveau : **sélection multiple** (Ctrl, Maj, Ctrl + A), barre d'actions, navigation au clavier, menu contextuel au clavier.
- « Lire la liste » joue **toute** la liste, et non plus la page affichée.
- Les colonnes dépendent de la largeur du tableau : un panneau ouvert ne masque plus les boutons.

## 4. Mesures
Bibliothèques **synthétiques**, sur la machine de développement (Debian 13, SQLite 3.46.1). Médianes de 7 exécutions. « Avant » : code 1.0.2, même banc d'essai.

| Opération (ms) | 1 000 | 10 000 | 50 000 | 100 000 |
|---|---|---|---|---|
| Mot courant — avant | 2,1 | 6,2 | 24 | 46 |
| Mot courant — **après** | 2,0 | 2,6 | 8,3 | **14** |
| Deux champs (artiste + titre) — avant | *0 résultat* | *0 résultat* | *0 résultat* | *0 résultat* |
| Deux champs — **après** | 1,6 | 2,3 | 3,4 | **4,9** |
| Terme rare — avant | 1,5 | 11 | 68 | 139 |
| Terme rare — **après** | 0,9 | 0,9 | 0,9 | **0,8** |
| Aucun résultat — avant | 1,4 | 10 | 66 | 137 |
| Aucun résultat — après | 1,5 | 9,9 | 67 | 140 |
| Dernière page — avant | 2,5 | 8,2 | 56 | 121 |
| Dernière page — **après** | 2,6 | 3,0 | 4,6 | **6,2** |
| Modifier un titre — avant / après | 0,4 / 0,4 | 0,4 / 0,4 | 0,4 / 0,5 | 0,4 / 0,5 |
| Tous les identifiants | 0,5 | 3,2 | 17 | 33 |
| Chercher un artiste — avant | 0,3 | 0,5 | 1,1 | 1,8 |
| Chercher un artiste — après (sans accents) | 0,6 | 1,8 | 10 | **20** |
| Insertion brute en base (s) — avant / après | 0,01 / 0,05 | 0,1 / 0,5 | 0,6 / 3,0 | **1,4 / 6,6** |
| Reconstruire l'index | < 10 | 40 | 280 | 660 |
| Mémoire maximale du processus (Mo) — avant / après | 63 / 63 | 66 / 66 | 77 / 77 | 100 / 99 |
| Base et journal après remplissage (Mo) — avant / après | 1,3 / 1,8 | 11 / 19 | 52 / 95 | 104 / 188 |

**Interface** (Chromium, 1360 × 850) :

| | 10 000 | 50 000 | 100 000 |
|---|---|---|---|
| Ouvrir « Toute la musique » | 218 ms | 232 ms | 305 ms |
| Lignes présentes dans la page | 21 | 21 | 21 |
| Défilement continu | 61 images/s | 60 images/s | 60 images/s |
| Image la plus lente | 18 ms | 19 ms | 19 ms |
| Aller à la fin | 95 ms | 98 ms | 98 ms |
| Résultat de recherche affiché (pause de saisie de 120 ms comprise) | 183 ms | 172 ms | 186 ms |
| Mémoire JavaScript en fin de parcours | 5 Mo | 6 Mo | 7 Mo |

**Fichiers réels** (3 000 MP3 générés) :

| | Avant | Après |
|---|---|---|
| Première analyse | 2,12 s | 2,26 s |
| Analyse sans changement | 0,10 s | 0,10 s |
| Un fichier ajouté, puis visible | 1,84 s | 1,84 s |
| Un fichier supprimé, puis signalé | 1,06 s | 1,05 s |
| **200 fichiers copiés d'un coup** | **plus de 40 s** (mesure arrêtée) | **3,2 s** |

## 5. Autres améliorations
- **Watcher** : la fin de copie est vérifiée pour tout le lot, et un seul message est envoyé au-delà de 5 fichiers.
- **Disque déconnecté** : une seule requête au lieu d'une par morceau.
- **File d'attente** : détails limités à 500 morceaux autour de celui en cours.
- **Ajout à une playlist** : vérification groupée.
- **Interface** : une seule actualisation pour des notifications rapprochées.

## 6. Défaut existant corrigé
L'accueil de **Discovery** renvoyait une erreur 500 sur une bibliothèque jamais écoutée (artiste de l'album chargé trop tard).

## 7. Migration, API, fichiers
- **007** `search_index` : index FTS5, ses déclencheurs et trois index. Aucune donnée modifiée ; sauvegarde préalable comme pour toute migration.
- API : `GET /api/library/track-ids`, `POST /api/library/search-index/rebuild`, `sort_by=relevance`, `track_indexes` dans la file.
- **Créés** : `core/search_index.py`, migration 007, `utils/{trackList,virtualRows,trackActions}.ts`, `scripts/bench_library.py`, `frontend/e2e/measure.mjs`, `tests/data/library_1_0_2.sql`.
- **Modifiés** : `library_manager`, `indexer`, `watcher`, `database`, routes `library`, `player`, `playlists` ; `TrackTable`, `AllMusicView`, `ArtistsView`, `GenresView`, `FavoritesView`, `QueueDrawer`, `App` ; chargements de Culture et Discovery.
- Dépendance ajoutée : **aucune**.

## 8. Tests
`tests/test_phase2d_search_index.py` (31) et `TrackTable.test.tsx` (10) : recherche, requêtes hostiles, index exact après chaque changement, réparation, absence de FTS5, migration d'une vraie base 1.0.2, migration en échec, 50 000 morceaux, lot de fichiers.

## 9. Limites
- Dès qu'un début de mot correspond, l'intérieur des autres mots n'est pas fouillé : « love » ne montre pas « glove ».
- Une recherche sans résultat coûte toujours un parcours complet (140 ms à 100 000 morceaux).
- **Deux opérations sont plus lentes qu'avant** : la recherche d'artistes ou d'albums, désormais sans accents (20 ms à 100 000 morceaux), et l'écriture brute en base. Sur une vraie analyse de 3 000 fichiers, l'écart est de 2,12 s à 2,26 s.
- La base grossit d'environ 80 % pendant le remplissage, journal compris.
- Le tri reste celui de SQLite : les titres commençant par une lettre accentuée viennent après « Z ».
- Au-delà de 150 lignes, la recherche du navigateur (Ctrl + F) ne voit que les lignes affichées.
