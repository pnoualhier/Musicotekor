# 🖥️ Intégration au bureau — Musicotekor

> Ce que le paquet Debian apporte au bureau (GNOME, KDE Plasma, Xfce…), comment cela fonctionne et ses limites connues.
> Toutes les commandes passent par le **lecteur Core** existant : il n'existe ni second moteur audio, ni seconde file d'attente.

## 1. Menu et icônes

- Entrée **Musicotekor** (`/usr/share/applications/musicotekor.desktop`), catégories `AudioVideo;Audio;Player;`, validée par `desktop-file-validate`.
- Icône `musicotekor` dans `/usr/share/icons/hicolor/` : 16, 22, 24, 32, 48, 64, 128, 256 et 512 px + SVG. Le dépôt ne contenait aucun logo : l'icône (disque sur fond aux couleurs d'accent de l'interface, `#2dd4bf` → `#0f766e`) a été créée pour le paquet. Source : `packaging/icons/musicotekor.svg` ; PNG régénérés par `packaging/icons/render_icons.py`.
- La fenêtre déclare `WM_CLASS = ("musicotekor", "Musicotekor")` et l'identifiant d'application Wayland `musicotekor` : le bureau l'associe à l'entrée du menu et à son icône (`StartupWMClass=musicotekor`).
- Ouverture de fichiers audio depuis le gestionnaire de fichiers : **non proposée**. Musicotekor ne lit que les morceaux de la bibliothèque indexée ; associer les types MIME audio laisserait croire le contraire.

## 2. Fenêtre

| Comportement | État |
|---|---|
| Taille initiale 1320 × 840, minimum 960 × 640, redimensionnable | ✅ vérifié (Xvfb + openbox) |
| Plein écran : **F11** ou *Affichage → Plein écran* | ✅ vérifié (1920 × 1080 puis retour) |
| Réduction / restauration | ✅ vérifié |
| Fermeture : Ctrl+Q, *Fichier → Quitter*, bouton de fermeture | ✅ vérifié : fenêtre fermée, backend arrêté |
| Interface | Inchangée (aucune refonte graphique) |
| Liens externes (`https://…`, ex. « Voir la version » dans **Système**, sources Culture) | ouverts dans le **navigateur du système** ; la fenêtre elle-même ne quitte jamais le backend local. Seuls les liens `https` cliqués sont transmis. |
| Arrêt pendant le démarrage (SIGTERM, fermeture de session) | le backend lancé est toujours arrêté — corrigé le 01/01/2027 (avant : backend orphelin possible), test `tests/test_launcher_signals.py` |

## 3. Instance unique

Un second lancement (menu, terminal, raccourci) **n'ouvre pas** de deuxième fenêtre : il met la fenêtre existante au premier plan (en la restaurant si elle est réduite ou masquée dans la zone de notification), affiche « Musicotekor est déjà ouvert » et se termine.

Mécanismes, tous deux sans verrou bloqué après un plantage :

| Niveau | Mécanisme | Après un plantage (`kill -9`) |
|---|---|---|
| Fenêtre | `flock` sur `$XDG_RUNTIME_DIR/musicotekor-desktop.sock.lock` + socket `QLocalServer` pour l'activation | Le noyau libère le verrou ; le nouveau lancement supprime le socket périmé |
| Backend | `flock` sur `musicotheque.db.lock` à côté de la base : **un seul backend par base SQLite** | Idem ; un second backend sur la même base est refusé (code de sortie 3, message explicite) |

> ℹ️ Sous **Wayland**, certains compositeurs refusent qu'une application se mette d'elle-même au premier plan : la fenêtre peut alors seulement clignoter dans la barre des tâches. Testé sous X11 (Xvfb + openbox) uniquement.

## 4. Zone de notification et fermeture

