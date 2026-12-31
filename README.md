# Rocket88 cycle profiler

**v0.2 developer-review prototype:** deterministic, instruction-address-based profiling for the MiSTeRocket emulator. It accounts for executed CPU microsteps, attributes them to physical PCs, and groups them by linked ELF symbol ranges. The purpose is to help Rocket88 developers find expensive code paths; Starfall is a reproducible test workload, not the project itself.

Initiated and developed by Dot (OpenAI assistant), in collaboration with A.T. Fields, who independently reproduced the experiments on Linux and performed the FPGA checks. Rocket88, MiSTeRocket, the emulator, SDK, toolchains and Starfall are upstream work by SlithyMatt and their respective contributors. This is an independent prototype, not an official tool or endorsed release.

## Quick start

Linux x86-64; requires Git, curl, Python 3, GCC, binutils (readelf), patch, unzip, tar, sha256sum, and the SDL2 runtime. No system packages are installed by the scripts. From a writable checkout:

```bash
bash replay.sh
```

Downloads pinned upstream releases (about 90 MB compressed), verifies their SHA-256 hashes, clones the exact emulator revision, builds a standalone headless profiler, then replays the baseline, tiny ISA-derived fixtures, address-region and banked-code tests, unmodified Klondike and hires profiles, and the legend experiment. A fresh, isolated directory is created; the upstream sources are left unchanged. Results are compared against recorded reference CSVs and logs. The 512 text-tilemap snapshots are regenerated and compared byte-for-byte across variants, with their recorded SHA-256 verified. The checked-in reference data are intentional; no ROMs, executables or toolchain bundles are committed.

For offline use with the same downloaded packages, set `R88_ARTIFACT_DIR` to an absolute directory containing `gcc.tar.xz`, `clang.tar.xz`, and `beta5.zip` (the same pinned assets in `profiler/replay.sh`). The replay still needs a Git clone of the pinned emulator. The cache files are checked before use.

A separate, optional bare-CPU RTL experiment requires Icarus Verilog:

```bash
bash rtl/replay.sh
```

## What you can inspect

- [Example report](profiler/report.html): original static comparison of GCC and Clang build profiles. Open the file locally in a browser.
- [Profiler source](profiler/runner.c), [instrumentation builder](profiler/build.py), [ELF symbol aggregation](profiler/report.py).
- [Recorded function costs](profiler/results/gcc-functions.csv) (GCC) and [Clang](profiler/results/clang-functions.csv), plus per-address CSVs and outputs.
- [Address-region mode (v0.2)](docs/address-regions.md): profile an existing ROM without source edits or semihost markers.
- [Validation and limitations](docs/validation.md), with hardware measurements kept separate from emulator cycles.
- [Starfall address-mode cross-validation](tests/starfall-crossvalidation/README.md): all eight original benchmark and FPGA-test ROMs reproduced, including exact nominal cycle agreement with the original marker-based profiler.
- [Hardware ROM build](hardware/README.md), using the unmodified official Beta 5 core; the physical experiment measures elapsed video frames, not profiled instruction cycles.

## What the prototype measures

The runner adds a small hook to a generated copy of upstream `emu/machine.c`. Each instruction's pre-step MMU-mapped physical PC, microsteps and read penalties are recorded. Hardware interrupt entry is counted separately. The sum of microsteps is checked against the emulator counter; the timed section is delimited by externally selected physical instruction addresses, or in legacy mode by the first and second reads of the semihost cycle-counter low byte ($FEF4). The matching unstripped ELF maps physical addresses to flat ROM function regions. Sized symbols have exact linked ranges; zero-sized labels use inferred ranges. Overlaps are explicitly identified.

Nominal CPU cycles = microsteps / 2. Read penalties are accumulated separately in master clocks. These counts are not elapsed board clocks, wall time, hardware cycles, or inclusive call-stack time.

For an existing checkout of the **exact pinned** emulator, you can profile an unmodified ROM directly. Example with the official Klondike ROM and addresses recovered from its byte-identical assembler listing:

