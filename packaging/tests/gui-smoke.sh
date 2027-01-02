#!/usr/bin/env bash
# Run INSIDE a fresh Debian container as root: graphical smoke test of the INSTALLED package
# under Xvfb, with a private D-Bus session (no real desktop is touched).
#   window, WM_CLASS / desktop file, single instance, MPRIS media controls, full screen, clean exit.
set -uo pipefail
DEB="$1"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq "$DEB" >/dev/null 2>&1 || { echo "installation impossible"; exit 1; }
apt-get install -y -qq --no-install-recommends xvfb openbox x11-utils x11-apps xdotool dbus-daemon dbus-bin libglib2.0-bin curl jq ffmpeg procps >/dev/null
useradd -m -s /bin/bash alice
cat > /home/alice/gui.sh <<'INNER'
set -uo pipefail
PASS=0; FAIL=0
ok(){ echo "  [OK]   $*"; PASS=$((PASS+1)); }; bad(){ echo "  [FAIL] $*"; FAIL=$((FAIL+1)); }
check(){ local d="$1"; shift; if "$@"; then ok "$d"; else bad "$d"; fi; }
API=http://127.0.0.1:8765/api
export MUSICOTHEQUE_AUDIO_ENGINE=null DISPLAY=:99
# Container-only: Chromium's sandbox needs user namespaces that Docker forbids; no GPU.
export QTWEBENGINE_DISABLE_SANDBOX=1 QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu" LIBGL_ALWAYS_SOFTWARE=1
Xvfb :99 -screen 0 1920x1080x24 -nolisten tcp >/tmp/xvfb.log 2>&1 &
sleep 1
openbox >/tmp/openbox.log 2>&1 &   # a window manager: full screen / minimise need one
sleep 1
mkdir -p ~/Musique-test && for i in 1 2; do ffmpeg -loglevel error -f lavfi -i "sine=frequency=$((300+i*100)):duration=30" -metadata title="Piste $i" -metadata artist="Artiste Test" -metadata album="Album Test" ~/Musique-test/p$i.flac; done

echo "=== Fenêtre de bureau ==="
musicotekor > ~/gui.log 2>&1 &
LAUNCHER=$!
WID=""
for _ in $(seq 120); do WID=$(xdotool search --onlyvisible --classname '^musicotekor$' 2>/dev/null | head -1); [ -n "$WID" ] && break; sleep 0.5; done
check "la fenêtre s'ouvre (titre « $(xdotool getwindowname "$WID" 2>/dev/null) »)" test -n "$WID"
check "WM_CLASS = StartupWMClass du .desktop ($(xprop -id "$WID" WM_CLASS 2>/dev/null | cut -d= -f2))" bash -c "xprop -id $WID WM_CLASS | grep -q '\"musicotekor\", \"Musicotekor\"'"
GEOM=$(xwininfo -id "$WID" | awk '/Width:/{w=$2}/Height:/{h=$2}END{print w"x"h}')
check "taille initiale 1320x840 ($GEOM)" test "$GEOM" = "1320x840"
check "backend local joignable" curl -sf $API/health -o /dev/null
check "l'interface React est servie" bash -c "curl -sf http://127.0.0.1:8765/ | grep -q '<div id=\"root\">'"

echo "=== Instance unique (la fenêtre est d'abord réduite) ==="
xdotool windowminimize --sync "$WID"; sleep 1
check "réduction de la fenêtre" bash -c "xwininfo -id $WID | grep -q 'IsUnMapped'"
OUT=$(timeout 30 musicotekor 2>&1); CODE=$?
check "second lancement : rend la main ($CODE) et signale l'instance ouverte" bash -c "[ $CODE = 0 ] && grep -q 'déjà ouvert' <<< \"$OUT\""
sleep 1
check "la fenêtre existante est restaurée et mise au premier plan" bash -c "xwininfo -id $WID | grep -q 'IsViewable'"
check "toujours une seule fenêtre" test "$(xdotool search --onlyvisible --classname '^musicotekor$' | wc -l)" = 1
check "un seul backend" test "$(pgrep -u alice -fc '[b]ackend.main')" = 1

