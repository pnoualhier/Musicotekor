#!/bin/bash
# Real audio tests on a private PulseAudio server whose only output is virtual: nothing is heard,
# and the user's sound session is not touched. Needs: pulseaudio pulseaudio-utils ffmpeg python3-numpy.
set -euo pipefail
cd "$(dirname "$0")/.."
for tool in pulseaudio parec pactl ffmpeg; do
  command -v "$tool" >/dev/null || { echo "Outil absent : $tool" >&2; exit 2; }
done
XDG_RUNTIME_DIR="$(mktemp -d)"
export XDG_RUNTIME_DIR PULSE_SERVER="unix:$XDG_RUNTIME_DIR/pulse.sock" MUSICOTEKOR_AUDIO_TESTS=1
unset DISPLAY WAYLAND_DISPLAY DBUS_SESSION_BUS_ADDRESS
pulseaudio --daemonize=no --exit-idle-time=-1 --use-pid-file=no -n \
  -L "module-null-sink sink_name=test rate=44100 norewinds=1" \
  -L "module-native-protocol-unix auth-anonymous=1 socket=$XDG_RUNTIME_DIR/pulse.sock" >/dev/null 2>&1 &
server=$!
trap 'kill "$server" 2>/dev/null || true; rm -rf "$XDG_RUNTIME_DIR"' EXIT
for _ in $(seq 50); do pactl info >/dev/null 2>&1 && break; sleep 0.1; done
pactl set-default-sink test
"${PYTHON:-python3}" -m pytest -p no:cacheprovider tests/test_audio_real_output.py "$@"
