# 🔎 Phase 3 — Audit initial

Date : 02/01/2027. Version auditée : `main` à `8ff3ab4` (Phase 2 fusionnée, CI verte, arbre propre).

Ce qui a été **exécuté** est distingué de ce qui a été **lu dans le code**.

## 1. Base de référence (exécutée)

| Contrôle | Résultat |
|---|---|
| `pytest` (Python 3.13) | 157 réussis, 1 module ignoré (audio réel) |
| `tsc --noEmit`, Vitest | sans erreur ; 48 réussis |
| CI GitHub sur `8ff3ab4` | verte |
| Moteurs présents sur la machine | libVLC 3.0.24, FFplay, PySide6 ; **mpv absent** (essayé en conteneur Debian 13) |

## 2. Par sous-phase (lu dans le code)

| | Opérationnel | Partiel | Absent |
|---|---|---|---|
| **3A** | Gain par morceau, fondu, capacités déclarées par moteur | — | Égaliseur |
| **3B** | `smart_playlists`, 12 listes fournies, formulaire, 17 critères combinés par ET | Évaluation en Python sur tous les morceaux, refaite pour **chaque** liste à l'ouverture ; limite de 500 | Opérateurs, OU, groupes, ordre aléatoire |
| **3C** | `track_discovery_prefs` : note, tags d'ambiance, annotation ; API ; recommandations (note ≥ 4) ; radios (ambiances) | Aucun écran n'appelle cette API | Affichage, saisie, tri, filtre |
| **3D** | Statistiques et historique sur les sessions réelles, 5 périodes | Toutes les sessions sont chargées en mémoire ; découpage en UTC et non en heure locale ; « découvertes » = morceaux écoutés depuis 30 jours, même déjà connus | Période libre, recherche et tri de l'historique, export |
| **3E** | Thèmes clair et sombre (préférence gardée par le navigateur) | — | Thème système, densité, colonnes |
| **3F** | Réglage `general.language`, sans effet | — | Traductions |
| **3G** | `/stream` avec HTTP Range, utilisé par le blind test ; MPRIS complet côté lecture | `Raise` ne fait rien et `CanRaise` vaut `false` | Lecture de la bibliothèque dans le navigateur ; `TrackList` |

## 3. Égaliseur : capacités mesurées

Dix sons simultanés, un par bande, joués par chaque moteur sur une sortie virtuelle enregistrée.

| Moteur | Mécanisme | Constat |
|---|---|---|
| VLC | `AudioEqualizer`, 10 bandes (31 Hz à 16 kHz) | Fonctionne. À plat, le son **baisse de 12 dB** ; une préamplification de 12 dB corrige exactement |
| mpv | filtre FFmpeg, modifiable en cours de lecture | Fonctionne |
| FFplay | `firequalizer` | Fonctionne. Le filtre `equalizer`, lui, est accepté mais **sans aucun effet** : à ne pas utiliser |
| Qt | — | Moteur non utilisable dans le serveur (pas de boucle Qt) |

## 4. Risques

- **Purge des fichiers absents** : elle supprime en cascade notes, tags et annotations. À annoncer dans la confirmation.
- **Statistiques** : passer à l'heure locale peut déplacer une écoute d'un jour à l'autre dans les graphiques.
- **Traduction** : les erreurs du serveur sont en français ; les listes intelligentes fournies sont enregistrées en base avec leur nom français.
- **Lecture dans le navigateur** : ne doit pas créer une seconde file ni une seconde comptabilité des écoutes.

## 5. Dépendances
Aucune nouvelle dépendance d'exécution n'est nécessaire à ce stade. Prochaine migration libre : 008.
