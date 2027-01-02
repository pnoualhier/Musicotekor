# 🎚️ Phase 3A — Égaliseur

## 1. Ce que l'utilisateur obtient
Bouton **Égaliseur** dans le lecteur, ou Paramètres → Moteur audio. Dix bandes de 31 Hz à 16 kHz, de −12 à +12 dB, une courbe, huit profils fournis (Neutre, Basses renforcées, Aigus renforcés, Voix, Classique, Jazz, Rock, Pop) et jusqu'à 50 profils personnels. Tout est conservé après redémarrage. Les fichiers musicaux ne sont jamais modifiés.

Désactivé par défaut. Désactivé **ou à plat**, aucun filtre n'est posé : le son est strictement celui d'avant.

## 2. Moteurs (mesuré sur une sortie virtuelle enregistrée)

| Moteur | Égaliseur | Mécanisme | Réglage pendant la lecture |
|---|---|---|---|
| VLC | oui | `AudioEqualizer` de libVLC | immédiat |
| mpv | oui | filtres `equalizer` de FFmpeg | immédiat |
| FFplay | oui | filtre `firequalizer` | le flux redémarre à la même position, brève coupure |
| Qt | non | — | l'interface l'indique et désactive les réglages |

À savoir avant de modifier :
- libVLC **baisse le son de 12 dB** dès que son égaliseur est actif. C'est compensé (`EQUALIZER_LOSS_DB`).
- FFplay accepte le filtre `equalizer` mais **l'ignore**. D'où `firequalizer`.
- `firequalizer` avec mpv ajoute **0,19 s de blanc** entre deux morceaux. D'où `equalizer` pour mpv, qui garde l'enchaînement exact.
- VLC et mpv ont des bandes larges, comme un égaliseur analogique : +12 dB à 1 kHz donne +5,6 dB (VLC) ou +2,5 dB (mpv) aux bandes voisines. FFplay agit bande par bande. Un même profil ne sonne donc pas exactement pareil partout.

## 3. Volume
La puissance moyenne des dix bandes est compensée, pour que l'activation ne change pas nettement le volume. C'est une estimation : elle dépend du contenu réel du morceau. Le gain ReplayGain s'ajoute à l'égaliseur, sans le modifier.

Limite : une forte hausse sur un morceau déjà enregistré très fort peut saturer à plein volume. Il n'y a pas de limiteur.

## 4. Technique
- `backend/player/equalizer.py` : bandes, profils, validation, compensation. `AudioEngine.set_equalizer` : application par moteur. `AudioPlayer._apply_equalizer` : au démarrage, à chaque réglage et au changement de moteur.
- Réglages dans `config.json` (`player.eq_*`), nettoyés à l'écriture. Aucune migration.
- API : `GET`/`PUT /api/player/equalizer`, `POST /api/player/equalizer/profiles`, `DELETE /api/player/equalizer/profiles/{nom}`.
- Corrigé au passage : une valeur `NaN` envoyée à l'API donnait une erreur 500, y compris sur les routes existantes. C'est maintenant un refus 422.

## 5. Tests
| | |
|---|---|
| Simulés | `tests/test_phase3a_equalizer.py` : validation, profils, redémarrage, changement de moteur, moteur sans égaliseur |
| **Son réel** | `tests/test_audio_real_output.py` : fréquences, ReplayGain, réglage en cours de lecture, fondu (VLC), enchaînement (mpv) |
| Interface | `EqualizerDialog.test.tsx`, parcours Playwright, audit axe dans les deux thèmes |

Non essayé : l'écoute sur une vraie carte son.
