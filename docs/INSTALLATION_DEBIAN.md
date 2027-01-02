# 💿 Installer Musicotekor sur Debian

> Debian **13 (trixie)** ou plus récent, architecture amd64 (testée). Debian 12 n'est pas prise en charge (voir [`PACKAGING_DEBIAN.md`](PACKAGING_DEBIAN.md#2-compatibilité-vérifiée)).

## 1. Obtenir le paquet

- **Depuis les Releases** (recommandé) : https://github.com/pnoualhier/Musicotekor/releases/latest → `musicotekor_<version>_all.deb` et `musicotekor_<version>_all.deb.sha256` ; vérifiez avec `sha256sum -c musicotekor_<version>_all.deb.sha256`.
- **Depuis la CI** : onglet *Actions* du dépôt → dernier run *CI* réussi sur `main` → artefact **`musicotekor-deb`** (fichier zip contenant `musicotekor_<version>_all.deb`).
- **En le construisant** : `packaging/build-deb.sh` (Debian 13) ou `packaging/docker-build.sh` (conteneur) → `dist-deb/`.

## 2. Installer

```bash
sudo apt install ./musicotekor_1.0.2_all.deb
```

Utilisez `apt` (et non `dpkg -i`) : il installe automatiquement les dépendances (Qt WebEngine, FastAPI, VLC…). Aucune connexion Internet n'est nécessaire **après** l'installation.

L'installation :
- ✅ ajoute la commande `musicotekor`, l'entrée **Musicotekor** dans le menu (Multimédia / Son et vidéo) et son icône ;
- ✅ installe un service utilisateur facultatif, **non activé** ;
- ❌ ne crée **aucun** fichier dans votre dossier personnel (l'application le fait elle-même au premier lancement) ;
- ❌ ne modifie **aucun** paramètre système (inotify, sysctl, démarrage automatique).

## 3. Lancer

| Depuis | Comment |
|---|---|
| Menu des applications | **Musicotekor** |
| Terminal | `musicotekor` |
| Raccourci de bureau | copier `/usr/share/applications/musicotekor.desktop` sur le bureau |
| Navigateur web | `musicotekor --browser` (dans un terminal ; Ctrl+C pour arrêter) |

Autres options : `musicotekor --help`, `--version`, `--paths` (emplacement de vos données), `--backend-only`, `--port`.

Au premier lancement : **Fichier → Ajouter un dossier musical…** (Ctrl+O) ou *Gérer les dossiers* sur l'accueil, puis **Actualiser l'index**. Vos fichiers ne sont jamais déplacés, copiés, renommés ni supprimés.

## 4. Mettre à jour

### Quelle version est installée ?

Menu **Système** de l'application : version installée, **date de sortie**, type d'installation (« Paquet Debian »), emplacements de la configuration et de la base. En terminal : `musicotekor --version` ou `dpkg-query -W musicotekor`.

### Savoir si une nouvelle version existe

Dans **Système → Mises à jour**, le bouton **« Vérifier les mises à jour »** consulte la liste publique des versions sur GitHub et affiche le résultat et la **date de la dernière vérification** (conservée dans `~/.local/state/musicotekor/update_check.json`).

- La vérification n'a lieu **que sur ce clic** : jamais au démarrage, jamais en arrière-plan. C'est le seul accès à Internet de Musicotekor.
- Elle n'envoie aucune donnée personnelle (simple requête avec un identifiant générique `Musicotekor/<version>`).
- Rien n'est téléchargé ni installé automatiquement : si une version plus récente existe, l'écran donne le lien de la release et la commande `apt` à lancer.
- Sans connexion, l'écran l'indique et garde le dernier résultat connu.

### Installer la nouvelle version

```bash
sudo apt install ./musicotekor_<nouvelle_version>_all.deb
```

Seuls les fichiers de l'application sont remplacés. La base, la configuration, les playlists, l'historique, les données Culture et Discovery et les chemins de vos bibliothèques sont conservés, et **aucune réindexation complète** n'est lancée.

Si la nouvelle version modifie la structure de la base, la migration a lieu au premier lancement :
1. une **sauvegarde** de la base est créée d'abord (`~/.local/share/musicotekor/backups/musicotheque_pre-migration-XXX_<date>.db`) ; si elle échoue, **rien n'est migré** ;
2. chaque migration est **atomique** : en cas d'erreur, elle est annulée entièrement et un message indique la migration en cause et la sauvegarde à utiliser.

Les sauvegardes (manuelles et pré-migration) sont limitées aux **20 plus récentes**.

## 5. Vous utilisiez la version de développement (`scripts/install.sh`) ?

- Vos données sont **retrouvées automatiquement** : les dossiers `~/.config/musicotheque`, `~/.local/share/musicotheque`… (ancien nom) sont réutilisés **sur place**, sans déplacement.
- Pour éviter deux entrées dans le menu, retirez l'ancien raccourci (cela ne supprime **aucune** donnée) :

```bash
./Musicotheque/scripts/uninstall.sh
```

## 6. Dépannage

| Symptôme | Cause probable | Solution |
|---|---|---|
| « Un autre backend Musicotekor utilise déjà votre bibliothèque » | Le service utilisateur ou une autre session tourne déjà | `systemctl --user status musicotekor` ; fermez l'autre instance |
| « La base de données n'a pas pu être mise à jour » | Migration en échec (disque plein, droits) | Lire le journal (`musicotekor --paths` → `logs`) ; la base est intacte, une sauvegarde existe |
| Le port 8765 est occupé | Autre programme | `musicotekor --port 8770` (8766 sert à l'accès depuis le téléphone) |
| Pas de son | Aucun moteur audio réel disponible | `sudo apt install python3-vlc vlc-plugin-base`, puis *Paramètres → Lecture audio* |
| Fenêtre blanche | Pilote graphique / WebEngine | `QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu musicotekor`, ou `musicotekor --browser` |
| Nouveaux fichiers non détectés immédiatement | Limite inotify atteinte | Voir [`DESKTOP_INTEGRATION.md`](DESKTOP_INTEGRATION.md#7-surveillance-des-dossiers-inotify) |

Journaux : `~/.local/state/musicotekor/logs/musicotheque.log`.

## 7. Désinstaller

```bash
sudo apt remove musicotekor     # ou : sudo apt purge musicotekor
```

**Dans les deux cas, vos données personnelles et vos fichiers musicaux sont conservés.** Détails : [`UNINSTALLATION_AND_DATA_PRESERVATION.md`](UNINSTALLATION_AND_DATA_PRESERVATION.md).
