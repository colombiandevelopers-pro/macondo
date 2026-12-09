#!/usr/bin/env bash
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

set -euo pipefail
if [[ $# -ne 3 ]]; then echo 'Usage: build_ps1.sh <source.maco> <input.pcode> <output.cue>' >&2; exit 2; fi
exec bash "$(dirname "$0")/run_build_port.sh" ps1 "$@"
