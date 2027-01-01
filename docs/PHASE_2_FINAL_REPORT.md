# 🎚️ Phase 2 — Rapport final

Date : 01/01/2027. Point de départ : version 1.0.2 (commit `6f73ea5`).
Détail : [audit initial](PHASE_2_INITIAL_AUDIT.md) · [2A](PHASE_2A_LIBRARY_PLAYLISTS.md) · [2B](PHASE_2B_ARTWORK_LYRICS_REPLAYGAIN.md) · [2C](PHASE_2C_GAPLESS_CROSSFADE_MPRIS.md) · [2D](PHASE_2D_FTS5_PERFORMANCE.md) · [2E](PHASE_2E_TESTS_ACCESSIBILITY.md)

## A. Résumé
Les cinq sous-phases sont implémentées, validées localement et par la CI GitHub ([exécution sur `cd1e198`](https://github.com/pnoualhier/Musicotekor/actions/runs/53191073647) : 7 contrôles réussis sur 7), puis fusionnées dans `main` par la [pull request n° 1](https://github.com/pnoualhier/Musicotekor/pull/1) (`d4f932f`, [CI réussie](https://github.com/pnoualhier/Musicotekor/actions/runs/53199979039)). Aucune version n'est publiée : la dernière reste la 1.0.2.

Aucune dépendance d'exécution n'est ajoutée. Deux migrations, sans modification des données existantes. Aucun fichier musical n'est déplacé, copié, renommé, supprimé ni réétiqueté.

## B. Par sous-phase

| | Existait | Ajouté | Migration | Limite principale |
|---|---|---|---|---|
| **2A** | Playlists, états de disponibilité, `Ctrl+K` | Import et export M3U/M3U8, purge manuelle confirmée, raccourcis | — | La purge retire aussi l'historique des morceaux purgés (annoncé, sauvegarde préalable) |
| **2B** | Pochettes d'albums en cache | Images d'artistes, paroles, ReplayGain et normalisation | 006 | Le ReplayGain est lu, pas calculé |
| **2C** | File, moteurs, MPRIS partiel | Enchaînement, fondu, `Shuffle`, `LoopStatus`, `Seeked` | — | Fondu avec VLC seulement ; enchaînement exact avec mpv seulement |
| **2D** | Recherche `LIKE`, listes coupées à 500 | FTS5, listes virtuelles, sélection multiple | 007 | Base environ 80 % plus grosse ; deux opérations plus lentes |
| **2E** | 71 + 8 tests | Composants, parcours, audits, audio réel, migration depuis 1.0.2 | — | Aucun essai avec un lecteur d'écran |

Fichiers créés et modifiés, API et choix techniques : dans le document de chaque sous-phase. Dépendances de **développement** : Testing Library, jsdom, Playwright, axe.

## C. Performances mesurées
Bibliothèques synthétiques, machine de développement, médiane de 7 exécutions. Tableau complet en [2D](PHASE_2D_FTS5_PERFORMANCE.md#4-mesures).

| | 10 000 | 50 000 | 100 000 |
|---|---|---|---|
| Recherche d'un mot courant, 1.0.2 → Phase 2 | 6,2 → 2,6 ms | 24 → 8,3 ms | 46 → 14 ms |
| Dernière page de la liste | 8,2 → 3,0 ms | 56 → 4,6 ms | 121 → 6,2 ms |
| Ouvrir « Toute la musique » | 218 ms | 232 ms | 305 ms |
| Défilement | 61 images/s | 60 images/s | 60 images/s |
| Mémoire maximale du processus de mesure, avant / après | 66 / 66 Mo | 77 / 77 Mo | 100 / 99 Mo |
| Recherche d'un artiste (**plus lente**, désormais sans accents) | 0,5 → 1,8 ms | 1,1 → 10 ms | 1,8 → 20 ms |

200 fichiers copiés d'un coup : plus de 40 s → 3,2 s.

## D. Qualité

| Suite | Résultat local | CI GitHub |
|---|---|---|
| `pytest` | 157 réussis, 1 fichier ignoré (audio réel, lancé à part) | 155 réussis, 3 ignorés (audio réel, et deux tests qui demandent PySide6), Python 3.11 et 3.13 |
| — dont migrations et index (`test_phase2d_search_index.py`) | 31 | — |
| — dont D-Bus réel (bus privé) | 2 | — |
| Audio réellement joué et enregistré | VLC 15, après la correction ci-dessous ; mpv 7 et FFplay 7, mesurés avant elle | jamais exécuté (à la demande seulement) |
| Vitest | 48 | 48 |
| TypeScript et build | sans erreur | sans erreur |
| Playwright, parcours | 10 | 10 |
| Playwright, accessibilité | 24 | 24 |
| Paquet Debian | construction : 156 réussis, 2 ignorés avec les bibliothèques de Debian 13 ; inspection 26/26 ; 1.0.2 → Phase 2 → purge 44/44 ; fenêtre Qt 22/22 | construction : 155 réussis, 3 ignorés ; inspection 26/26 ; installation, mise à jour, purge 43/43 ; fenêtre Qt 22/22 |

La CI compte deux tâches de plus : `e2e` (à chaque envoi), exécutée avec succès, et `audio` (à la demande), dont seule la syntaxe est vérifiée.

En CI, la mise à jour du paquet part d'un paquet contenant déjà la Phase 2. Le passage d'un vrai paquet 1.0.2 à la Phase 2 n'a été testé que localement ; la migration d'une base 1.0.2, elle, est testée aux deux endroits par `pytest`.

**Corrigé après la première rédaction**, pendant la relecture de la pull request :
- `764cb66` : avec VLC, quand la durée des tags était fausse, le morceau suivant démarrait presque muet au lieu de son niveau normal. Un test audio de plus.
- `cd1e198` : un test du moteur Qt échouait dans une suite complète lancée avec PySide6. L'application n'était pas en cause.

## E. Conservation des données

| Donnée | Vérification |
|---|---|
| Fichiers musicaux | Empreintes identiques après analyse, lecture par les vrais moteurs, paroles, images, import, export et purge |
| Base, playlists, historique, statistiques, métadonnées, Culture, Discovery | Base produite par la vraie 1.0.2, comparée **table par table** après migration : identique |
| Mise à jour d'un paquet 1.0.2 (construit localement) | Aucun fichier personnel perdu ; base sauvegardée avant sa migration |
| Échec de migration | Base intacte, puis mise à jour réussie |
| Restauration d'une sauvegarde 1.0.2 | Mise à jour aussitôt, données identiques |
| Images éditoriales de Culture | Ni lues ni modifiées par les images d'artistes |
| Statistiques | Une seule écoute par morceau, avec enchaînement comme avec fondu |

Ces vérifications portent sur des bases de test, **pas sur votre base personnelle**. Une sauvegarde est faite automatiquement avant sa migration.

## F. Points restants

**Bloquants** : aucun connu.

**Importants**
- Publier une version : la Phase 2 est dans `main`, pas dans une release.
- Lancer une fois la tâche CI `audio`.
- Écouter l'enchaînement et le fondu sur une vraie carte son (mesures faites sur un serveur PulseAudio virtuel, pas PipeWire).

**Mineurs**
- L'analyse fait encore une requête par fichier nouveau ou modifié.
- Avec VLC, le fondu se termine 1,4 s avant la fin du morceau, 2,2 s en Ogg Vorbis ; cette fin n'est pas jouée.
- Une recherche sans résultat parcourt toute la bibliothèque (140 ms à 100 000 morceaux).
- Une purge laisse les artistes et albums devenus vides.
- L'enregistrement par la boîte de dialogue Qt n'a pas de test automatique.
- Aucun test de migration depuis une version antérieure à 1.0.2.

**Facultatifs**
- Trier les titres accentués à leur place alphabétique (ils viennent après « Z »).
- Moteur Qt utilisable, qui demande une boucle d'évènements dédiée.
- Essai avec Orca ; `lintian` ; mainteneur réel du paquet.

## G. État

| Sous-phase | État |
|---|---|
| 2A — Bibliothèque et playlists | **TERMINÉE ET VALIDÉE** |
| 2B — Images, paroles, ReplayGain | **TERMINÉE ET VALIDÉE** |
| 2C — Enchaînement, fondu, MPRIS | **TERMINÉE ET VALIDÉE** (limites des moteurs ci-dessus) |
| 2D — FTS5 et performances | **TERMINÉE ET VALIDÉE** |
| 2E — Tests et accessibilité | **TERMINÉE ET VALIDÉE** (tâche CI `audio` jamais lancée) |
