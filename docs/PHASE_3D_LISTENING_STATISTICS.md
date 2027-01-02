# 📊 Phase 3D — Statistiques d'écoute

## 1. Ce que l'utilisateur obtient
**Discovery → Statistiques**
- Période : 24 h, 7 jours, 30 jours, 12 mois, tout, ou deux dates au choix.
- Temps d'écoute, morceaux différents, morceaux écoutés plusieurs fois, **nouvelles découvertes**, part de la bibliothèque déjà écoutée.
- Graphique du temps d'écoute par heure, jour, mois ou année. Les jours sans écoute y figurent. Il se parcourt à la souris ou au clavier, et les chiffres sont aussi donnés en tableau.
- Artistes, albums, genres, décennies, morceaux les plus réécoutés, répartition des notes et tags personnels.

**Discovery → Historique** : recherche (titre, artiste, album ; accents et majuscules ignorés), filtres par période, source et statut, tri par colonne, pages de 50, détails du morceau, réécoute.

**Export** CSV ou JSON des deux écrans, sur clic seulement. Le fichier est produit par le serveur local et ne contient aucun chemin de fichier. L'historique exporté est celui des filtres affichés, en entier.

## 2. Règles de calcul
- Une lecture **compte** à partir de 30 s ou de la moitié du morceau (règle inchangée), sauf si l'écoute ou le morceau a été exclu.
- Un jour, un mois ou une heure sont ceux de l'ordinateur, changements d'heure compris. « 7 jours » = aujourd'hui et les six jours précédents ; « 12 mois » = ce mois et les onze précédents.
- **Nouvelle découverte** : première écoute comptée du morceau dans l'historique. Auparavant, tout morceau écouté depuis 30 jours était compté, même connu de longue date.
- Ajouter à la file ne compte pas. Un passage d'un morceau au suivant donne une seule écoute par morceau.

## 3. Défauts corrigés
| Défaut | Effet |
|---|---|
| Dates du serveur (temps universel) lues comme des heures locales | historique, fichiers absents, sauvegardes… affichés avec 1 h de retard en France l'hiver, 2 h l'été |
| Regroupement par jour en temps universel | une écoute à 0 h 30 comptait pour la veille |
| Le nombre de sessions incluait les morceaux exclus | total trop élevé |
| Historique limité aux 100 dernières lignes | le reste était inaccessible |

## 4. Technique
- `discovery/periods.py` : définition unique des périodes, commune aux statistiques, à l'historique et aux exports.
- `discovery/stats.py` : calculs faits par SQLite au lieu de charger toutes les sessions en mémoire. Aucune migration : un index dédié, essayé, n'apportait que 20 %.
- `discovery/export.py` : CSV (UTF-8, virgule) et JSON, envoyés par morceaux. Un titre commençant par `=`, `+`, `-` ou `@` est précédé d'une apostrophe, pour qu'un tableur ne l'exécute pas comme une formule.
- API : `GET /api/discovery/stats` et `/history` acceptent `period=custom&start=&end=` ; `/history` accepte `search`, `status`, `sort_by`, `sort_dir` ; nouveaux `/stats/export` et `/history/export`. `listening.activity` devient `{unit, items}`.
- Fenêtre de bureau : elle n'acceptait que l'enregistrement de playlists ; `.csv` et `.json` venant du serveur local sont ajoutés.

### Mesures (50 000 morceaux, 200 000 sessions fictives)
| | Avant | Après |
|---|---|---|
| Statistiques, tout l'historique | 7,4 s | 1,4 à 1,6 s |
| Statistiques, 30 jours | 0,40 s | 0,57 à 0,65 s |
| Une page d'historique | 17 ms | 34 ms |
| Recherche dans l'historique | — | 0,65 s |

Les deux lignes qui ont ralenti font davantage : vraies découvertes et nombre de morceaux distincts pour l'une, jointures de recherche et de tri pour l'autre.

## 5. Tests
`tests/test_phase3d_statistics.py` : chiffres vérifiés à la main, 300 sessions aléatoires recalculées séparément et comparées à l'historique, minuit, changements d'heure, périodes impossibles, bibliothèque sans écoute, exports (dont 2 500 lignes), file d'attente. Interface : Vitest, Playwright, axe dans les deux thèmes.

## 6. Limite
L'historique ne connaît que les écoutes faites dans Musicotekor : une « découverte » peut être un morceau que vous écoutiez ailleurs.