```bash
python3 profiler/build.py /path/to/misterocket/emu
profiler/r88-cycle-profile klondike.R88 init.csv --start 0x0003 --stop 0x0031
```

The first executed start PC is included; the first subsequently executable stop PC is excluded, even when a pending IRQ/NMI preempts it. No semihosting by default; no program exit required. Missing boundaries are a reported failure and do not overwrite the CSV. See [address region semantics and tests](docs/address-regions.md).

The original legacy semihost mode remains available for a flat ROM with two timing latches and a successful semihost exit:

```bash
python3 profiler/build.py /path/to/misterocket/emu
profiler/r88-cycle-profile program.R88 profile.csv
python3 profiler/report.py program.elf profile.csv --out functions.csv
```

Use the matching ELF (not a differently linked build). Banked ELFs are supported: functions are reported by the physical address of their bank. The legacy runner requires a successful semihost exit within the frame limit, exactly two markers and fully reconciled totals. The build writes the instrumented source and binary beside the build script. Address regions work without modifying the ROM. Per-address attribution covers all of SDRAM, so [banked code](docs/address-regions.md#banked-code) is counted per bank; input-gated or disk-gated paths need further support.

## Example: Starfall benchmark

Same 512 iterations and gameplay checksum 848188457; the optimized variant draws only the unchanged controls legend once. Dynamic HUD work remains unchanged.

| Compiler (-O2) | Baseline emulated cycles | Variant emulated cycles | Reduction |
|---|---:|---:|---:|
| GCC | 23,484,617 | 18,309,268 | 22.04% |
| Clang | 27,735,727 | 22,625,736 | 18.42% |

The shared SDK `text_putc` region accounts for 10,954,588 baseline cycles in both builds. Clang's linked `__mulhi3` range accounts for 2,693,120 cycles in its baseline. Symbol attribution alone is not proof of equivalent computation being absent from GCC.

On a SuperStation One running official Beta 5, the separate frame-timed hardware test reported 256→200 frames (GCC, 3 repeats each), and 304→248 frames (Clang, one photographed run per variant), all with the expected checksum. This corroborates the direction and scale of the optimization in this particular benchmark, not the accuracy of per-instruction hardware timing. See the full measurement notes.

## Cross-validation against Starfall

The address-selected mode independently reproduced the previous GCC/Clang baseline and once variant totals exactly. The four frame-timed test ROMs also reproduced their earlier emulator frame counts and final checksums/screens. The detailed comparison, raw address profiles and optional eight-ROM replay are available in the [cross-validation directory](tests/starfall-crossvalidation/README.md). No new physical FPGA run or exact hardware cycle measurement is claimed.

## Next milestone

1. **Completed in v0.2:** configurable physical-PC start/stop regions, 22 region-boundary tests including IRQ/NMI, and verified address profiles using unmodified Klondike and hires.
2. Support symbol or assembler-listing selected regions, and eventually repeated windows / headless inputs.
3. Improve report generation and source mapping; later consider call-stack profiling.

The bare-core RTL interrupt-entry check also exposed an unresolved emulator/RTL accounting difference. It is documented separately instead of silently changing counts; no hardware interrupt cycle measurement is claimed.

## Upstream and licensing

- [MiSTeRocket v1.0-beta.5](https://github.com/SlithyMatt/misterocket/tree/v1.0-beta.5), commit `87e26682abef9b4a6e15661fb5b2fa294a4f690b`.
- [Rocket88 CPU](https://github.com/SlithyMatt/rocket88/tree/2b9f0eadfb3f207eca8fb8ae2398c240d244a5eb), pinned submodule revision.
- [r88-backends v1.0-beta.4](https://github.com/SlithyMatt/r88-backends/tree/v1.0-beta.4), GCC/Clang toolchains.

MiSTeRocket's GPL v3 license text is included. Upstream software and source excerpts in patches remain subject to their original licenses; replay obtains third-party dependencies directly from their upstream projects. The prototype's original code is licensed GPL-3.0-only, matching the upstream copyleft model.
