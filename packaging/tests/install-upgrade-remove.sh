#!/usr/bin/env bash
# Run INSIDE a fresh Debian container as root (see run-container-tests.sh):
#   install -> use -> upgrade -> remove -> reinstall -> purge,
# checking at every step that personal data and music files are untouched.
# Test data only: generated audio files in /home/alice/Musique-test (never a real library).
set -euo pipefail
OLD_DEB="$1"; NEW_DEB="$2"
export DEBIAN_FRONTEND=noninteractive
PASS=0; FAIL=0
ok()   { echo "  [OK]   $*"; PASS=$((PASS+1)); }
bad()  { echo "  [FAIL] $*"; FAIL=$((FAIL+1)); }
check(){ local d="$1"; shift; if "$@"; then ok "$d"; else bad "$d"; fi; }
step() { echo; echo "=== $* ==="; }
as_alice() { su alice -s /bin/bash -c "export MUSICOTHEQUE_AUDIO_ENGINE=null; $*"; }
API=http://127.0.0.1:8765/api

step "Préparation (outils de test uniquement)"
apt-get update -qq
apt-get install -y -qq --no-install-recommends curl jq iproute2 sqlite3 desktop-file-utils >/dev/null
useradd -m -s /bin/bash alice

step "1. Installation : apt install ./$(basename "$OLD_DEB")"
apt-get install -y -qq "$OLD_DEB" > /tmp/apt-install.log 2>&1 || { cat /tmp/apt-install.log; exit 1; }
check "paquet installé ($(dpkg-query -W -f='${Version}' musicotekor))" test "$(dpkg-query -W -f='${Status}' musicotekor)" = "install ok installed"
check "commande musicotekor dans le PATH" test "$(command -v musicotekor)" = /usr/bin/musicotekor
check "entrée de menu valide" desktop-file-validate /usr/share/applications/musicotekor.desktop
for s in 16 32 48 64 128 256; do check "icône ${s}x${s}" test -s /usr/share/icons/hicolor/${s}x${s}/apps/musicotekor.png; done
check "service utilisateur installé" test -f /usr/lib/systemd/user/musicotekor.service
check "service utilisateur NON activé" test ! -e /etc/systemd/user/default.target.wants/musicotekor.service
check "aucun fichier sysctl installé" bash -c '! dpkg -L musicotekor | grep -q sysctl'
check "aucun fichier dans /home" bash -c '! dpkg -L musicotekor | grep -q "^/home"'
check "musicotekor --version" bash -c 'as_out=$(su alice -c "musicotekor --version"); [[ "$as_out" == "Musicotekor "* ]]'
check "aucun dossier personnel créé par l'installation" test ! -e /home/alice/.local/share/musicotekor
echo "  Dépendances installées : $(grep -c '^Setting up' /tmp/apt-install.log) paquets (python3-vlc choisi : $(dpkg-query -W -f='${Status}' python3-vlc 2>/dev/null | grep -c installed))"

step "2. Utilisation avec une bibliothèque de TEST"
apt-get install -y -qq --no-install-recommends ffmpeg >/dev/null   # only to generate test audio files
as_alice 'mkdir -p ~/Musique-test/Album && cd ~/Musique-test/Album && for i in 1 2 3; do
  ffmpeg -loglevel error -f lavfi -i "sine=frequency=$((300+i*100)):duration=2" -metadata title="Piste $i" \
    -metadata artist="Artiste Test" -metadata album="Album Test" -metadata track=$i "piste$i.flac"; done'
