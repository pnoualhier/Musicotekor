# 🎛️ Phase 3 — Rapport final

Date : 02/01/2027. Point de départ : `main` à `8ff3ab4` (Phase 2 fusionnée).
Détail : [audit initial](PHASE_3_INITIAL_AUDIT.md) · [3A](PHASE_3A_AUDIO_EQUALIZER.md) · [3B](PHASE_3B_SMART_PLAYLISTS.md) · [3C](PHASE_3C_PERSONAL_RATINGS.md) · [3D](PHASE_3D_LISTENING_STATISTICS.md) · [3E](PHASE_3E_INTERFACE_CUSTOMIZATION.md) · [3F](PHASE_3F_INTERNATIONALIZATION.md) · [3G](PHASE_3G_BROWSER_MPRIS.md)

Les sept sous-phases sont implémentées et vérifiées **sur la machine de développement et en conteneur Debian 13**. Le travail est sur la branche locale `phase-3`, **non enregistré dans Git, non envoyé et non publié : la CI GitHub ne l'a donc pas encore exécuté.**

## A. État initial

| | Déjà là | Manquait |
|---|---|---|
| Architecture | Serveur FastAPI et SQLite, interface React, fenêtre Qt ; un seul lecteur (Core) | — |
| 3A | Gain par morceau, fondu | Égaliseur |
| 3B | 12 listes, règles combinées par ET | Comparaisons, OU, groupes ; calcul lent |
| 3C | Table et API des notes | Tout écran |
| 3D | Statistiques, historique | Période libre, recherche, export ; jours calculés en temps universel |
| 3E | Clair et sombre | Thème du système, autres préférences |
| 3F | Un réglage sans effet | Traductions |
| 3G | Flux audio avec `Range`, MPRIS pour la lecture | Son dans le navigateur, `Raise`, `TrackList` |

## B. Modifications

102 fichiers modifiés et 61 créés, ce rapport compris.

- **Serveur, créés** : `player/equalizer.py`, `player/browser_engine.py`, `core/personal.py`, `core/file_facts.py`, `discovery/smart_rules.py`, `discovery/periods.py`, `discovery/export.py`, `utils/appearance.py`, `utils/text_fold.py`, et `desktop/texts.py` pour la fenêtre.
- **Interface, créés** : `i18n/`, `EqualizerDialog`, `SmartPlaylistEditor`, `StarRating`, `PersonalDialog`, `ActivityChart`, `PeriodPicker`, `ExportLinks`, `AppearanceSettings`, `browserOutput.ts`, `useBrowserOutput.ts`.
- **API** : `/api/player/equalizer`, `/api/player/browser/*`, `/api/discovery/smart-playlists/preview`, `/api/discovery/tracks/prefs`, `/api/discovery/tags`, exports des statistiques et de l'historique. Les routes existantes gardent leurs adresses ; seule la forme de `listening.activity` change.
- **Migration** : une seule, **008**, qui ajoute un cache sur la présence de paroles.
- **Dépendances** : aucune ajoutée, ni d'exécution ni de développement.

## C. Résultats par sous-phase

| | Réalisé | Réutilisé | Limite principale |
|---|---|---|---|
| **3A** | Égaliseur 10 bandes, 8 profils, profils personnels | Moteurs, réglages | Un même profil ne sonne pas exactement pareil selon le moteur ; pas de limiteur |
| **3B** | 22 critères, comparaisons, ET, OU, groupes, tri, aperçu | `smart_playlists`, ancien format accepté tel quel | Un seul niveau de groupes |
| **3C** | Étoiles, tags, annotations, actions sur une sélection | `track_discovery_prefs` | Pas d'étoiles dans la barre de lecture |
| **3D** | Période libre, graphique, recherche, tri, CSV et JSON | Sessions d'écoute | Ne connaît que les écoutes faites dans Musicotekor |
| **3E** | Thème du système, couleurs, taille, densité, colonnes | Styles existants | Deux fenêtres ouvertes ne se mettent pas à jour entre elles |
| **3F** | Interface, messages, exports et fenêtre en anglais | — | Contenu Culture en français ; pas de relecture par une personne anglophone |
| **3G** | Son dans une page, `Raise`, `TrackList` | File, historique et compteurs de Core ; canal de l'instance unique | Blanc d'environ 0,1 s entre deux morceaux, sans égaliseur ; WMA non lu |

Tests de chaque sous-phase : dans son document.

## D. Performances

50 000 morceaux et 200 000 écoutes synthétiques, même machine, deux passages de chaque version.

| | Avant | Après |
|---|---|---|
| Ouvrir les playlists intelligentes | 13,3 s | 0,12 à 0,13 s |
| Statistiques, tout l'historique | 6,9 s | 1,1 s |
| Statistiques, 30 jours (**plus lent**) | 0,35 s | 0,51 à 0,57 s |
| Une page d'historique (**plus lent**) | 14 à 15 ms | 29 à 33 ms |
| Recherche d'un mot courant | 8,7 à 9,2 ms | 9,0 à 9,1 ms |
| Première page de la bibliothèque | 4,1 à 4,2 ms | 4,3 à 5,3 ms |
| Mémoire au plus haut pendant la mesure | 1 010 à 1 020 Mo | 114 Mo |

