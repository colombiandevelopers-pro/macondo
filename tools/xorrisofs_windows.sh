#!/usr/bin/env bash
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

# GPL-2.0. Bridge separately packaged MSYS2 runtimes without global mount changes.
set -euo pipefail
: "${MACO_XORRISOFS:?Set MACO_XORRISOFS to the SDK xorrisofs executable}"
args=()
for arg in "$@"; do
    if [[ "$arg" =~ ^/[a-zA-Z]/ ]]; then
        # The packaged xorriso runtime uses /cygdrive, unlike devkitPro's
        # /c and /d mount layout. Windows drive colons also confuse mkisofs'
        # file-spec parser, so retain a POSIX path for that runtime.
        args+=("/cygdrive$arg")
    else
        args+=("$arg")
    fi
done
# Prevent the target MSYS2/Cygwin runtime from glob-expanding arguments like '-m .*'
# (which otherwise expands to '.' and '..' across separate runtimes). devkitPro's
# MSYS2 strips MSYS/CYGWIN when spawning children, so bounce through native Python
# when available to preserve noglob for yaul's xorrisofs.
if [[ -n "${MACO_PYTHON:-}" ]]; then
    export MSYS2_ARG_CONV_EXCL='*'
    exec "$MACO_PYTHON" -c '
import os, subprocess, sys
env = os.environ.copy()
env["MSYS"] = "noglob"
env["CYGWIN"] = "noglob"
sys.exit(subprocess.call(sys.argv[1:], env=env))
' "$MACO_XORRISOFS" "${args[@]}"
fi
export MSYS=noglob
export CYGWIN=noglob
exec "$MACO_XORRISOFS" "${args[@]}"
