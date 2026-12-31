"""Replay the unmodified official Beta 5 Klondike and hires ROMs using physical addresses.

These are reproducibility checks against the recorded emulator-model totals,
not an independent hardware cycle oracle. See docs/address-regions.md for
address provenance, independent hand-derived tests and limitations.
"""
from pathlib import Path
import csv
import hashlib
import subprocess
import tempfile
import sys

runner, klondike = (Path(x).resolve() for x in sys.argv[1:3])
hires = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else klondike.with_name("hires.R88")
reference = Path(__file__).resolve().parent / "stock-reference"
work = Path(tempfile.mkdtemp(prefix="stock-rom.", dir=Path.cwd()))
assert hashlib.sha256(klondike.read_bytes()).hexdigest() == (
    "ad1693f67fe0e00c62924310def4ae5326a97e8e09097476cb964faea51057fe"
), "Not the official Beta 5 Klondike ROM"
assert hashlib.sha256(hires.read_bytes()).hexdigest() == (
    "39626a14e86632f107beaf40615655b48e8fb3434a51cc32f4906869185c8453"
), "Not the official Beta 5 hires ROM"

for name, rom, start, stop, expected_steps, expected_elapsed, expected_irq in (
    ("klondike-init", klondike, "0x0003", "0x0031", 2770572, 25425214, 15),
    ("klondike-first-frame", klondike, "0x0031", "0x0051", 754, 1081935, 1),
    ("hires-init", hires, "0x0003", "0x008a", 216442, 1975040, 1),
):
    for run in (1, 2):
        out = work / f"{name}-{run}.csv"
        result = subprocess.run([str(runner), str(rom), str(out), "--start", start,
                                  "--stop", stop, "--max-frames", "300"],
                                 capture_output=True, check=True)
        assert not result.stdout
        assert result.stderr == (reference / f"{name}.log").read_bytes()
        assert out.read_bytes() == (reference / f"{name}.csv").read_bytes()
        rows = {r["address"]:r for r in csv.DictReader(out.open())}
        assert sum(int(r["timed_steps"]) for r in rows.values()) == expected_steps
        assert f"elapsed_master_clocks={expected_elapsed}".encode() in result.stderr
        assert int(rows["IRQ"]["timed_hits"]) == expected_irq
        assert stop not in rows or int(rows[stop]["timed_hits"]) == 0
    print(f"{name}: {expected_steps/2:g} nominal cycles, {expected_elapsed} elapsed model clocks")
print(f"PASS: byte-identical repeated address profiles of unmodified Klondike and hires; {work}")
