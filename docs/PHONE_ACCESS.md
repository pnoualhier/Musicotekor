# 📱 Accès depuis le téléphone

Date : 02/01/2027. Demandé par l'utilisateur après la Phase 3. Non publié.

Un téléphone relié au même réseau Wi-Fi ouvre Musicotekor dans son navigateur : rien à installer, rien ne passe par Internet, aucune musique n'est copiée. **Désactivé par défaut.**

## Mise en route

1. Sur l'ordinateur : **Paramètres → Accès depuis le téléphone**, cocher « Autoriser les téléphones de mon réseau ».
2. Cliquer sur « Associer un téléphone ».
3. Avec l'appareil photo du téléphone, scanner le QR code, ou ouvrir l'adresse affichée et saisir le code.
4. Dans la barre de lecture du téléphone, toucher **« Écouter ici »** pour que le son sorte du téléphone. Sinon, il sert de télécommande.

L'ordinateur doit rester allumé avec Musicotekor ouvert. Pour se passer de la fenêtre, activer le service : `systemctl --user enable --now musicotekor`.

## Ce que le téléphone peut faire

| Permis | Réservé à l'ordinateur |
|---|---|
| Parcourir, rechercher, lire, gérer la file et le volume | Modifier les tags des fichiers |
| Favoris, étoiles, tags personnels, annotations | Dossiers, analyse, purge, sauvegardes |
| Lire les playlists, Culture, Discovery, jeux, paroles | Créer, importer, exporter ou supprimer une playlist |
| Son thème clair ou sombre | Réglages, moteur audio, égaliseur |

## Le son

Il n'y a toujours **qu'un seul lecteur** : file, historique et compteurs sont communs, et le son sort d'un seul endroit à la fois. Si la page du téléphone se ferme, le son revient à l'ordinateur, en pause, au même endroit. Si le téléphone ne répond plus, cela prend environ 6 secondes.

Comme dans tout navigateur : environ 0,1 s de blanc entre les morceaux, pas d'égaliseur, pas de WMA.

## Sécurité

- Le serveur habituel **reste sur `127.0.0.1`**. Une seconde entrée (`backend/remote/gate.py`, port 8766) n'existe que lorsque l'accès est activé.
- Elle ne laisse passer qu'une **liste fermée d'actions**. Une route ajoutée plus tard est refusée tant qu'elle n'y est pas inscrite ; un test compare cette liste à toutes les routes.
- Code à 6 chiffres, valable 5 minutes et une seule fois, annulé après 5 erreurs.
- Chaque téléphone reçoit un secret de 256 bits dans un cookie illisible par la page. L'ordinateur n'en garde qu'une empreinte, dans `remote_devices.json` (lisible par vous seul), à côté de `config.json`.
- Retirer un téléphone coupe aussitôt ses connexions, même un morceau en cours d'envoi.
- Seules les adresses privées, arrivant par une vraie carte réseau, sont acceptées : ni Internet, ni VPN, ni conteneurs. `Host` et `Origin` sont vérifiés.
- **Les échanges ne sont pas chiffrés** (HTTP). Quelqu'un qui espionne le réseau pourrait copier l'accès d'un téléphone : à n'activer que chez soi.

## Si le téléphone n'ouvre pas la page

- Vérifier qu'il est sur le même Wi-Fi, et non en 4G/5G ni sur un réseau « invité ».
- **VPN sur l'ordinateur ou le téléphone** : autoriser les connexions au réseau local dans ses réglages.
- **Pare-feu** : autoriser le port TCP 8766 depuis le réseau local.
- L'adresse de l'ordinateur peut changer. L'adresse à jour est dans les Paramètres ; après un changement, il faut associer de nouveau le téléphone. Réserver une adresse fixe dans la box l'évite.

## Tests

- `tests/test_phone_access.py` : 23 tests, avec de vraies requêtes HTTP et WebSocket.
- `frontend/e2e/phone.spec.ts` : 6 parcours par l'adresse réseau réelle, dans un Chromium qui imite un téléphone Android : association, 9 écrans dans les deux thèmes (accessibilité et largeur), son décodé par la page, retrait de l'accès.
- QR code : identique, module par module, à celui produit par `qrencode`.

**Pas encore essayé** : un vrai téléphone, Safari sur iPhone, l'écoute écran verrouillé. Sur iPhone, le volume ne se règle qu'avec les boutons de l'appareil.
