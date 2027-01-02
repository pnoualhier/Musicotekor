#!/usr/bin/env bash
# Static inspection of a built musicotekor .deb (no installation, no root needed).
#   packaging/tests/inspect-deb.sh dist-deb/musicotekor_1.0.0_all.deb
set -euo pipefail
DEB="$1"; FAIL=0
ok(){ echo "  [OK]   $*"; }; bad(){ echo "  [FAIL] $*"; FAIL=1; }
LIST="$(dpkg-deb -c "$DEB" | awk '{print $6}' | sed 's#^\./#/#')"
field(){ dpkg-deb -f "$DEB" "$1"; }
echo "Paquet : $(field Package) $(field Version) ($(field Architecture)), $(du -h "$DEB" | cut -f1), installé : $(field Installed-Size) Kio"
[ "$(field Package)" = musicotekor ] && ok "nom du paquet" || bad "nom du paquet"
[ "$(field Architecture)" = all ] && ok "architecture all (Python + ressources web, sans code compilé)" || bad "architecture"
for f in /usr/bin/musicotekor /usr/lib/musicotekor/backend/main.py /usr/lib/musicotekor/desktop/main.py \
         /usr/lib/musicotekor/desktop/integration.py /usr/lib/musicotekor/backend/player/mpris.py \
         /usr/lib/musicotekor/desktop/texts.py /usr/lib/musicotekor/backend/player/browser_engine.py \
         /usr/lib/musicotekor/backend/remote/gate.py \
         /usr/lib/musicotekor/frontend/dist/index.html /usr/lib/musicotekor/config/config.json \
         /usr/share/applications/musicotekor.desktop /usr/lib/systemd/user/musicotekor.service \
         /usr/share/icons/hicolor/scalable/apps/musicotekor.svg /usr/share/doc/musicotekor/copyright; do
  grep -qx "$f" <<< "$LIST" && ok "$f" || bad "absent : $f"
done
for s in 16 32 48 64 128 256; do grep -qx "/usr/share/icons/hicolor/${s}x${s}/apps/musicotekor.png" <<< "$LIST" || bad "icône ${s}x${s}"; done; ok "icônes 16 à 256 px"
DEV="$(grep -E '/tests?/|node_modules|\.venv|__pycache__|\.pyc$|requirements\.txt|\.tsx?$|package(-lock)?\.json|/scripts/|\.env' <<< "$LIST" || true)"
[ -z "$DEV" ] && ok "aucun fichier de développement" || { bad "fichiers de développement :"; echo "$DEV"; }
grep -q '^/home\|^/etc/sysctl\|^/etc/systemd' <<< "$LIST" && bad "fichier hors périmètre (/home, sysctl, activation systemd)" || ok "rien dans /home, aucun sysctl, aucune activation systemd"
DEPS="$(field Depends)"
for d in python3-fastapi python3-uvicorn python3-sqlalchemy python3-mutagen python3-watchdog python3-pyside6.qtwebenginewidgets "python3-vlc | mpv | ffmpeg"; do
  grep -qF "$d" <<< "$DEPS" && ok "Depends : $d" || bad "Depends sans $d"
done
CTL="$(mktemp -d)"; trap 'rm -rf -- "$CTL"' EXIT
dpkg-deb -e "$DEB" "$CTL"
[ ! -e "$CTL/postrm" ] && ok "pas de script postrm (remove/purge ne lancent aucun script du paquet)" || bad "postrm présent"
for s in preinst postinst prerm postrm; do
  [ -e "$CTL/$s" ] || continue
  if grep -qE 'rm +-[a-zA-Z]*r|\$HOME|/home|systemctl|sysctl' "$CTL/$s"; then bad "$s : opération interdite"; else ok "$s : uniquement py3compile/py3clean"; fi
done
exit $FAIL
