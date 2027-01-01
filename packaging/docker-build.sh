#!/usr/bin/env bash
# Build the .deb inside a clean debian:trixie container (no change to the host system).
#
#   packaging/docker-build.sh [--nocheck]
#
# The repository is exported with `git archive` (tracked files only, plus the working tree
# changes are NOT included: commit first, or pass --worktree to copy the working tree).
# Result: dist-deb/musicotekor_<version>_all.deb
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="${MUSICOTEKOR_BUILD_IMAGE:-debian:trixie}"
NETWORK="${MUSICOTEKOR_DOCKER_NETWORK:-host}"
ARGS=(); WORKTREE=0
for arg in "$@"; do case "$arg" in --worktree) WORKTREE=1 ;; *) ARGS+=("$arg") ;; esac; done

STAGE="$(mktemp -d)"
trap 'rm -rf -- "$STAGE"' EXIT
if [ "$WORKTREE" -eq 1 ]; then
  tar -C "$ROOT" --exclude=.git --exclude=node_modules --exclude=.venv --exclude=dist-deb \
      --exclude=__pycache__ --exclude=.pytest_cache -cf - . | tar -C "$STAGE" -xf -
else
  git -C "$ROOT" archive HEAD | tar -C "$STAGE" -xf -
fi
if [ -n "${MUSICOTEKOR_TEST_VERSION:-}" ]; then
  # Test-only upgrade candidate: a new changelog entry in the staged copy, the repository is untouched.
  { printf 'musicotekor (%s) unstable; urgency=medium\n\n  * Upgrade test build.\n\n -- Musicotekor maintainers <maintainers@musicotekor.invalid>  %s\n\n' \
      "$MUSICOTEKOR_TEST_VERSION" "$(date -R)"; cat "$STAGE/debian/changelog"; } > "$STAGE/debian/changelog.new"
  mv "$STAGE/debian/changelog.new" "$STAGE/debian/changelog"
  # Only the changelog says so: the code's own version does not match, so skip pytest (as the CI does
  # for its +ci1 candidate). The real package is always built with the test suite.
  case " ${ARGS[*]-} " in *" --nocheck "*) ;; *) ARGS+=(--nocheck) ;; esac
fi
mkdir -p "$ROOT/dist-deb"

docker run --rm --network "$NETWORK" -e HOST_UID="$(id -u)" -e HOST_GID="$(id -g)" -v "$STAGE:/src/musicotekor" -v "$ROOT/dist-deb:/out" -w /src/musicotekor "$IMAGE" bash -euo pipefail -c '
  export DEBIAN_FRONTEND=noninteractive
  # Give every file back to the host user, whatever happens (the build runs as "nobody").
  trap "chown -R \"\$HOST_UID:\$HOST_GID\" /src /out" EXIT
  apt-get update -qq
  apt-get install -y -qq --no-install-recommends dpkg-dev debhelper dh-python nodejs npm ca-certificates >/dev/null
  if [[ " '"${ARGS[*]:-}"' " == *" --nocheck "* ]]; then PROFILES="--build-profiles=nocheck"; else PROFILES=""; fi
  apt-get build-dep -y -qq $PROFILES ./ >/dev/null
  chown -R nobody:nogroup /src
  su nobody -s /bin/bash -c "HOME=/tmp/home packaging/build-deb.sh '"${ARGS[*]:-}"'"
  cp -v dist-deb/* /out/
'
