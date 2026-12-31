#!/usr/bin/env bash
# Replay the complete software milestone and check recorded reference results.
set -euo pipefail
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
work=$(mktemp -d "$PWD/profile-replay.XXXXXX")
echo "Replay workspace: $work"
cd "$work"
bash "$repo/profiler/replay.sh"
shopt -s nullglob
runs=(rocket88-profile-replay.*)
test "${#runs[@]}" -eq 1
run="$work/${runs[0]}"
for c in gcc clang; do
  for f in counts.txt functions.csv out.txt profile.csv; do
    cmp "$run/$c-$f" "$repo/profiler/results/$c-$f"
  done
done
python3 "$repo/tests/fixtures.py" "$run/prototype/r88-cycle-profile"
for f in "$repo"/tests/reference/*.csv; do cmp "$f" "fixtures/${f##*/}"; done
python3 "$repo/tests/address_regions.py" "$run/prototype/r88-cycle-profile"
python3 "$repo/tests/banked.py" "$run/prototype/r88-cycle-profile" "$run/gcc/r88-gcc-1.0-beta.4-linux-x64/bin"
python3 "$repo/tests/stock_rom.py" "$run/prototype/r88-cycle-profile" "$run/bundle/MiSTeRocket-v1.0-beta.5/demos/klondike.R88" "$run/bundle/MiSTeRocket-v1.0-beta.5/demos/hires.R88"
bash "$repo/experiments/legend/legend-replay.sh" "$run"
legends=("$run"/legend-check.*)
test "${#legends[@]}" -eq 1
for f in "$repo"/experiments/legend/reference/*; do cmp "$f" "${legends[0]}/${f##*/}"; done
echo "PASS: baseline profiles, legacy, address and banked fixtures, unmodified Klondike and hires, legend experiment and 512 tilemap checkpoints."
echo "Workspace: $run"
