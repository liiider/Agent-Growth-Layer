#!/bin/sh
set -eu
cd "$(dirname "$0")"
case "$(docker context inspect --format '{{.Endpoints.docker.Host}}')" in
  unix:///*) ;;
  *) echo "Select a local Docker context before using this package." >&2; exit 1 ;;
esac
docker compose -f compose.yaml stop
