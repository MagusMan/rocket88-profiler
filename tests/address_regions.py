"""Region selection tests without semihost instrumentation in the fixture ROMs.

Hand-authored bytes use the pinned Rocket88 ISA, not the profiler or assembler
to predict the addresses and exclusive nominal cycles. Interrupt entry uses
the emulator's documented 12-step model (the bare-core RTL discrepancy is
separate). All tests run through the user-facing executable.
"""
from pathlib import Path
import csv
import re
import subprocess
import sys
import tempfile

runner = Path(sys.argv[1]).resolve()
outdir = Path(tempfile.mkdtemp(prefix="address-fixtures.", dir=Path.cwd()))
prefix = bytes.fromhex("F0 F7 00 D0")  # SEI; LDS $D000

def rom(name, code, regions=()):
    data = bytearray(code)
    for address, body in regions:
        if len(data) < address + len(body):
            data.extend(bytes(address + len(body) - len(data)))
        data[address:address + len(body)] = body
    path = outdir / (name + ".R88")
    path.write_bytes(data)
    return path

# Two absolute calls at $0004 and $0007, then an absolute jump to $0004.
# Subroutine: NOP (1), LDA immediate (2), RTS (2). Each call costs 5 cycles.
calls = rom("calls", prefix + bytes.fromhex("4D 20 00 4D 20 00 45 04 00"),
            [(0x20, bytes.fromhex("00 14 02 F2"))])

# Enable a 100us NMI, HLT at 0x17, resume at 0x18. Handler disables
# NMI at 0x40 then RTI. No semihost instructions anywhere.
nmi = rom("nmi", prefix + bytes.fromhex(
    "14 64 1D 1B FE 14 40 1D FC FF 10 1D FD FF 14 01 1D 1A FE F4 00 00 F4"),
    [(0x40, bytes.fromhex("10 1D 1A FE F3"))])

# IRQ vector $0040; clear/re-enable frame IRQ; CLI or SEI; HLT at
# $0016 resumes at $0017. Handler clears/disables IRQ then RTI.
def irq_rom(name, enable):
    return rom(name, prefix + bytes.fromhex(
        "14 40 1D FA FF 10 1D FB FF 14 01 1D 18 FE 1D 19 FE")
        + bytes([0xF1 if enable else 0xF0])
        + bytes.fromhex("F4 00 00 F4"),
        [(0x40, bytes.fromhex("14 01 1D 18 FE 10 1D 19 FE F3"))])
irq = irq_rom("irq", True)
masked = irq_rom("masked_irq", False)

# MMU slot 1 -> physical page 2 or 8, then call logical $2000.
# The physical start and stop are page*0x2000 and +1 (NOP then RTS).
maps = {}
for page in (2, 8):
    maps[page] = rom(f"mmu{page}", prefix + bytes([0x14, page]) +
        bytes.fromhex("1D 02 FE 4D 00 20 F4"), [(page * 0x2000, bytes.fromhex("00 F2"))])

halted = rom("halted", prefix + bytes.fromhex("F4 00 00"))
# Optional semihost enabled: early successful guest exit before stop is a failure.
early_exit = rom("early_exit", prefix + bytes.fromhex("10 1D F3 FE 00 F4"))
# Stop is a semihost write. With stop before actual execution, exit cannot occur.
stop_effect = rom("stop_effect", prefix + bytes.fromhex("14 07 1D F3 FE 00 F4"))

