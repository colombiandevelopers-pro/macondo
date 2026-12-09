#!/usr/bin/env bash
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
build="${1:-$root/build/exports/benchmark-genesis}"
if [[ "$build" != /* ]]; then build="$root/$build"; fi
exec bash "$root/tools/run_build_port.sh" genesis-benchmark "$root/examples/benchmark/main.maco" "$build/benchmark.pcode" "$build/benchmark.bin"
