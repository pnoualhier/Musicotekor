# 🧠 Phase 3B — Playlists intelligentes

## 1. Ce que l'utilisateur obtient
Discovery → Playlists intelligentes → **Nouvelle playlist**. On choisit des règles ligne par ligne, et le résultat s'affiche pendant la saisie.

- **22 critères** : titre, artiste, album, genre, année, durée, écoutes, dernière écoute, date d'ajout, favori, note, tags personnels, annotation, ambiance, style, paroles, pochette, ReplayGain, fiche Culture, format, dossier, état du fichier.
- **Comparaisons** adaptées à chaque critère : égal, différent, contient, commence par, au moins, au plus, supérieur, inférieur, entre, présent, absent, depuis moins de, il y a plus de, avant, après.
- **Toutes les règles (ET)** ou **au moins une (OU)**, et des groupes sur un seul niveau.
- **Tri** : titre, artiste, album, année, ajout, dernière écoute, écoutes, durée, note, aléatoire. **Limite** de 1 à 5 000 morceaux (500 avant).
- Les 12 sélections fournies ne se modifient pas, mais se copient. La suppression demande confirmation.

## 2. Règles de calcul
- Majuscules et accents sont ignorés, comme dans la recherche.
- Une information manquante ne satisfait aucune comparaison, et satisfait toujours la négation : un morceau sans année n'est pas « égal à 1999 », mais il est « différent de 1999 ».
- Seuls les morceaux présents sont retenus, sauf si une règle porte sur l'état du fichier. La lecture ignore les fichiers absents.
- L'ordre aléatoire reste le même pendant l'utilisation ; **Actualiser** en tire un autre.
- Des règles enregistrées illisibles ne sélectionnent rien et affichent la raison. Avant, elles sélectionnaient tout.

## 3. Actualisation
À l'ouverture, après un changement de bibliothèque ou de règle, et après une écoute pour les listes qui en dépendent (nouvel événement `track_played`).

**Paroles et ReplayGain** ne sont connus qu'en lisant les fichiers. Rien n'est lu tant qu'aucune règle ne le demande ; ensuite la lecture se fait en arrière-plan, une fois par fichier, avec une progression affichée. Un fichier `.lrc` ou `.txt` ajouté est vu au plus tard à l'ouverture suivante, après une minute.

## 4. Technique
- `discovery/smart_rules.py` : validation et traduction en SQL. `discovery/smart_playlists.py` : listes, tri, limites. `core/file_facts.py` : lecture des fichiers en arrière-plan.
- Format : `{"match": "all"|"any", "conditions": [...]}`. L'ancien format à plat reste accepté et **n'est pas réécrit** en base.
- **Migration 008** : ajoute la table `track_lyrics_presence` (un cache). Aucune donnée existante n'est touchée.
- API : `POST /api/discovery/smart-playlists/preview` ; paramètre `seed` ; champs `normalized_rules`, `total_matching`, `error`, `depends_on_listening`.

## 5. Mesures (50 000 morceaux synthétiques)

| | Avant | Après |
|---|---|---|
| Ouvrir l'écran (12 listes) | 13,6 s | 0,13 s |
| Calculer une liste | 1,08 s | 0,016 s |
| Mémoire au plus haut | 328 Mo | 77 Mo |

## 6. Tests
- `tests/test_phase3b_smart_playlists.py` : chaque critère et chaque opérateur sur des données connues, ET/OU/groupes, tris, limites, refus, ancien format, redémarrage, paroles et ReplayGain.
- Ancien et nouveau calcul comparés sur 300 règles tirées au hasard : 291 résultats identiques. Les 9 autres viennent de l'artiste contenant « a », qui trouve maintenant aussi « Ångström ».
- Migration essayée sur une vraie base 1.0.2. Interface : Vitest, Playwright, audit axe dans les deux thèmes.