echo "=== MPRIS (touches multimédias, applets du bureau) ==="
G="gdbus call --session --dest org.mpris.MediaPlayer2.musicotekor --object-path /org/mpris/MediaPlayer2"
check "Identity = Musicotekor" bash -c "$G --method org.freedesktop.DBus.Properties.Get org.mpris.MediaPlayer2 Identity | grep -q Musicotekor"
curl -sf -X POST $API/locations -H 'Content-Type: application/json' -d "{\"path\":\"$HOME/Musique-test\"}" -o /dev/null
curl -sf -X POST $API/scanner/start -H 'Content-Type: application/json' -d '{}' -o /dev/null
for _ in $(seq 60); do [ "$(curl -sf $API/scanner/status | jq -r .running)" = false ] && break; sleep 0.5; done
IDS=$(curl -sf $API/library/tracks | jq -c '[.items[].id]')
curl -sf -X POST $API/player/play -H 'Content-Type: application/json' -d "{\"queue_ids\":$IDS,\"start_index\":0}" -o /dev/null
sleep 1
check "PlaybackStatus = Playing" bash -c "$G --method org.freedesktop.DBus.Properties.Get org.mpris.MediaPlayer2.Player PlaybackStatus | grep -q Playing"
check "Metadata : titre de la piste" bash -c "$G --method org.freedesktop.DBus.Properties.Get org.mpris.MediaPlayer2.Player Metadata | grep -q 'Piste'"
$G --method org.mpris.MediaPlayer2.Player.PlayPause >/dev/null; sleep 0.7
check "PlayPause (touche multimédia) met en pause le lecteur Core" test "$(curl -sf $API/player/status | jq -r .state)" = paused
$G --method org.mpris.MediaPlayer2.Player.Play >/dev/null; $G --method org.mpris.MediaPlayer2.Player.Next >/dev/null; sleep 0.7
check "Next passe à la piste suivante" test "$(curl -sf $API/player/status | jq -r .queue_index)" = 1
check "TrackList : la piste en cours y figure" bash -c "ID=\$($G --method org.freedesktop.DBus.Properties.Get org.mpris.MediaPlayer2.Player Metadata | grep -o '/org/musicotekor/track/[0-9/]*' | head -1); $G --method org.freedesktop.DBus.Properties.Get org.mpris.MediaPlayer2.TrackList Tracks | grep -q \"\$ID'\""
check "CanRaise = true (fenêtre ouverte)" bash -c "$G --method org.freedesktop.DBus.Properties.Get org.mpris.MediaPlayer2 CanRaise | grep -q true"
xdotool windowminimize --sync "$WID"; sleep 1
$G --method org.mpris.MediaPlayer2.Raise >/dev/null; sleep 1.5
check "Raise restaure la fenêtre réduite" bash -c "xwininfo -id $WID | grep -q 'IsViewable'"

echo "=== Plein écran ==="
xdotool windowactivate --sync "$WID" 2>/dev/null || xdotool windowfocus --sync "$WID" 2>/dev/null
xdotool key --clearmodifiers F11; sleep 1.5
GEOM=$(xwininfo -id "$WID" | awk '/Width:/{w=$2}/Height:/{h=$2}END{print w"x"h}')
check "F11 : plein écran ($GEOM)" test "$GEOM" = "1920x1080"
xdotool key --clearmodifiers F11; sleep 1.5
GEOM=$(xwininfo -id "$WID" | awk '/Width:/{w=$2}/Height:/{h=$2}END{print w"x"h}')
check "F11 : retour à la fenêtre ($GEOM)" test "$GEOM" != "1920x1080"

echo "=== Fermeture ==="
xdotool key --clearmodifiers ctrl+q
for _ in $(seq 40); do kill -0 $LAUNCHER 2>/dev/null || break; sleep 0.25; done
if kill -0 $LAUNCHER 2>/dev/null; then echo "  (Ctrl+Q non reçu sans gestionnaire de fenêtres : SIGTERM)"; kill -TERM $LAUNCHER; sleep 3; fi
check "l'application se ferme" bash -c "! kill -0 $LAUNCHER 2>/dev/null"
check "le backend lancé par la fenêtre est arrêté" bash -c "! pgrep -u alice -f '[b]ackend.main' >/dev/null && ! curl -sf $API/health -o /dev/null"
check "aucune trace d'erreur Python dans le journal" bash -c "! grep -q Traceback ~/gui.log"
echo "=== Relancement après fermeture ==="
musicotekor > ~/gui2.log 2>&1 & L2=$!
W2=""; for _ in $(seq 120); do W2=$(xdotool search --onlyvisible --classname '^musicotekor$' 2>/dev/null | head -1); [ -n "$W2" ] && break; sleep 0.5; done
check "relancement possible (pas de verrou résiduel)" test -n "$W2"
sleep 4; xwd -root -silent > /shots/window.xwd 2>/dev/null || true
echo "=== Plantage simulé (kill -9) puis relancement ==="
pkill -KILL -u alice -f '[d]esktop.main'; pkill -KILL -u alice -f '[b]ackend.main'; sleep 1
musicotekor > ~/gui3.log 2>&1 & L3=$!
W3=""; for _ in $(seq 120); do W3=$(xdotool search --onlyvisible --classname '^musicotekor$' 2>/dev/null | head -1); [ -n "$W3" ] && break; sleep 0.5; done
check "redémarre après un plantage (verrous libérés par le noyau)" test -n "$W3"
kill -TERM $L3; sleep 3
echo; echo "RÉSULTAT : $PASS réussis, $FAIL échoués"
echo "--- extrait du journal de la fenêtre ---"; grep -v "^INFO:" ~/gui.log | tail -8
[ "$FAIL" -eq 0 ]
INNER
chown alice: /home/alice/gui.sh
mkdir -p /shots && chown alice: /shots
su alice -c "cd ~ && dbus-run-session -- bash ~/gui.sh"; RC=$?
chmod -R a+r /shots; exit $RC
