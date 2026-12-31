#!/usr/bin/env bash
set -euo pipefail
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
work=$(mktemp -d "$PWD/r88-rtl-replay.XXXXXX")
cd "$work"
git clone --depth 1 https://github.com/SlithyMatt/rocket88.git cpu
git -C cpu fetch --depth 1 origin 2b9f0eadfb3f207eca8fb8ae2398c240d244a5eb
git -C cpu checkout --detach 2b9f0eadfb3f207eca8fb8ae2398c240d244a5eb
python3 "$src/monitor.py" cpu/verilog/sim/tb_Rocket88.v tb_irq_count.v
# For a locally extracted Debian package, set IVERILOG, VVP and optionally IVL_DIRECTORY.
args=()
if [[ -n "${IVL_DIRECTORY:-}" ]]; then args+=(-B "$IVL_DIRECTORY"); fi
"${IVERILOG:-iverilog}" "${args[@]}" -g2012 -s tb_Rocket88 -o tb.vvp tb_irq_count.v cpu/verilog/Rocket88.v cpu/verilog/r88_*.v
"${VVP:-vvp}" tb.vvp > normal.log
"${VVP:-vvp}" tb.vvp +fastclk > fast.log
for f in normal.log fast.log; do
 grep -F 'PASS: all 287 checks passed' "$f"
 grep -F 'HW_ENTRY vector=fa enabled_steps=10' "$f"
 grep -F 'HW_ENTRY vector=fc enabled_steps=10' "$f"
 test "$(grep -c '^HW_ENTRY' "$f")" -eq 2
done
echo "Verified in $work"
