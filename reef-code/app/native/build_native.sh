#!/bin/sh
# Build the reef glyph-paint native library next to this script.
# Works on Linux and macOS (cc is clang on a Mac;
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
    -o "$TMP" reef_paint.c -lm
mv "$TMP" "$OUT"
trap - EXIT
echo "built $(pwd)/$OUT"
