# 🎨 Phase 3E — Thèmes et personnalisation

## 1. Ce que l'utilisateur obtient
**Paramètres → Apparence**, une seule section :

| Réglage | Choix | Par défaut |
|---|---|---|
| Thème | clair, sombre, comme le système | sombre |
| Couleur | turquoise, bleu, violet | turquoise |
| Taille de l'affichage | normale, grande (112,5 %), très grande (125 %) | normale |
| Lignes des listes | aérées, serrées | aérées |
| Pochettes d'albums | petites, moyennes, grandes | moyennes |
| Colonnes des listes | artiste, album, genre, année, note, lectures, durée, format | toutes sauf année et lectures |
| Pochette devant chaque titre | oui, non | non |

Chaque choix s'applique aussitôt. Un bouton rétablit l'affichage d'origine. Le bouton clair/sombre de la barre latérale reste en place.

Les colonnes Année et Lectures sont nouvelles et triables.

## 2. Défauts corrigés
- **Le thème était oublié à chaque fermeture de la fenêtre de bureau.** Son profil web est temporaire (vérifié : `isOffTheRecord()` vaut vrai), donc le stockage du navigateur n'y survit pas. Les préférences sont maintenant gardées dans la configuration de l'application. Le thème enregistré par un navigateur avec une version précédente est repris.
- Dans les listes de plus de 150 morceaux, les largeurs fixes laissaient trop peu de place au titre, surtout avec la colonne Note de la phase 3C. Un test mesure maintenant cette largeur à 800, 1 100 et 1 360 pixels.

## 3. Technique
- `backend/utils/appearance.py` : valeurs admises et nettoyage. Une valeur inconnue revient au choix par défaut. Stockage dans `config.json`, clé `appearance`, par `PUT /api/settings`. Aucune migration.
- `frontend/src/utils/appearance.ts` : seul endroit qui applique le thème. Les préférences sont lues avant le premier affichage (800 ms d'attente au plus).
- Couleurs : toute l'interface utilise l'échelle `teal` de Tailwind ; les variantes en redéfinissent les variables dans `index.css`. Aucun composant n'est dupliqué.

## 4. Tests
`tests/test_phase3e_appearance.py` (redémarrage, valeurs fausses, ancien fichier de configuration), Vitest (thème du système, reprise, échec d'enregistrement), Playwright (fenêtre neuve sans stockage, thème du système, largeur des titres), axe sur cinq écrans dans les trois couleurs et les deux thèmes.

## 5. Limite
Deux fenêtres ouvertes en même temps ne se mettent pas à jour l'une l'autre : la seconde prend le changement à sa prochaine ouverture.
