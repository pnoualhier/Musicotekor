# 🛡️ Désinstallation et préservation des données

> **Principe** : le paquet installe et retire uniquement *ses* fichiers (dans `/usr`). Vos données personnelles et votre musique ne lui appartiennent pas : ni une mise à jour, ni `apt remove`, ni `apt purge` n'y touchent.

## 1. Où sont vos données

`musicotekor --paths` affiche les emplacements réels (sans rien créer).

| Donnée | Emplacement par défaut | Contenu |
|---|---|---|
| Configuration | `~/.config/musicotekor/config.json` | Chemins de vos bibliothèques, moteur audio, volume… |
| Préférences du bureau | `~/.config/musicotekor/desktop.json` | Zone de notification, notifications |
| Base SQLite | `~/.local/share/musicotekor/musicotheque.db` | Index, playlists, favoris, notes, historique, statistiques, données **Culture** et **Discovery** |
| Sauvegardes | `~/.local/share/musicotekor/backups/` | Sauvegardes manuelles et pré-migration (20 plus récentes) |
| Cache | `~/.cache/musicotekor/covers/` | Pochettes extraites (reconstructible) |
| Journaux | `~/.local/state/musicotekor/logs/` | Journal de l'application |
| Musique | Vos dossiers, où qu'ils soient | **Jamais** déplacés, copiés, renommés, modifiés ni supprimés par l'installation, la mise à jour ou la désinstallation |

Variables `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_CACHE_HOME`, `XDG_STATE_HOME` respectées ; surcharges `MUSICOTHEQUE_CONFIG_DIR`, `MUSICOTHEQUE_DATA_DIR`, `MUSICOTHEQUE_DB_PATH`, `MUSICOTHEQUE_CACHE_DIR`, `MUSICOTHEQUE_LOG_DIR`.

**Anciennes installations** : si un dossier à l'ancien nom `musicotheque` existe (version de développement) et que le dossier `musicotekor` correspondant n'existe pas encore, il est **réutilisé sur place**. Rien n'est déplacé, aucune migration de dossiers n'a lieu ; chaque dossier (configuration, données, cache, journaux) est résolu indépendamment.

## 2. Ce que fait chaque opération

| Opération | Fichiers du paquet (`/usr/...`) | Données personnelles | Musique |
|---|---|---|---|
| `sudo apt install ./musicotekor_X.deb` (1ʳᵉ installation) | installés | **rien n'est créé** (l'application les crée au premier lancement) | intacte |
| Mise à jour (`apt install` d'une version plus récente) | remplacés | conservées ; migration de base seulement si nécessaire, **après sauvegarde** | intacte |
| `sudo apt remove musicotekor` | supprimés | **conservées** | intacte |
| `sudo apt purge musicotekor` | supprimés | **conservées** | intacte |

Pourquoi `purge` ne supprime rien chez vous :
- le paquet n'installe **aucun fichier de configuration système** (`/etc`) : il n'y a rien de plus à purger ;
- il n'a **aucun script `postrm`** ; ses seuls scripts (générés par `dh_python3`) compilent ou retirent le bytecode Python de `/usr/lib/musicotekor` ;
- un paquet Debian ne peut de toute façon pas savoir quels utilisateurs ont des données : il n'a pas à parcourir `/home`.

Le service utilisateur facultatif, s'il a été activé, reste activé après `remove` mais ne démarre plus (programme absent). Pour le retirer proprement : `systemctl --user disable musicotekor.service` **avant** la désinstallation.

## 3. Preuves (tests réellement exécutés)

`packaging/tests/install-upgrade-remove.sh`, dans un conteneur `debian:trixie` vierge, avec une bibliothèque de **test** générée (jamais une vraie collection). La base (pistes, playlists, historique, scans, dates d'indexation), la configuration (somme SHA-256) et chaque fichier musical (taille, date, SHA-256) sont comparés avant et après chaque étape :

| Étape | Vérifié |
|---|---|
| Installation 1.0.0 | aucun dossier personnel créé ; service non activé ; aucun sysctl |
| Utilisation | 3 pistes indexées, playlist, favori, écoute enregistrée |
| Mise à jour 1.0.0 → version supérieure | données et musique identiques ; backend relancé sur les mêmes données ; **aucune réindexation** (scans et dates identiques) |
| `apt remove` | programme, menu et icônes retirés ; données, configuration et musique identiques ; aucun fichier personnel supprimé |
| Réinstallation | pistes et playlist retrouvées |
| `apt purge` | données, configuration, musique identiques ; aucun fichier personnel supprimé |

Résultat le 31/12/2026 : **37 vérifications réussies, 0 échec** (voir [`PHASE_1_DEBIAN_PACKAGING_REPORT.md`](PHASE_1_DEBIAN_PACKAGING_REPORT.md)). Le même scénario tourne dans la CI (job *deb-install*).

## 4. Sauvegarder ses données

Depuis l'application : *Paramètres → Sauvegardes*. Ou, application fermée :

```bash
tar -czf musicotekor-sauvegarde-$(date +%F).tar.gz -C ~ .config/musicotekor .local/share/musicotekor
```

(remplacez `musicotekor` par `musicotheque` si `musicotekor --paths` indique l'ancien nom).

## 5. Supprimer ses données (facultatif, manuel, irréversible)

Aucune commande du paquet ne le fait. Si — et seulement si — vous voulez effacer **vos** données Musicotekor après la désinstallation, faites-le vous-même, en connaissance de cause, de préférence après une sauvegarde :

```bash
musicotekor --paths          # à lancer AVANT la désinstallation pour noter les emplacements exacts
rm -r ~/.cache/musicotekor   # cache seul : sans risque, reconstruit au besoin
```

Puis, uniquement si vous renoncez définitivement à votre index, playlists, historique et réglages, supprimez les dossiers `musicotekor` (ou `musicotheque`) affichés par `--paths` dans `~/.config`, `~/.local/share` et `~/.local/state`. **Vos fichiers musicaux ne se trouvent dans aucun de ces dossiers** et ne sont pas concernés.
