"""Banked-code attribution and symbol mapping, with a two-bank fixture.

Usage: python3 banked.py RUNNER R88_BINUTILS_BIN_DIR

Both banks run at logical $A000 (MMU slot 5) and are stored at physical pages 8
and 9. The code is hand-encoded with .byte, using the same instruction costs as
the other fixtures. The GNU toolchain is only used to produce the ELF and ROM.
"""
from pathlib import Path
import csv
import subprocess
import sys
import tempfile

runner, tools = (Path(x).resolve() for x in sys.argv[1:3])
report = Path(__file__).resolve().parent.parent / "profiler/report.py"
work = Path(tempfile.mkdtemp(prefix="banked-fixtures.", dir=Path.cwd()))

# SEI; LDS $D000; then for pages 8 and 9: LDA #page; STA $FE0A; JSR $A000. HLT at $0014.
# bank8: NOP; RTS. bank9: LDA #0; RTS, with no .size so its range is inferred.
(work / "banked.s").write_text("""
.section .text,"ax",@progbits
.type main,@function
main:
.byte 0xF0,0xF7,0x00,0xD0
.byte 0x14,0x08,0x1D,0x0A,0xFE,0x4D,0x00,0xA0
.byte 0x14,0x09,0x1D,0x0A,0xFE,0x4D,0x00,0xA0
.byte 0xF4
.size main,.-main
.section .bank8,"ax",@progbits
.type in_bank8,@function
in_bank8:
.byte 0x00,0xF2
.size in_bank8,.-in_bank8
.section .bank9,"ax",@progbits
.type in_bank9,@function
in_bank9:
.byte 0x14,0x00,0xF2
""")
(work / "banked.ld").write_text("""
SECTIONS {
  .text 0x0000 : { *(.text) }
  .bank8 0xA000 : AT(0x10000) { *(.bank8) }
  .bank9 0xA000 : AT(0x12000) { *(.bank9) }
}
""")
def tool(name, *args):
    subprocess.run([str(tools / ("r88-elf-" + name)), *args], check=True, cwd=work)
tool("as", "-o", "banked.o", "banked.s")
tool("ld", "--no-check-sections", "-e", "0", "-T", "banked.ld", "-o", "banked.elf", "banked.o")
tool("objcopy", "-O", "binary", "banked.elf", "banked.R88")

def profile(name, start, stop, expected, functions):
    out = work / (name + ".csv")
    subprocess.run([str(runner), str(work / "banked.R88"), str(out), "--start", hex(start),
                    "--stop", hex(stop), "--max-frames", "1"], check=True, capture_output=True)
    got = {r["address"]: int(r["timed_steps"]) // 2
           for r in csv.DictReader(out.open()) if int(r["timed_steps"])}
    assert got == expected, (name, got, expected)
    table = work / (name + "-functions.csv")
    subprocess.run([sys.executable, str(report), str(work / "banked.elf"), str(out),
                    "--out", str(table)], check=True, capture_output=True)
    got = {r["symbol_or_region"]: (r["mapping"], float(r["cpu_cycles"]))
           for r in csv.DictReader(table.open())}
    assert got == functions, (name, got, functions)
    print(f"{name}: {sum(expected.values())} cycles attributed by bank")

profile("both_banks", 4, 0x14,
        {"0x0004": 2, "0x0006": 4, "0x0009": 5, "0x000c": 2, "0x000e": 4, "0x0011": 5,
         "0x10000": 1, "0x10001": 2, "0x12000": 2, "0x12002": 2},
        {"main": ("exact", 22), "in_bank8": ("exact", 3), "in_bank9": ("inferred next entry", 4)})
profile("start_in_bank", 0x12000, 0x14,
        {"0x12000": 2, "0x12002": 2},
        {"in_bank9": ("inferred next entry", 4)})
print(f"PASS: banked-code attribution and symbols; {work}")
