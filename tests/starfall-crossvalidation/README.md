# Starfall cross-validation of v0.2 address-region profiling
December 31, 2026. Against the v0.2 address-region implementation, commit de44491bd6b6080299383a6977502180a7e048c5. MiSTeRocket Beta 5 emulator and r88-backends Beta 4. No new physical hardware run.

## Result: pass for all eight original ROMs

We compared the unchanged original Starfall semihost baseline and legend-once ROMs (both compilers) using the new externally selected physical addresses, and checked both nominal cycle totals and complete per-address timed attribution/penalties against the existing v0.1 references. The ROM hashes were verified; once ROMs matched the prior validated build exactly. No source or binary modification.

| Build | Selected start | Exclusive stop | Legacy cycles | Address cycles | Difference |
|---|---:|---:|---:|---:|---:|
| GCC baseline | 0x0610 | 0x10C7 | 23,484,617 | 23,484,617 | 0 |
| GCC legend once | 0x0610 | 0x10E6 | 18,309,268 | 18,309,268 | 0 |
| Clang baseline | 0x0C17 | 0x26DF | 27,735,727 | 27,735,727 | 0 |
| Clang legend once | 0x0C17 | 0x2726 | 22,625,736 | 22,625,736 | 0 |

Both Clang marker latches are inlined $FEF4 reads at distinct instruction addresses; start and stop coincide with the exact original latch boundaries. Every timed per-PC hit, microstep and penalty matched.

GCC calls a shared helper (its initial instruction is the $FEF4 read at $00CC). Rather than trying to use the same PC as both start and stop, select the two distinct callsites. Both new boundaries are exactly 10 microsteps (five nominal CPU cycles) earlier than the original latches. The **only** per-address difference is one 10-step/9-read-penalty-clock call being attributed to the start callsite in the address-based profile and to the end callsite in the latch-based profile. Every other timed PC and total read penalty matched. All four address profiles repeated byte-for-byte, and the measured reductions remain 22.037% (GCC) and 18.424% (Clang).

## SuperStation One hardware test program ROMs

These are the exact original four frame-timed ROMs previously run on the physical SuperStation One, now independently profiled in the emulator with semihosting disabled. Their SDK seed and frame-aligned start are unchanged. The start and end PCs are the two distinct FRAME_L ($FE12) reads identified in the matching ELF disassembly. For this validation only, a copy of the profiler logs the internal frame counter before the start/stop instruction; the normal v0.2 runner and this diagnostic copy produce byte-identical per-PC CSVs and accounting logs (excluding the two extra frame observations).

| ROM | Start | Stop | Nominal address-mode cycles | Emulated frames observed | Prior physical frame results |
|---|---:|---:|---:|---:|---:|
| GCC baseline | 0x0592 | 0x1064 | 23,477,976 | 256 | 256 (3 runs) |
| GCC legend once | 0x0592 | 0x1071 | 18,302,599 | 200 | 200 (3 runs) |
| Clang baseline | 0x0C30 | 0x2741 | 27,738,620 | 303 | 304 (1 photographed run) |
| Clang legend once | 0x0C30 | 0x2784 | 22,625,557 | 248 | 248 (1 photographed run) |

The hardware-test ROMs differ from the original semihost benchmark binaries (seed/initialization, compiler-generated frame boundary code, reporting). Therefore their nominal cycle values need not equal the first table. Observed model-clock frame counts exactly match the previous stock emulator reports. A separate uninstrumented Beta 5 emulator run to completion again produced the expected 512 iterations and checksum 848188457 for every hardware-test ROM; with semihost disabled, each final screen matched the previous emulator screenshot byte-for-byte (verified SHA-256). The one-frame Clang baseline hardware-versus-emulator difference remains unexplained; this is **not** a new FPGA timing test or proof of exact physical CPU cycles.

## Reproduce

`crosscheck.py` checks the hashes of the v0.2 `runner.c` and `build.py`, so run it with a checkout of that version. Later runners are covered by the top-level replay.

Check out this repository and run its full `bash replay.sh`. Then from a writable directory, point this packet's validation script at the extracted v0.2 source tree and the completed replay's final Workspace line (the folder containing gcc.elf, clang.elf and their toolchains):

```bash
python3 /path/to/rocket88-profiler/tests/starfall-crossvalidation/crosscheck.py /path/to/rocket88-profiler /path/to/rocket88-profile-replay.XXXXXX
```

This generates a new isolated scratch folder, replays all four exact original marker ROMs twice, compares address-based counts against the existing legacy profile CSVs, builds the exact hardware ROMs with `hardware/build.sh`, verifies their hashes and the frame counter observation against the unmodified candidate, and checks the independent original release emulator checksum and final screen hash. Includes recorded raw per-PC profiles and logs; no ROM, artwork, test photos or upstream binaries distributed in this packet. This validation is additive; the prior v0.1 benchmark paths remain available.