music_sums() { (cd /home/alice/Musique-test && find . -type f -printf '%p %s %T@\n' | sort; find . -type f -exec sha256sum {} + | sort); }
music_sums > /tmp/music.before
start_backend() { as_alice 'nohup musicotekor --backend-only > ~/backend.log 2>&1 &'; for _ in $(seq 60); do curl -sf $API/health >/dev/null && return 0; sleep 0.5; done; cat /home/alice/backend.log; return 1; }
stop_backend() {
  local t0=$SECONDS
  pkill -TERM -u alice -f "[d]esktop.main" || true
  for _ in $(seq 120); do
    if ! pgrep -u alice -f "[b]ackend.main|[d]esktop.main" >/dev/null; then echo "    (arrêt en $((SECONDS-t0)) s)"; return 0; fi
    sleep 0.25
  done
  echo "    Processus encore présents après $((SECONDS-t0)) s :"; ps -u alice -o pid,stat,etime,args | sed 's/^/      /'
  echo "    Fin du journal du backend :"; tail -25 /home/alice/backend.log | sed 's/^/      /'
  return 1
}
check "le backend démarre" start_backend
check "écoute uniquement sur 127.0.0.1:8765" bash -c 'ss -ltnH | awk "{print \$4}" | grep ":8765$" | grep -qx "127.0.0.1:8765" && ! ss -ltnH | awk "{print \$4}" | grep ":8765$" | grep -vqx "127.0.0.1:8765"'
check "accès depuis le téléphone fermé tant qu'il n'est pas demandé" bash -c '! ss -ltnH | awk "{print \$4}" | grep -q ":8766$"'
check "une seconde instance du backend est refusée" bash -c 'su alice -c "cd /usr/lib/musicotekor && PYTHONPATH=/usr/lib/musicotekor MUSICOTHEQUE_PORT=8799 timeout 20 python3 -m backend.main; echo exit=\$?" > /tmp/second.log 2>&1; grep -q "utilise déjà" /tmp/second.log && grep -q "exit=3" /tmp/second.log' 
curl -sf -X POST $API/locations -H 'Content-Type: application/json' -d '{"path":"/home/alice/Musique-test","label":"Test"}' >/dev/null
curl -sf -X POST $API/scanner/start -H 'Content-Type: application/json' -d '{}' >/dev/null
for _ in $(seq 60); do [ "$(curl -sf $API/scanner/status | jq -r .running)" = "false" ] && break; sleep 0.5; done
IDS=$(curl -sf "$API/library/tracks" | jq -c '[.items[].id]')
check "3 pistes indexées" test "$(echo "$IDS" | jq length)" = 3
PL=$(curl -sf -X POST $API/playlists -H 'Content-Type: application/json' -d '{"name":"Ma playlist de test"}' | jq .id)
for id in $(echo "$IDS" | jq '.[]'); do curl -sf -X POST "$API/playlists/$PL/tracks" -H 'Content-Type: application/json' -d "{\"track_ids\":[$id]}" >/dev/null; done
FIRST=$(echo "$IDS" | jq '.[0]')
curl -sf -X POST "$API/library/tracks/$FIRST/favorite" -H 'Content-Type: application/json' -d '{"favorite":true}' >/dev/null || true
curl -sf -X POST $API/player/play -H 'Content-Type: application/json' -d "{\"track_id\":$FIRST,\"source\":\"library\"}" >/dev/null
sleep 3.5; curl -sf -X POST $API/player/stop >/dev/null
check "écoute enregistrée dans l'historique" test "$(curl -sf "$API/discovery/history" | jq '.items | length')" -ge 1
check "arrêt propre du backend" stop_backend
DB=$(su alice -c "musicotekor --paths" | awk '$1=="database"{print $2}')
CFG=$(su alice -c "musicotekor --paths" | awk '$1=="config_file"{print $2}')
echo "  Base : $DB ; configuration : $CFG"
db_state() { sqlite3 "$DB" "SELECT 'tracks',count(*) FROM tracks; SELECT 'playlists',group_concat(name) FROM playlists; SELECT 'playlist_tracks',count(*) FROM playlist_tracks; SELECT 'history',count(*) FROM listening_history; SELECT 'scans',count(*) FROM scan_history; SELECT 'tracks_rows',group_concat(id||':'||file_mtime||':'||coalesce(indexed_at,'')||':'||coalesce(updated_at,'')) FROM tracks;" 2>&1; }
db_state > /tmp/db.before; cat /tmp/db.before | sed 's/^/    /' | cut -c1-120
sha256sum "$CFG" > /tmp/cfg.before
user_files() { find /home/alice/.config /home/alice/.local/share -type f ! -name '*.lock' ! -name '*-wal' ! -name '*-shm' | sort; }
user_files > /tmp/files.before
SCHEMA_BEFORE=$(sqlite3 "$DB" 'SELECT max(version) FROM schema_migrations')
same_data() { db_state | diff -q - /tmp/db.before >/dev/null && sha256sum -c --quiet /tmp/cfg.before && music_sums | diff -q - /tmp/music.before >/dev/null; }