def profile(name, program, start, stop, expected, *, all_hits=None, waits=False, extras=()):
    out = outdir / (name + ".csv")
    args = [str(runner), str(program), str(out),
            "--start", hex(start), "--stop", hex(stop), "--max-frames", "20", *extras]
    run = subprocess.run(args, capture_output=True, text=True, check=True)
    assert not run.stdout, (name, run.stdout)
    assert "region=complete" in run.stderr, (name, run.stderr)
    rows = {row["address"]: row for row in csv.DictReader(out.open())}
    got = {pc: (int(row["timed_hits"]), int(row["timed_steps"]) // 2)
           for pc, row in rows.items() if int(row["timed_steps"])}
    assert got == expected, (name, got, expected)
    assert all(int(row["timed_steps"]) % 2 == 0 for row in rows.values())
    totals = {key: sum(int(row[key]) for row in rows.values()) for key in
              ("all_steps", "timed_steps", "timed_penalty")}
    log = {key: int(v) for key, v in re.findall(r"(\w+)=(\d+)(?:\s|$)", run.stderr)}
    assert totals["all_steps"] == log["all_steps"] == log["emulator_steps"]
    assert totals["timed_steps"] == log["timed_steps"] == log["end_steps"] - log["start_steps"]
    assert totals["timed_penalty"] == log["timed_read_penalty_master_clocks"]
    assert log["timed_work_master_clocks"] == totals["timed_steps"]*8 + totals["timed_penalty"]
    if waits:
        assert log["elapsed_master_clocks"] > log["timed_work_master_clocks"], run.stderr
    else:
        assert log["elapsed_master_clocks"] == log["timed_work_master_clocks"], run.stderr
    for pc, count in (all_hits or {}).items():
        assert int(rows.get(pc, {}).get("all_hits", 0)) == count, (name, pc, rows.get(pc))
    # Repeat on same ROM; exact deterministic outputs.
    again = outdir / (name + "-repeat.csv")
    args[2] = str(again)
    second = subprocess.run(args, capture_output=True, text=True, check=True)
    assert (run.stdout, run.stderr, out.read_bytes()) == (second.stdout, second.stderr, again.read_bytes())
    print(f"{name}: {log['timed_steps']/2:g} cycles, {log['elapsed_master_clocks']} elapsed model clocks")
    (outdir / (name + ".log")).write_text(run.stderr)

profile("calls_start_stop", calls, 4, 0xa,
        {"0x0004":(1,5), "0x0007":(1,5), "0x0020":(2,2), "0x0021":(2,4), "0x0023":(2,4)},
        all_hits={"0x000a":0})
# Start is visited twice; the second visit must not restart the interval.
profile("repeated_start", calls, 0x20, 0xa,
        {"0x0007":(1,5), "0x0020":(2,2), "0x0021":(2,4), "0x0023":(2,4)})
# Stop 0x4 executes before the first start and is only a boundary on return.
profile("stop_before_start", calls, 0x20, 4,
        {"0x0007":(1,5), "0x000a":(1,4), "0x0020":(2,2), "0x0021":(2,4), "0x0023":(2,4)},
        all_hits={"0x0004":1})

profile("nmi_at_stop", nmi, 0x12, 0x18,
        {"0x0012":(1,2), "0x0014":(1,4), "0x0017":(1,2),
         "IRQ":(1,6), "0x0040":(1,2), "0x0041":(1,4), "0x0044":(1,4)},
        all_hits={"0x0018":0, "IRQ":1}, waits=True)
profile("nmi_at_start", nmi, 0x18, 0x19, {"0x0018":(1,1)},
        all_hits={"IRQ":1, "0x0019":0})
profile("irq_at_stop", irq, 0x16, 0x17,
        {"0x0016":(1,2), "IRQ":(1,6), "0x0040":(1,2), "0x0042":(1,4),
         "0x0045":(1,2), "0x0046":(1,4), "0x0049":(1,4)},
        all_hits={"0x0017":0, "IRQ":1}, waits=True)
profile("irq_at_start", irq, 0x17, 0x18, {"0x0017":(1,1)},
        all_hits={"IRQ":1, "0x0018":0})
profile("masked_irq_wake_stop", masked, 0x16, 0x17, {"0x0016":(1,2)},
        all_hits={"IRQ":0, "0x0017":0}, waits=True)
profile("masked_irq_wake_start", masked, 0x17, 0x18, {"0x0017":(1,1)},
        all_hits={"IRQ":0})
profile("physical_mmu2", maps[2], 0x4000, 0x4001, {"0x4000":(1,1)},
        all_hits={"0x4001":0})
profile("physical_mmu8", maps[8], 0x10000, 0x10001, {"0x10000":(1,1)},
        all_hits={"0x10001":0})
profile("stop_has_side_effect", stop_effect, 4, 6, {"0x0004":(1,2)},
        all_hits={"0x0006":0}, extras=("--semihost",))

def reject(name, program, args, status, match):
    out = outdir / (name + ".csv")
    # Failure must never truncate a preexisting output file.
    out.write_bytes(b"sentinel\n")
    run = subprocess.run([str(runner),str(program),str(out),*args],capture_output=True,text=True)
    assert run.returncode == status and match in run.stderr, (name, run.returncode, run.stderr)
    assert out.read_bytes() == b"sentinel\n", name
    print(f"{name}: correctly rejected (exit {status})")

reject("missing_start", halted, ["--start","0x200","--stop","0x5","--max-frames","1"],3,"start_not_reached")
reject("idle_hlt_is_not_stop", halted, ["--start","0x4","--stop","0x5","--max-frames","1"],3,"stop_not_reached")
reject("logical_not_physical", maps[8], ["--start","0x2000","--stop","0x2001","--max-frames","1"],3,"start_not_reached")
reject("early_guest_exit", early_exit, ["--start","0x4","--stop","0x8","--max-frames","1","--semihost"],3,"stop_not_reached")
reject("equal_boundaries", calls, ["--start","0x4","--stop","0x4"],2,"distinct")
reject("missing_stop_argument", calls, ["--start","0x4"],2,"distinct")
reject("invalid_address", calls, ["--start","0x20000000","--stop","0x4"],2,"Invalid")
reject("negative_address", calls, ["--start","-1","--stop","0x4"],2,"Invalid")
reject("repeated_option", calls, ["--start","4","--start","5","--stop","6"],2,"repeated")
reject("zero_frame_limit", calls, ["--start","4","--stop","6","--max-frames","0"],2,"Invalid")
print(f"PASS: 22 region-boundary cases; {outdir}")
