#!/usr/bin/env bash
# After profiler/replay.sh, pass its freshly generated replay workspace.
set -euo pipefail
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
cd "$1"
work=$(mktemp -d "$PWD/legend-check.XXXXXX")
echo "$work"
cp "$src"/{build.py,runner.c,report.py} "$work/"
SRC="$PWD/bundle/MiSTeRocket-v1.0-beta.5/demos/starfall/starfall.c"
patch -o "$work/starfall-once.c" "$SRC" "$src/static-legend.patch"
python3 "$work/build.py" upstream/emu > "$work/build.log" 2>&1
GCC="$PWD/gcc/r88-gcc-1.0-beta.4-linux-x64/bin/r88-elf-gcc"
CLANG="$PWD/clang/r88-clang-1.0-beta.4-linux-x64/bin/clang"
OBJCOPY="$PWD/gcc/r88-gcc-1.0-beta.4-linux-x64/bin/r88-elf-objcopy"
EMU="$PWD/bundle/MiSTeRocket-v1.0-beta.5/emulator/linux/mremu"
"$GCC" -O2 -DSTARFALL_BENCHMARK=1 -I"$(dirname "$SRC")" -o "$work/gcc-once.elf" "$work/starfall-once.c"
"$CLANG" --target=r88 -O2 -DSTARFALL_BENCHMARK=1 -I"$(dirname "$SRC")" -o "$work/clang-once.elf" "$work/starfall-once.c"
for c in gcc clang; do
 "$OBJCOPY" -O binary "$work/$c-once.elf" "$work/$c-once.R88"
 for mode in baseline once; do
   if [ "$mode" = baseline ]; then path="$c"; else path="$work/$c-once"; fi
   addr=$(readelf -sW "$path.elf" | awk '$8=="text_set_color"{print $2}')
   for run in 1 2; do
     "$work/r88-cycle-profile" "$path.R88" "$work/$c-$mode-$run.csv" "$addr" "$work/$c-$mode-$run.bin" >"$work/$c-$mode-$run.out" 2>"$work/$c-$mode-$run.log"
   done
   for ext in csv bin out log; do cmp "$work/$c-$mode-1.$ext" "$work/$c-$mode-2.$ext"; done
   python3 "$work/report.py" "$path.elf" "$work/$c-$mode-1.csv" --out "$work/$c-$mode-functions.csv"
 done
 cmp "$work/$c-baseline-1.bin" "$work/$c-once-1.bin"
 "$EMU" --headless --no-save --semihost --fixed-random 1 "$work/$c-once.R88" >"$work/$c-once-release.out"
 cmp "$work/$c-once-release.out" "$work/$c-once-1.out"
done
cmp "$work/gcc-baseline-1.bin" "$work/clang-baseline-1.bin"
python3 "$src/check-legend.py" "$work"