step "3. Mise à jour : apt install ./$(basename "$NEW_DEB")"
apt-get install -y -qq "$NEW_DEB" >/dev/null
check "version mise à jour ($(dpkg-query -W -f='${Version}' musicotekor))" test "$(dpkg-query -W -f='${Version}' musicotekor)" != "$(dpkg-deb -f "$OLD_DEB" Version)"
check "données, configuration et musique inchangées après la mise à jour" same_data
check "le backend redémarre sur les mêmes données" start_backend
SYS_INFO=$(curl -sf $API/system/info || true)
echo "    Écran Système : version $(echo "$SYS_INFO" | jq -r .version), sortie $(echo "$SYS_INFO" | jq -r .release_date), $(echo "$SYS_INFO" | jq -r .installation.label) ; paquet $(dpkg-query -W -f='${Version}' musicotekor)"
check "écran Système : version du code installé, installation « Paquet Debian »" bash -c '[ "$(echo "$0" | jq -r .installation.type)" = debian ] && [ "$(echo "$0" | jq -r .installation.path)" = /usr/lib/musicotekor ] && [ "$(echo "$0" | jq -r .version)" = "$(cd /usr/lib/musicotekor && python3 -c "import backend; print(backend.__version__)")" ] && [ -n "$(echo "$0" | jq -r .release_date)" ]' "$SYS_INFO"
check "aucune vérification des mises à jour sans clic" bash -c '[ "$(curl -sf '"$API"'/system/info | jq -r .update_check)" = null ] && [ ! -e /home/alice/.local/state/musicotekor/update_check.json ]'
check "toujours 3 pistes, la playlist et l'historique" bash -c "[ \"\$(curl -sf $API/library/tracks | jq '.items|length')\" = 3 ] && curl -sf $API/playlists | jq -e '.. | .name? // empty' | grep -q 'Ma playlist de test'"
sleep 2
check "pas de réindexation complète au redémarrage (scans et pistes identiques)" bash -c "diff <(grep -E '^(scans|tracks_rows)' /tmp/db.before) <(sqlite3 '$DB' \"SELECT 'scans',count(*) FROM scan_history; SELECT 'tracks_rows',group_concat(id||':'||file_mtime||':'||coalesce(indexed_at,'')||':'||coalesce(updated_at,'')) FROM tracks;\")"
check "arrêt propre du backend (après mise à jour)" stop_backend
check "fichiers musicaux inchangés" bash -c 'music_sums() { (cd /home/alice/Musique-test && find . -type f -printf "%p %s %T@\n" | sort; find . -type f -exec sha256sum {} + | sort); }; music_sums | diff -q - /tmp/music.before'
user_files > /tmp/files.upgraded
check "aucun fichier personnel perdu à la mise à jour" test -z "$(comm -23 /tmp/files.before /tmp/files.upgraded)"
check "seuls fichiers ajoutés : les sauvegardes d'avant migration" bash -c '! comm -13 /tmp/files.before /tmp/files.upgraded | grep -v "/backups/musicotheque_pre-migration-"'
if [ "$(sqlite3 "$DB" 'SELECT max(version) FROM schema_migrations')" != "$SCHEMA_BEFORE" ]; then
  check "base sauvegardée avant sa migration" bash -c 'comm -13 /tmp/files.before /tmp/files.upgraded | grep -q "/backups/musicotheque_pre-migration-"'
fi
db_state > /tmp/db.before   # reference after upgrade (no change expected below)
mv /tmp/files.upgraded /tmp/files.before

step "4. Désinstallation : apt remove musicotekor"
apt-get remove -y -qq musicotekor >/dev/null
check "programme supprimé" test ! -e /usr/bin/musicotekor -a ! -e /usr/lib/musicotekor/backend
check "entrée de menu et icônes supprimées" test ! -e /usr/share/applications/musicotekor.desktop -a ! -e /usr/share/icons/hicolor/48x48/apps/musicotekor.png
check "base, configuration, playlists, historique intacts" same_data
check "aucun fichier personnel supprimé" bash -c "diff <(find /home/alice/.config /home/alice/.local/share -type f ! -name '*.lock' ! -name '*-wal' ! -name '*-shm' | sort) /tmp/files.before"

step "5. Réinstallation : les données sont retrouvées"
apt-get install -y -qq "$NEW_DEB" >/dev/null
check "le backend démarre" start_backend
check "3 pistes et la playlist retrouvées" bash -c "[ \"\$(curl -sf $API/library/tracks | jq '.items|length')\" = 3 ] && curl -sf $API/playlists | grep -q 'Ma playlist de test'"
check "arrêt propre du backend (après réinstallation)" stop_backend

step "6. Purge : apt purge musicotekor"
apt-get purge -y -qq musicotekor >/dev/null
check "paquet purgé" bash -c '! dpkg-query -W -f="\${Status}" musicotekor 2>/dev/null | grep -q installed'
check "base, configuration, playlists, historique intacts après purge" same_data
check "aucun fichier personnel supprimé après purge" bash -c "diff <(find /home/alice/.config /home/alice/.local/share -type f ! -name '*.lock' ! -name '*-wal' ! -name '*-shm' | sort) /tmp/files.before"
check "fichiers musicaux intacts après purge" bash -c 'music_sums() { (cd /home/alice/Musique-test && find . -type f -printf "%p %s %T@\n" | sort; find . -type f -exec sha256sum {} + | sort); }; music_sums | diff -q - /tmp/music.before'

echo; echo "RÉSULTAT : $PASS réussis, $FAIL échoués"
[ "$FAIL" -eq 0 ]
