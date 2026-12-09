#!/usr/bin/env bash
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

set -euo pipefail
if [[ $# -ne 4 ]]; then
    echo 'Usage: run_build_port.sh <port> <source.maco> <input.pcode> <output>' >&2
    exit 2
fi
root="$(cd "$(dirname "$0")/.." && pwd)"
config="$root/maco.config"
host=linux
[[ "$(uname -s)" == Darwin ]] && host=macos
python=""
if [[ -f "$config" ]]; then
    python="$(awk -v host="$host" '
        /^[[:space:]]*\[/ { section=$0; sub(/^[[:space:]]*\[/, "", section); sub(/\].*$/, "", section); next }
        /^[[:space:]]*python[[:space:]]*=/ {
            value=$0; sub(/^[^=]*=/, "", value); gsub(/^[[:space:]]+|[[:space:]]+$/, "", value)
            if (section == "common") common=value
            if (section == host) local_python=value
        }
        END { print local_python != "" ? local_python : common }
    ' "$config")"
fi
python="${python:-${MACO_PYTHON:-python3}}"
if [[ "$python" == */* && "$python" != /* ]]; then python="$root/$python"; fi
if ! command -v "$python" >/dev/null 2>&1; then
    echo "Error: cannot find Python '$python'. Install Python 3.9+ or set python in $config." >&2
    exit 1
fi
exec "$python" "$root/tools/build_port.py" --config "$config" "$@"
