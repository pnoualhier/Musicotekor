#!/usr/bin/env bash
# Install / upgrade / remove / purge test of the .deb in a FRESH debian:trixie container.
# The host system is never modified.
#
#   packaging/tests/run-container-tests.sh OLD.deb NEW.deb
set -euo pipefail
OLD="$(realpath "$1")"; NEW="$(realpath "$2")"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
docker run --rm --network "${MUSICOTEKOR_DOCKER_NETWORK:-host}" \
  -v "$OLD:/debs/old/$(basename "$OLD"):ro" -v "$NEW:/debs/new/$(basename "$NEW"):ro" \
  -v "$HERE/install-upgrade-remove.sh:/install-upgrade-remove.sh:ro" \
  "${MUSICOTEKOR_TEST_IMAGE:-debian:trixie}" \
  bash /install-upgrade-remove.sh "/debs/old/$(basename "$OLD")" "/debs/new/$(basename "$NEW")"
