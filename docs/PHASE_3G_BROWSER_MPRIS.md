# Phase 3G — Lecture dans le navigateur et compléments MPRIS

## Lecture dans le navigateur

**Paramètres → Moteur de lecture audio → Navigateur** : le son sort dans une page de Musicotekor au lieu du serveur.
Ce choix n'est jamais fait automatiquement.

### Un seul lecteur

« Navigateur » est un moteur de plus, au même titre que VLC ou mpv (`backend/player/browser_engine.py`). File d'attente,
enchaînement, historique, compteurs, raccourcis et MPRIS restent ceux du lecteur Core. La page
(`frontend/src/utils/browserOutput.ts`) ne décide de rien :

1. l'état du lecteur lui dit quoi jouer (`output` : page choisie, numéro de chargement, numéro de déplacement, position, gain) ;
2. elle lit `/api/library/tracks/{id}/stream` (fichiers indexés des dossiers autorisés, requêtes `Range`) ;
3. elle signale ce qui se passe : progression chaque seconde, fin, erreur, pause, refus du navigateur.

Les numéros permettent d'ignorer un message en retard, par exemple la fin d'un morceau déjà remplacé.

| Situation | Comportement |
| --- | --- |
| Plusieurs pages ouvertes | Une seule joue. Les autres commandent, et proposent « Écouter ici ». |
| Page fermée | Pause immédiate ; la lecture reprend au même endroit dans une autre page. |
| Page disparue sans prévenir | Pause après 6 s ; ce silence n'est pas compté comme écoute. |
| Lecture automatique refusée | Pause et message ; un clic sur Lecture suffit. |
| Casque débranché, touche du clavier | La pause du navigateur met le lecteur Core en pause. |
| Format ou fichier illisible | Morceau passé et signalé ; arrêt si aucun n'est lisible. |

### Mesures (Chromium 64 bits de Playwright, sans écran)

- Formats lus : MP3, FLAC, Ogg Vorbis, Opus, M4A (AAC), WAV. WMA refusé avec un message.
- Blanc entre deux morceaux : 36 à 101 ms sur 6 enchaînements.

### Limites

- Ni enchaînement sans blanc, ni fondu, ni égaliseur : l'interface l'indique. La normalisation peut baisser le niveau,
  pas l'augmenter.
- Firefox n'a pas été testé.
- Le bureau peut montrer deux lecteurs, Musicotekor et le navigateur. Les deux commandent le même lecteur Core.

**Blind test** : inchangé. Ses extraits gardent leur propre élément audio et ne touchent ni la file, ni l'historique, ni
les compteurs ; c'est vérifié dans le vrai jeu avec ce moteur actif.

## MPRIS

| Élément | État |
| --- | --- |
| `Raise`, `CanRaise` | Ramène la fenêtre de bureau par le canal de l'instance unique. `CanRaise` est faux sans fenêtre (serveur seul, navigateur). |
| `TrackList` | 10 entrées avant et 40 après le morceau en cours, dans l'ordre de lecture, lues dans la file Core à chaque demande. `GoTo` joue l'entrée. Ajout et retrait refusés (`CanEditTracks` faux). |
| `Metadata` | Une entrée de file = un identifiant, même si un morceau y figure deux fois. Mis à jour après l'édition des tags. |
| Position, volume | `Seeked` est aussi émis quand le son du navigateur commence en retard ; volume dans les deux sens. |

Ce que les clients ne garantissent pas :

- GNOME n'affiche pas `TrackList` et ouvre l'application par son fichier `.desktop` plutôt que par `Raise` ; le résultat est
  le même grâce à l'instance unique. Ce point n'a pas été vérifié sur un bureau réel.
- Sous Wayland, le bureau peut signaler la fenêtre au lieu de la mettre au premier plan.
- Beaucoup de clients ne relisent la position que sur `Seeked`.

## Défauts corrigés en chemin

- Un morceau présent deux fois dans la file faisait revenir « Suivant » à sa première place : la file tournait en boucle.
- `Range: bytes=-500` (les 500 derniers octets) renvoyait le début du fichier.
- Les tags modifiés du morceau en cours n'arrivaient ni à la barre de lecture ni au bureau.

## Vérifications

- `tests/test_phase3g_browser_output.py` : page simulée, tous les cas du tableau, historique, WebSocket, droits d'accès.
- `tests/test_phase2c_mpris_dbus.py` : vrai bus D-Bus privé, client séparé.
- `frontend/e2e/browser-output.spec.ts` : vrai navigateur, vrais fichiers ; 15 réussites sur 15 (5 parcours, 3 fois).
- Fenêtre Qt réelle, sans écran et son coupé : lecture dans la fenêtre, `Next`, `Pause`, `Raise` depuis une fenêtre réduite
  puis cachée. Cet essai a montré deux défauts invisibles avec des tests simulés (`CanRaise` toujours faux, clic exigé
  dans la fenêtre de bureau), corrigés depuis.
