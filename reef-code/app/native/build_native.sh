#!/bin/sh
# Build the reef glyph-paint native library next to this script.
# Works on the Linux VM and on Gary's Intel Mac mini (cc is clang there;
# the output is a Mach-O dylib named .so, which ctypes loads fine).
#   sh build_native.sh
# No -march=native: the binary stays portable and -O3 is plenty.
# -ffp-contract=off: no FMA contraction, so boundary cells land exactly
# where the NumPy original puts them.
set -eu
cd "$(dirname "$0")"
CC="${CC:-cc}"
OUT="reef_paint.so"
TMP="reef_paint.so.tmp.$$"
trap 'rm -f "$TMP"' EXIT
"$CC" -O3 -shared -fPIC -std=c11 -Wall -Wextra -ffp-contract=off \
    -fno-math-errno -fno-trapping-math \
    -o "$TMP" reef_paint.c -lm -lpthread
mv "$TMP" "$OUT"
trap - EXIT
echo "built $(pwd)/$OUT"
