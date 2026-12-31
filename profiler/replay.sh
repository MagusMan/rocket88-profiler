#!/usr/bin/env bash
set -euo pipefail
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
work=$(mktemp -d "${PWD}/rocket88-profile-replay.XXXXXX")
echo "New replay workspace: $work"
cd "$work"
git clone --depth 1 --branch v1.0-beta.5 https://github.com/SlithyMatt/misterocket.git upstream
test "$(git -C upstream rev-parse HEAD)" = 87e26682abef9b4a6e15661fb5b2fa294a4f690b
if [[ -n "${R88_ARTIFACT_DIR:-}" ]]; then
  cp "$R88_ARTIFACT_DIR"/{gcc.tar.xz,clang.tar.xz,beta5.zip} .
else
curl -fsSL --retry 2 -o gcc.tar.xz https://github.com/SlithyMatt/r88-backends/releases/download/v1.0-beta.4/r88-gcc-1.0-beta.4-linux-x64.tar.xz
curl -fsSL --retry 2 -o clang.tar.xz https://github.com/SlithyMatt/r88-backends/releases/download/v1.0-beta.4/r88-clang-1.0-beta.4-linux-x64.tar.xz
curl -fsSL --retry 2 -o beta5.zip https://github.com/SlithyMatt/misterocket/releases/download/v1.0-beta.5/MiSTeRocket-v1.0-beta.5.zip
fi
printf '%s\n' '5d7782917506b6b7803637e79c768212215b2b40e0851fab3a0400e24864a582  gcc.tar.xz' '094b823e3440621c14d0d25bfc60e3b18d9b864717d67bc87316bba720cb1a7e  clang.tar.xz' 'b5f1b832a0ad2fdb68401e2bcc2bca4e4e268a084888eabe5f0e7f71baeab80d  beta5.zip' | sha256sum -c
mkdir gcc clang bundle prototype
tar -xf gcc.tar.xz -C gcc
tar -xf clang.tar.xz -C clang
unzip -q beta5.zip -d bundle
cp "$src"/{build.py,runner.c,report.py} prototype/
GCC="$PWD/gcc/r88-gcc-1.0-beta.4-linux-x64/bin/r88-elf-gcc"
CLANG="$PWD/clang/r88-clang-1.0-beta.4-linux-x64/bin/clang"
OBJCOPY="$PWD/gcc/r88-gcc-1.0-beta.4-linux-x64/bin/r88-elf-objcopy"
EMU="$PWD/bundle/MiSTeRocket-v1.0-beta.5/emulator/linux/mremu"
SRC="$PWD/bundle/MiSTeRocket-v1.0-beta.5/demos/starfall/starfall.c"
"$GCC" -O2 -DSTARFALL_BENCHMARK=1 -o gcc.elf "$SRC"
"$CLANG" --target=r88 -O2 -DSTARFALL_BENCHMARK=1 -o clang.elf "$SRC"
for c in gcc clang; do "$OBJCOPY" -O binary "$c.elf" "$c.R88"; done
printf '%s\n' 'a7757bbd215305ab9fab48fa6bfb074da55e7c3c5086f6a3adda38470e8bcfb1  gcc.R88' '4468d1ebdb6462f45a20bcfd69de7cdb9813042b42bec2d2569bf01207c54ec8  clang.R88' | sha256sum -c
python3 prototype/build.py upstream/emu
for c in gcc clang; do
 "$EMU" --headless --no-save --semihost --fixed-random 1 "$c.R88" > "$c-baseline.txt"
 prototype/r88-cycle-profile "$c.R88" "$c-profile.csv" > "$c-out.txt" 2> "$c-counts.txt"
 prototype/r88-cycle-profile "$c.R88" "$c-profile-repeat.csv" > "$c-out-repeat.txt" 2> "$c-counts-repeat.txt"
 cmp "$c-baseline.txt" "$c-out.txt"
 cmp "$c-profile.csv" "$c-profile-repeat.csv"
 cmp "$c-out.txt" "$c-out-repeat.txt"
 cmp "$c-counts.txt" "$c-counts-repeat.txt"
 cat "$c-out.txt" "$c-counts.txt"
 python3 prototype/report.py "$c.elf" "$c-profile.csv" --out "$c-functions.csv"
done
echo "Verified: original and instrumented output agree; repeated profiles agree."
