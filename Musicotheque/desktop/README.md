# 🖥️ Musicothèque — Desktop (PySide6 + Qt WebEngine)

Lanceur desktop natif pour **Debian Linux** qui encapsule l'interface compilée (`../frontend/dist`) dans une fenêtre **PySide6 + Qt WebEngine** et pilote automatiquement le backend local (`../backend`).

## ✨ Fonctionnalités

- Démarre le backend FastAPI local (`127.0.0.1:8765`) ou se connecte à une instance déjà active
- Attend la disponibilité de `GET /api/health` avant d'afficher la fenêtre
- Restreint strictement la navigation Qt WebEngine au serveur local (`acceptNavigationRequest`)
- Menus natifs :
  - **Fichier** : *Ajouter un dossier musical…* (`Ctrl+O`, via `QFileDialog` → `POST /api/locations`), *Quitter* (`Ctrl+Q`)
  - **Affichage** : *Actualiser* (`F5`), *Plein écran* (`F11`), *Zoom avant / arrière*, *Taille réelle* (`Ctrl+0`)
  - **Aide** : *À propos de Musicothèque*
- Arrête proprement la vue WebEngine et le processus backend à la fermeture (`closeEvent`, `SIGINT`, `SIGTERM`)
- **Repli automatique** vers le navigateur système si `PySide6` ou `QtWebEngineWidgets` n'est pas disponible

## ⚙️ Dépendances

```bash
pip install -r requirements.txt
# ou via les paquets Debian :
sudo apt install -y python3-pyside6.qtwidgets python3-pyside6.qtwebenginewidgets python3-pyside6.qtwebenginecore
```

## ▶️ Lancement & options CLI

```bash
../scripts/launch.sh                 # Fenêtre native (ou repli navigateur auto)
../scripts/launch.sh --browser       # Force le navigateur système
../scripts/launch.sh --backend-only  # Démarre uniquement le backend local
../scripts/launch.sh --no-spawn      # Réutilise un backend déjà démarré
../scripts/launch.sh --host 127.0.0.1 --port 8765 --timeout 25
```
