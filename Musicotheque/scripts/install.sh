#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

WITH_DESKTOP=0
WITH_VLC=0
INSTALL_ENTRY=0

for arg in "$@"; do
  case "$arg" in
    --with-desktop) WITH_DESKTOP=1 ;;
    --with-vlc) WITH_VLC=1 ;;
    --all) WITH_DESKTOP=1; WITH_VLC=1 ;;
    --install-desktop-entry) INSTALL_ENTRY=1 ;;
    -h|--help)
      cat <<'EOF'
Usage : ./scripts/install.sh [options]

Options :
  --with-desktop            Installe PySide6 + Qt WebEngine dans .venv
  --with-vlc                Installe python-vlc dans .venv (requiert libvlc5)
  --all                     Active --with-desktop et --with-vlc
  --install-desktop-entry   Installe le raccourci ~/.local/share/applications/musicotheque.desktop
EOF
      exit 0
      ;;
    *)
      echo "Option inconnue : $arg" >&2
      exit 2
      ;;
  esac
done

echo "==> Vérification des dépendances système Debian"
for cmd in python3 node npm; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Erreur : '$cmd' est introuvable. Installez-le via apt (ex: sudo apt install python3 python3-venv nodejs npm)." >&2
    exit 1
  fi
done

if command -v ffplay >/dev/null 2>&1; then
  echo "  [OK] ffplay détecté"
else
  echo "  [INFO] ffplay absent (optionnel : sudo apt install ffmpeg)"
fi

if command -v vlc >/dev/null 2>&1 || ldconfig -p 2>/dev/null | grep -q libvlc.so; then
  echo "  [OK] libvlc détecté"
else
  echo "  [INFO] libvlc absent (recommandé : sudo apt install vlc libvlc5)"
fi

if command -v mpv >/dev/null 2>&1; then
  echo "  [OK] mpv détecté"
fi

echo "==> Préparation de l'environnement virtuel Python (.venv)"
if [ ! -d "$ROOT_DIR/.venv" ]; then
  python3 -m venv "$ROOT_DIR/.venv"
fi

VENV_PIP="$ROOT_DIR/.venv/bin/pip"
"$VENV_PIP" install --upgrade pip
"$VENV_PIP" install -r "$ROOT_DIR/backend/requirements.txt"

if [ "$WITH_VLC" -eq 1 ]; then
  echo "==> Installation de python-vlc"
  "$VENV_PIP" install python-vlc
fi

if [ "$WITH_DESKTOP" -eq 1 ]; then
  echo "==> Installation de PySide6 (Qt WebEngine)"
  "$VENV_PIP" install -r "$ROOT_DIR/desktop/requirements.txt"
fi

echo "==> Compilation du frontend React/TypeScript hors ligne"
if [ -d "$ROOT_DIR/frontend" ]; then
  (
    cd "$ROOT_DIR/frontend"
    npm install
    npm run build
  )
fi

if [ "$INSTALL_ENTRY" -eq 1 ]; then
  APPS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
  mkdir -p "$APPS_DIR"
  TARGET="$APPS_DIR/musicotheque.desktop"
  sed "s|@MUSICOTHEQUE_ROOT@|$ROOT_DIR|g" "$ROOT_DIR/scripts/musicotheque.desktop" > "$TARGET"
  chmod 644 "$TARGET"
  echo "==> Raccourci desktop installé : $TARGET"
fi

echo ""
echo "Installation terminée."
echo "Pour lancer Musicothèque : ./scripts/launch.sh"
echo "Pour ouvrir dans le navigateur (repli sans Qt WebEngine) : ./scripts/launch.sh --browser"
