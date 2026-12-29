#!/bin/sh
set -eu
cd "$(dirname "$0")"
if ! docker --version >/dev/null 2>&1; then
  echo "Install Docker from https://docs.docker.com/get-docker/ and run Start.command again." >&2
  exit 1
fi
case "$(docker context inspect --format '{{.Endpoints.docker.Host}}')" in
  unix:///*) ;;
  *) echo "Select a local Docker context before using this package." >&2; exit 1 ;;
esac
if ! docker info >/dev/null 2>&1; then
  echo "Starting Docker Desktop. Finish setup if Docker asks."
  if ! docker desktop start --timeout 120; then
    echo "Start Docker with Linux containers and run Start.command again." >&2
    exit 1
  fi
fi
export AGL_LOCAL_USER="${AGL_LOCAL_USER:-$(id -un)}"
echo "Starting AGL Studio and OpenViking. The first download may take several minutes."
docker compose -f compose.yaml up -d --wait --wait-timeout 180
url=$(docker compose -f compose.yaml exec -T studio python -m agl.local open)
case "$url" in
  http://127.0.0.1:8767/#open=*) ;;
  *) echo "Could not open Studio. See README.md." >&2; exit 1 ;;
esac
if [ "${1:-}" = --print-url ]; then
  printf '%s\n' "$url"
elif command -v open >/dev/null 2>&1; then
  open "$url"
elif command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$url"
else
  echo "Private sign-in link for this computer (one use, two minutes)"
  printf '%s\n' "$url"
fi