Les deux lignes plus lentes calculent davantage (vraies découvertes, recherche et tri) ; voir 3D. L'anglais est un fichier séparé de 99 Ko, chargé seulement s'il est choisi.

## E. Qualité

| Suite | Résultat |
|---|---|
| `pytest`, environnement de développement | 313 réussis, audio réel lancé à part |
| `pytest`, bibliothèques de Debian 13 (construction du paquet) | 311 réussis, 3 ignorés |
| — dont MPRIS sur un vrai bus D-Bus privé | 6 |
| — dont migration depuis une base 1.0.2 | table par table, données identiques |
| **Son réel**, joué et enregistré sur une sortie virtuelle | 37 réussis : VLC 18, mpv 10, FFplay 9 |
| Vitest, TypeScript, construction | 101 réussis, sans erreur |
| Playwright, parcours | 22, dont 5 avec le son décodé par un vrai Chromium |
| Playwright, accessibilité (axe) | 36, sans violation ; interface anglaise contrôlée à part, 12 pages dans les deux thèmes, sans violation |
| Paquet Debian | inspection 28/28 ; 1.0.1 → Phase 3 → purge 44/44 ; fenêtre Qt du paquet installé 25/25 |
| CI GitHub | **non exécutée** |

**Simulé ou réel** : le moteur virtuel sert aux tests de logique. Égaliseur, enchaînement et fondu ont été mesurés sur du son réellement joué. L'essai avec Orca n'a **pas** été fait.

**Une limite de test a été élargie** : le blanc maximal admis entre deux morceaux avec VLC passe de 0,12 et 0,15 s à 0,2 s. La même variation a été mesurée sur `main` : ce n'est pas une régression, l'ancienne limite était trop juste. Les chiffres du document 2C sont corrigés.

**Deux défauts graves introduits pendant cette phase, trouvés et corrigés aux derniers contrôles** :
- Toute liste passant de vide à remplie pouvait laisser une page blanche, par exemple l'écran Genres. Les audits d'accessibilité passaient sur la page blanche ; ils échouent maintenant au moindre plantage.
- L'application ne démarrait pas avec la version de FastAPI fournie par Debian 13, plus ancienne que celle du développement.

Défauts plus anciens corrigés : voir le [journal des versions](../CHANGELOG.md).

## F. Préservation des données

| Donnée | Vérification |
|---|---|
| Fichiers musicaux | Contenu identique après analyse, notes, tags et annotations ; l'éditeur de tags confirmé reste le seul à écrire |
| SQLite, playlists, historique, statistiques, Culture, Discovery | Base 1.0.2 comparée table par table après migration ; sauvegarde automatique avant |
| Mise à jour du paquet | Aucune donnée personnelle perdue, y compris après la purge du paquet |
| Notes, tags, annotations | Conservés après redémarrage et analyse complète ; la purge d'un fichier absent annonce ce qui sera perdu |
| Blind test | Ne touche ni la file, ni l'historique, ni les compteurs, même quand le son sort du navigateur |
| Réseau | Exports produits localement et sur clic. Aucune fonction ne demande Internet |

Ces vérifications portent sur des bases et des fichiers de test, **pas sur votre bibliothèque personnelle**.

## G. Problèmes restants

**Bloquants** : aucun connu.

**Importants**
- Enregistrer le travail dans Git et faire passer la CI.
- Écouter l'égaliseur sur une vraie carte son, et essayer `Raise` et le son dans le navigateur sur un vrai bureau.

**Mineurs**
- Messages affichés avant l'ouverture de la fenêtre, et raison du refus d'un dossier ajouté par le menu : toujours en français.
- Le type d'une radio récente s'affiche sous son nom technique.
- Si les réglages mettent plus de 3 s à répondre au démarrage, l'interface s'affiche en français.
- Le bureau peut montrer deux lecteurs quand le son sort du navigateur.

**Facultatifs**
- Essais avec Firefox et avec Orca ; relecture de l'anglais ; limiteur pour l'égaliseur.
- Toujours ouverts depuis la Phase 2 : mainteneur réel du paquet, `lintian`.

## H. Validation

| Sous-phase | État |
|---|---|
| 3A — Égaliseur | **TERMINÉE ET VALIDÉE** |
| 3B — Playlists intelligentes | **TERMINÉE ET VALIDÉE** |
| 3C — Notes, tags, annotations | **TERMINÉE ET VALIDÉE** |
| 3D — Statistiques | **TERMINÉE ET VALIDÉE** |
| 3E — Apparence | **TERMINÉE ET VALIDÉE** |
| 3F — Français et anglais | **TERMINÉE ET VALIDÉE** |
| 3G — Navigateur et MPRIS | **TERMINÉE ET VALIDÉE** (Chromium et fenêtre Qt ; pas de bureau réel) |

La validation est locale ; elle reste à confirmer par la CI. Aucune Phase 4 n'est commencée.
