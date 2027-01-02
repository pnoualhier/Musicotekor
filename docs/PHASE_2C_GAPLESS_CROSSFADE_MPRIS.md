# 🎚️ Phase 2C — Enchaînement, fondu et MPRIS

## 1. Ce qui existait
Une file avec aléatoire et répétition, cinq moteurs derrière une même interface, MPRIS partiel. Le lecteur constatait la fin d'un morceau toutes les 0,5 s puis chargeait le suivant.

## 2. Principe retenu
Toujours **un seul lecteur, une seule file, un seul moteur actif**.

- Le lecteur annonce au moteur le morceau suivant (`prepare_next`), calculé par la file sans la faire avancer (`peek_next`).
- Le moteur réalise la transition, puis le lecteur la valide à **un seul endroit** (`_monitor_tick`) : une session fermée, un pas dans la file, une écoute comptée.
- Si la file change entre-temps, la préparation est refaite ; la file a toujours raison.
- Arrêt, morceau suivant ou précédent : la préparation est annulée. Pause ou déplacement pendant un fondu : le fondu se termine aussitôt.

## 3. Capacités mesurées
Son réellement produit sur une sortie PulseAudio virtuelle, enregistré puis analysé (Debian 13, VLC 3.0.24, mpv 0.40) : une sinusoïde continue coupée en deux fichiers.

| Moteur | Blanc entre deux morceaux | Fondu |
|---|---|---|
| mpv | **0 ms**, durée exacte (WAV, FLAC, MP3, Opus) | non pris en charge |
| VLC (par défaut) | 0 à 20 ms (WAV, MP3), 40 à 140 ms (Opus), 75 à 180 ms (FLAC) | oui |
| FFplay | 180 à 250 ms, pas d'enchaînement | non pris en charge |

Avant cette phase, l'enchaînement avec VLC laissait environ 300 ms de blanc.

**Limites de libVLC 3** (constatées, non contournées) :
- elle ne restitue pas jusqu'à 90 ms en début ou fin de certains formats : l'enchaînement n'est donc pas exact à l'échantillon ;
- elle ignore les changements de volume à la fin d'un morceau. Le fondu se termine donc avant, et cette fin n'est pas jouée : **1,4 s** en général, **2,2 s** en Ogg Vorbis. Marges mesurées pour WAV, FLAC, MP3, Opus, M4A, AAC, WMA et Ogg Vorbis ; plus courtes, l'ancien morceau reste audible sous le nouveau.
- si le fondu et cette marge dépassent 60 % d'un morceau très court, celui-ci est simplement enchaîné.

Avec VLC, le blanc varie d'un essai à l'autre. Chiffres corrigés le 2 janvier 2027 : les premiers (40 ms en Opus, 80 ms en FLAC) étaient les meilleurs cas. Dix essais alternés, sur une machine occupée par d'autres programmes, donnent la même variation avant et après la Phase 3.

Pour un enchaînement exact : choisir **mpv** dans Paramètres.

## 4. Fondu
- Désactivé par défaut, de 1 à 12 s. Limité au quart du morceau le plus court ; en dessous de 0,5 s, simple enchaînement.
- Amplitudes linéaires de somme constante : mesuré, deux morceaux superposés ne dépassent pas le niveau d'un seul (0,24 à 0,26 pour 0,25).
- Si la durée annoncée par le moteur contredit les tags de plus de 0,5 s, le fondu est abandonné : la fin réelle est attendue et le morceau suivant démarre directement à son niveau normal.

## 5. MPRIS
Ajouté : écriture de `Shuffle` et `LoopStatus`, `xesam:url`, `xesam:discNumber`, signal `Seeked` pour **tout** déplacement (y compris depuis l'application), `SetPosition` hors du morceau ignoré, `CanGoNext`… mis à jour quand la file change, réglages mémorisés comme par l'API HTTP.

Déjà présent et conservé : Play, Pause, PlayPause, Stop, Next, Previous, Seek, Volume, PlaybackStatus, Metadata, Position, pochette.

## 6. Défauts existants corrigés
- **mpv** : la fin d'un morceau n'était pas détectée ; les réponses pouvaient être confondues avec des évènements.
- **VLC** : un fichier illisible bloquait la lecture.
- **Qt** : sans boucle d'évènements Qt, ce moteur reste muet et figé dans le serveur. Il est désormais refusé avec une explication, et n'est plus choisi automatiquement.
- Un moteur configuré puis désinstallé empêchait l'application de démarrer : choix automatique et avertissement.
- Un morceau absent arrêtait la lecture automatique : il est ignoré et signalé.
- « Suivant » et « Précédent » perdaient l'origine de l'écoute dans l'historique.

## 7. Tests

| Type | Fichier |
|---|---|
| Simulés (moteur virtuel) | `test_phase2c_transitions.py` |
| Intégration D-Bus, bus privé réel | `test_phase2c_mpris_dbus.py` |
| **Audio réellement joué et enregistré** | `test_audio_real_output.py` via `scripts/run_audio_tests.sh` |

Les tests audio réels s'ignorent ailleurs. Ils n'utilisent jamais la sortie son de l'utilisateur.

## 8. Migration, dépendances
Aucune. Réglages (`player`) : `gapless`, `crossfade_enabled`, `crossfade_seconds`.

## 9. Non vérifié
Ressenti à l'écoute sur une vraie carte son, et PipeWire : les mesures viennent d'un serveur PulseAudio.
