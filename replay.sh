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
bash "$repo/experiments/legend/legend-replay.sh" "$run"
legends=("$run"/legend-check.*)
test "${#legends[@]}" -eq 1
for f in "$repo"/experiments/legend/reference/*; do cmp "$f" "${legends[0]}/${f##*/}"; done
echo "PASS: baseline reference profiles, all fixtures, legend experiment and 512 tilemap checkpoints."
echo "Workspace: $run"
