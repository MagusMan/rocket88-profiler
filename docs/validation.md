# Original v0.1 validation notes

This document records the v0.1 semihost milestone and physical benchmark checks. For the newer externally selected region mode and stock-ROM validation, see [address-regions.md](address-regions.md).

## Scope and provenance

MiSTeRocket Beta 5 / r88-backends Beta 4. The original baseline and variant results were reproduced independently on Linux (openSUSE Tumbleweed). The pinned bare Rocket88 CPU RTL simulation was also independently reproduced using Icarus 13.0 (original: 12.0). The separate frame-counting test ROMs were run on a physical SuperStation One, using the stock Beta 5 MiSTeRocket core, SYS ID 0x52 (decimal 82), SYS VER 3.

This package is a source-only review candidate reorganized from those validated experiments. Reference CSVs, logs, and the original HTML report are included. Raw binary text-tilemap snapshots can be regenerated and are verified by hash rather than checked in. The public candidate includes aggregate observations, no private photos or machine details.

## Known-cycle fixtures

| Fixture | Expected nominal cycles | Result |
|---|---:|---:|
| Two subroutine calls | 25 | 25 |
| MMU slot 1 remapped to physical page 2 | 18 | 18 |
| MMU slot 1 remapped to physical page 8 | 18 | 18 |
| Timer NMI wakes HLT, handler disables timer and returns | 28 per CPU docs; 29 per emulator model | 29 |

The first three fixtures verify exclusive instruction-address attribution; the MMU page-8 case attributes two instructions/three cycles to physical 0x10000–0x10001 (v0.1 counted them in OTHER). The NMI fixture verifies the emulator's own accounting, not independent cycle accuracy for interrupts. See [RTL experiment](../rtl/README.md).

## Starfall controls legend

Frame-number 1 draws the static 31-character legend; all subsequent measured updates retain it. Benchmark-only source patch; normal game build remains unchanged. Both toolchains preserved final checksum 848188457 (512 update iterations) and identical whole-text-map snapshots from 512 completed updates. Snapshots: before the second through 512th text_set_color entry (capturing the previous update) and at the final cycle latch; 4,096 bytes each at VRAM $1F000–$1FFFF. All four streams were identical and matched the expected 62 legend bytes. Stream SHA-256:

`44b5b6ee184d93f87223a3e1b635214b2daf3e6f0a7994185333f2e85840520b`

The `text_putc` region fell from 36,726 to 20,885 entries (15,841 fewer, exactly 511 × 31), and from 10,954,588 to 6,233,970 nominal cycles in each compiler build. That is evidence of the shared SDK hotspot, not an explanation for the compiler gap.

Original uninstrumented release emulator output and instrumented output matched; repeated profiles matched byte-for-byte. The fixture and benchmark reference data are in the corresponding directories.

## Physical board check (2026-12-30)

Separate program versions seed the SDK RNG explicitly, align to a video frame, and bracket the same update workload using the hardware frame counter, without relying on emulator semihost cycle counting. Compare only within each metric.

| Compiler | Mode | Emulator elapsed frames | FPGA elapsed frames (photographed) | Checksum |
|---|---|---:|---|---:|
| GCC | baseline | 256 | 256, 256, 256 | 848188457 |
| GCC | legend once | 200 | 200, 200, 200 | 848188457 |
| Clang | baseline | 303 | 304 | 848188457 |
| Clang | legend once | 248 | 248 | 848188457 |

Each result reported 512 iterations. The observed FPGA reduction was 21.875% and 18.421% for GCC and Clang respectively, 56 frames in both cases. The Clang baseline's one-frame difference from emulation remains unexplained. No hardware profiler counter was added or exercised. The FPGA used an unmodified core, no firmware changes. Only one of each Clang hardware variant is included here as independently photo-confirmed.

## Open timing question

The pinned bare CPU RTL testbench counts ten enabled steps for IRQ and NMI entry (five nominal cycles) under both normal and fast clock tests, with all 287 upstream checks passing. Beta 5 emulator `STEPS_INT=12` counts six nominal cycles. The observed difference is at the bare CPU RTL vs instruction model boundary. Neither this test nor the hardware frame checks establish why the extra emulator cycle exists (intentional board approximation, bug, or other reason); do not adjust totals until understood. HLT wait time and external clock/read penalties are separate.

## Limits

- Attribution is by physical SDRAM address, including banked ROM code; I/O and unbacked addresses are bucketed. No self-modifying/dynamically loaded code support, or DWARF, instruction decode, inclusive call stacks.
- Symbol attribution is by linked range; inlined work may reside under another function, and zero-sized assembly labels have inferred boundaries.
- Runner currently needs exactly two semihost cycle-counter reads and a successful program exit; no general arbitrary-ROM timing mode yet.
- Emulator nominal CPU cycles and separate penalties are not real board elapsed time.
- Checksum and text tilemap equality are not full gameplay, pixel, sprite, input responsiveness, or frame-perfect hardware equivalence. These are benchmark-specific results.

## Review-package replay (2026-12-31)

After reorganizing the source tree and changing shell replay invocations to Python 3, the package was run from a new Linux scratch directory using the original pinned upstream archive bytes (verified SHA-256 before extraction and a fresh pinned Git clone). All recorded baseline profiles, fixture CSVs, and legend reference CSVs/logs matched byte-for-byte. The regenerated 512-snapshot text streams passed the combined hash and per-checkpoint legend comparisons. Hardware build script regenerated all four exact previously tested ROM hashes. The bare CPU RTL replay ran again with Icarus 12.0; both normal and fast clock runs passed all 287 checks and measured 10 enabled steps for each IRQ and NMI entry. This was software replay, not another physical board session.