Si le bureau fournit une zone de notification (KDE Plasma, Xfce, Cinnamon, MATE ; **GNOME seulement avec l'extension *AppIndicator***), une icône Musicotekor propose :
titre en cours · Lecture / Pause · Piste précédente · Piste suivante · Afficher Musicotekor · **Quitter**.

Fermeture de la fenêtre — comportement explicite, réglable dans **Options** :

| Option *« Réduire dans la zone de notification à la fermeture »* | Effet du bouton de fermeture |
|---|---|
| ❌ décochée (**par défaut**) | Quitte Musicotekor (fenêtre + backend lancé par elle) |
| ✅ cochée | Masque la fenêtre ; la musique continue ; *Quitter* (menu de l'icône, Ctrl+Q, *Fichier → Quitter*) quitte réellement |

Si le bureau n'a pas de zone de notification, l'option est **grisée** (« non prise en charge par ce bureau ») : la réduction n'est jamais imposée.

## 5. Notifications de changement de piste

Une notification (titre, artiste — album) à chaque nouvelle piste, **uniquement si la fenêtre n'est pas au premier plan**, remplacée par la suivante (pas d'empilement). Service standard `org.freedesktop.Notifications` (via `python3-dbus-fast`), repli sur la bulle de la zone de notification.
Désactivation : **Options → Notifications de changement de piste**. Préférences enregistrées dans `~/.config/musicotekor/desktop.json`.

## 6. MPRIS — touches multimédias et applets

Le backend publie `org.mpris.MediaPlayer2.musicotekor` sur le bus de session (paquet recommandé `python3-dbus-fast`). Les touches multimédias du clavier, le panneau média de GNOME, le widget de KDE, `playerctl`, etc. pilotent alors **le lecteur Core**.

| Fonction | Interface MPRIS | État |
|---|---|---|
| Lecture, pause, reprise | `Play`, `Pause`, `PlayPause` | ✅ testé sur D-Bus réel |
| Piste suivante / précédente | `Next`, `Previous` | ✅ testé |
| Arrêt | `Stop` | ✅ testé |
| Position | `Seek`, `SetPosition`, `Position`, signal `Seeked` | ✅ implémenté |
| Titre, artiste, album, artiste de l'album, genre, n° de piste, durée | `Metadata` (`xesam:*`, `mpris:length`) | ✅ testé |
| Pochette | `mpris:artUrl` = `http://127.0.0.1:8765/api/library/albums/<id>/cover` | ✅ implémenté (URL locale) |
| État de lecture | `PlaybackStatus` + `PropertiesChanged` | ✅ testé |
| Volume | `Volume` (lecture/écriture) | ✅ implémenté |
| Répétition / aléatoire | `LoopStatus`, `Shuffle` (lecture/écriture) | ✅ testé |
| Ramener la fenêtre | `Raise`, `CanRaise` (vrai quand la fenêtre de bureau est ouverte) | ✅ testé |
| Morceaux autour de celui en cours | `TrackList` (lecture et `GoTo` ; la file se modifie dans l'application) | ✅ testé |
| Ouverture d'URI, `Quit` | `OpenUri`, `Quit` | ❌ non pris en charge (`CanQuit` = false) |

Désactiver MPRIS : `MUSICOTEKOR_MPRIS=0 musicotekor`. Sans bus de session ou sans `python3-dbus-fast`, l'application démarre normalement sans MPRIS.

Les écoutes déclenchées par les touches multimédias sont comptées **exactement comme les autres** (une session par piste réellement écoutée, aucun doublon : vérifié par test).

## 7. Surveillance des dossiers (inotify)

La surveillance automatique utilise **un « watch » inotify par dossier**. Debian fixe la limite à la mémoire disponible (65 536 mesurés sur une machine Debian 13 à 32 Go), partagée avec les autres applications (IDE, synchronisation…).

- Le paquet **ne modifie jamais** cette limite.
- Si elle est atteinte, Musicotekor l'indique (*Paramètres → Surveillance*) et continue avec une **resynchronisation périodique** (toutes les 5 minutes) : les nouveaux fichiers sont détectés, avec un délai.

Augmentation **facultative**, à votre initiative (≈ 1 Kio de mémoire noyau par watch utilisé, uniquement s'il est utilisé) :

```bash
echo 'fs.inotify.max_user_watches=524288' | sudo tee /etc/sysctl.d/90-musicotekor-inotify.conf
sudo sysctl --system
```

Pour revenir en arrière : `sudo rm /etc/sysctl.d/90-musicotekor-inotify.conf && sudo sysctl --system`.

## 8. Service systemd utilisateur (facultatif)

`/usr/lib/systemd/user/musicotekor.service` démarre le **backend seul** à l'ouverture de session (utile pour MPRIS sans fenêtre, ou pour ouvrir l'interface plus vite). **Il n'est jamais activé par le paquet.** Il tourne avec vos droits (jamais root) et écoute sur 127.0.0.1.

```bash
systemctl --user enable --now musicotekor.service    # activer et démarrer
systemctl --user status musicotekor.service          # état
systemctl --user disable --now musicotekor.service   # arrêter et désactiver
journalctl --user -u musicotekor.service             # journal
```

Quand le service tourne, la fenêtre s'y connecte et **le laisse tourner** à sa fermeture. Sans le service, la fenêtre démarre et arrête son propre backend : l'application reste entièrement utilisable.
Le service ne redémarre pas en boucle si un autre backend utilise déjà la base (code 3) ou si une migration échoue (code 4).

## 9. Ce qui a été vérifié, et comment

| Vérification | Environnement | Outil |
|---|---|---|
| Fenêtre, WM_CLASS, taille, plein écran, réduction/restauration, instance unique, MPRIS, fermeture, relance après plantage | Paquet installé dans `debian:trixie`, Xvfb + openbox, bus D-Bus privé | `packaging/tests/gui-smoke.sh` (22 vérifications) |
| MPRIS ↔ lecteur Core, historique sans doublon | Bus D-Bus privé | `tests/test_desktop_integration.py` |
| Notifications | Faux service `org.freedesktop.Notifications` sur bus privé | idem |
| Zone de notification | **Non vérifiée automatiquement** (Xvfb n'en fournit pas) : seul le cas « non disponible → option grisée, fermeture normale » est exercé | à valider sur KDE/Xfce |
| GNOME / KDE réels, Wayland, touches multimédias physiques | **Non vérifiés** (pas de session graphique réelle dans les tests) | validation manuelle |
