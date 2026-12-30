#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APPS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
DESKTOP_ENTRY="$APPS_DIR/musicotheque.desktop"
CACHE_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/musicotheque"
DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/musicotheque"

REMOVE_VENV=0
REMOVE_CACHE=0
REMOVE_DATA=0

for arg in "$@"; do
  case "$arg" in
    --remove-venv) REMOVE_VENV=1 ;;
    --remove-cache) REMOVE_CACHE=1 ;;
    --remove-data) REMOVE_DATA=1 ;;
    -h|--help)
      cat <<'EOF'
Usage : ./scripts/uninstall.sh [options]

Désinstalle proprement les éléments locaux de Musicothèque/Musicotekor.
Ne supprime JAMAIS vos fichiers musicaux originaux.

Options :
  --remove-venv   Supprime l'environnement virtuel Python ($ROOT_DIR/.venv)
  --remove-cache  Supprime le cache local des pochettes (~/.cache/musicotheque)
  --remove-data   Supprime la base SQLite et les sauvegardes (~/.local/share/musicotheque)
EOF
      exit 0
      ;;
    *)
      echo "Option inconnue : $arg" >&2
      exit 2
      ;;
  esac
done

if [ -f "$DESKTOP_ENTRY" ]; then
  rm -f "$DESKTOP_ENTRY"
  echo "[OK] Raccourci desktop supprimé : $DESKTOP_ENTRY"
else
  echo "[INFO] Aucun raccourci desktop trouvé à $DESKTOP_ENTRY"
fi

if [ "$REMOVE_VENV" -eq 1 ]; then
  if [ -d "$ROOT_DIR/.venv" ]; then
    rm -rf "$ROOT_DIR/.venv"
    echo "[OK] Environnement virtuel supprimé : $ROOT_DIR/.venv"
  fi
fi

if [ "$REMOVE_CACHE" -eq 1 ]; then
  if [ -d "$CACHE_DIR" ]; then
    rm -rf "$CACHE_DIR"
    echo "[OK] Cache des pochettes supprimé : $CACHE_DIR"
  fi
fi

if [ "$REMOVE_DATA" -eq 1 ]; then
  if [ -d "$DATA_DIR" ]; then
    read -r -p "Confirmer la suppression définitive de $DATA_DIR (base SQLite et sauvegardes) ? [oui/NON] " reply
    if [ "$reply" = "oui" ]; then
      rm -rf "$DATA_DIR"
      echo "[OK] Données locales supprimées : $DATA_DIR"
    else
      echo "[INFO] Suppression des données annulée."
    fi
  fi
fi

echo "Désinstallation terminée. Vos fichiers musicaux d'origine n'ont jamais été modifiés."
