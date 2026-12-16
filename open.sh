#!/usr/bin/env bash
set -euo pipefail
base="$(cd -- "$(dirname -- "$(readlink -f -- "$0")")" && pwd)"
exec python3 -ISB "$base/laboratorio/session.py" "$@"
