#!/usr/bin/env bash
# Build the Musicotekor .deb on Debian 13 (trixie) or later.
#
#   packaging/build-deb.sh               frontend build + package (+ test suite at build time)
#   packaging/build-deb.sh --nocheck     skip the test suite run by debian/rules
#   packaging/build-deb.sh --prebuilt-frontend   reuse an existing Musicotheque/frontend/dist (CI)
#
# Prerequisites (once):  sudo apt install dpkg-dev debhelper dh-python nodejs npm
#                        sudo apt build-dep ./      (test dependencies listed in debian/control)
# Result: ../musicotekor_<version>_all.deb (copied to dist-deb/).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
NOCHECK=0; PREBUILT=0
for arg in "$@"; do
  case "$arg" in
    --nocheck) NOCHECK=1 ;;
    --prebuilt-frontend) PREBUILT=1 ;;
    -h|--help) sed -n '2,11p' "$0"; exit 0 ;;
    *) echo "Option inconnue : $arg" >&2; exit 2 ;;
  esac
done

TOOLS="dpkg-buildpackage dh dh_python3"; [ "$PREBUILT" -eq 1 ] || TOOLS="$TOOLS npm"
for tool in $TOOLS; do
  command -v "$tool" >/dev/null 2>&1 || { echo "Outil manquant : $tool (voir l'en-tête de ce script)." >&2; exit 1; }
done

if [ "$PREBUILT" -eq 1 ]; then
  [ -f Musicotheque/frontend/dist/index.html ] || { echo "--prebuilt-frontend : Musicotheque/frontend/dist absent." >&2; exit 1; }
  echo "==> Frontend : build existant réutilisé"
else
  echo "==> Frontend (npm ci && npm run build)"
  ( cd Musicotheque/frontend && npm ci --no-audit --no-fund && npm run build )
fi

echo "==> Paquet Debian"
if [ "$NOCHECK" -eq 1 ]; then export DEB_BUILD_OPTIONS="nocheck ${DEB_BUILD_OPTIONS:-}"; DEB_BUILD_PROFILES="nocheck"; export DEB_BUILD_PROFILES; fi
dpkg-buildpackage -us -uc -b

VERSION="$(dpkg-parsechangelog -S Version)"
mkdir -p dist-deb
cp -v "../musicotekor_${VERSION}_all.deb" "../musicotekor_${VERSION}_"*.buildinfo "../musicotekor_${VERSION}_"*.changes dist-deb/ 2>/dev/null || true
echo "==> dist-deb/musicotekor_${VERSION}_all.deb"
