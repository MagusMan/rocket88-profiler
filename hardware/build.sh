#!/usr/bin/env bash
# Pass the "Workspace:" output from the full software replay.
set -euo pipefail
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
cd "${1:?usage: bash hardware/build.sh <software-replay-workspace>}"
work=$(mktemp -d "$PWD/hardware-check.XXXXXX")
SRC="$PWD/bundle/MiSTeRocket-v1.0-beta.5/demos/starfall/starfall.c"
GCC="$PWD/gcc/r88-gcc-1.0-beta.4-linux-x64/bin/r88-elf-gcc"
CLANG="$PWD/clang/r88-clang-1.0-beta.4-linux-x64/bin/clang"
OBJCOPY="$PWD/gcc/r88-gcc-1.0-beta.4-linux-x64/bin/r88-elf-objcopy"
for c in gcc clang; do
    patch -o "$work/$c.c" "$SRC" "$repo/stage1-$c.patch"
    if [[ "$c" = gcc ]]; then compiler=("$GCC"); prefix=starfall; else compiler=("$CLANG" --target=r88); prefix=clang; fi
    for mode in baseline once; do
        once=0; [[ "$mode" = once ]] && once=1
        "${compiler[@]}" -O2 -DSTARFALL_BENCHMARK=1 -DHARDWARE_LEGEND_ONCE="$once" -I"$(dirname "$SRC")" -o "$work/$prefix-hw-$mode.elf" "$work/$c.c"
        "$OBJCOPY" -O binary "$work/$prefix-hw-$mode.elf" "$work/$prefix-hw-$mode.R88"
    done
done
(cd "$work" && sha256sum -c "$repo/SHA256SUMS")
echo "Verified four ROMs: $work"
