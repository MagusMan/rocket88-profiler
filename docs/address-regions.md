# Address-selected profiling (v0.2)

The developer can now profile an unmodified ROM without adding benchmark instructions or semihost exits. This is an emulator-only timing mode; it does not modify the stock ROM or original emulator checkout. It was tested on the Beta 5 emulator and is deliberately separate from the existing semihost replay path.

## Usage

Build against the exact upstream Beta 5 revision (see the main README):

```bash
python3 profiler/build.py /path/to/misterocket/emu
profiler/r88-cycle-profile klondike.R88 init.csv --start 0x0003 --stop 0x0031
profiler/r88-cycle-profile klondike.R88 first-frame.csv --start 0x0031 --stop 0x0051
```

Use numeric physical MMU addresses, in decimal or 0x-prefixed hexadecimal. The start and stop must be different; the first actual instruction execution at start opens the interval, and the first later executable stop closes the interval **before the stop instruction is fetched or executed**. Stop hits before start are ignored; repeated start hits do not restart the interval. No address guesswork or implicit fallback to a semihost marker. Addresses refer to the pre-step physical PC (MMU page × 8192 + offset); an assembler listing/ELF address is a physical address only with identity mapping.

- Address mode has semihost I/O disabled by default. It does not need an exit code. Optional `--semihost` enables emulator debug I/O if a developer explicitly needs it (including guest reads of host stdin). A guest exit before the selected stop is considered an incomplete region.
- Default time budget: 300 calls to the emulator's frame runner (each normally a frame, with an internal safety limit). Override with `--max-frames N` if needed. This is a simulation budget, not a wall-clock timeout. The runner currently has no input replay support and cannot reach code gated behind user input or disk data by itself.
- Optional `--fixed-random BYTE` supports reproducible test ROMs; by default use the emulator's free-running random source. Legacy positional invocation is unchanged, with the original fixed seed and semihost behavior.
- Both boundaries must be reached with fully reconciled counters. Missing start/stop, invalid options and early guest exit fail without opening or overwriting the CSV.
- IRQ and NMI entry are separately attributed. Idle HLT and accepted hardware interrupts do not count as instruction executions at the pending PC. A masked IRQ can wake HLT without taking an interrupt; the resumed instruction is a valid boundary.
- `all_*` CSV totals cover execution from ROM start through the final pre-stop boundary; `timed_*` totals cover only the selected interval. Stop instructions may appear in all totals if they executed before start, but never in the timed interval. Physical instruction addresses anywhere in the 32 MiB SDRAM are shown individually, so code banks are counted separately even though they run at the same logical address. The I/O overlay and addresses beyond SDRAM retain their counts in OTHER.
- Nominal CPU cycles = microsteps/2. The timed read penalty is separately accumulated in modeled 100 MHz master clocks. Work clocks = microsteps × 8 + penalties; elapsed model clocks = emulator master-clock counter at stop minus start, including time spent halted waiting on device events. These are emulator metrics, not exact board timing.

`report.py` aggregates a matching C ELF, flat or banked (see below). An assembly ROM with no ELF can use the raw address CSV and the assembler listing. The next planned refinement is external symbol/listing selection, then richer reports.

## Banked code

A banked ROM maps code from physical pages into a window in logical address space. The CSV records where each instruction is in SDRAM, and `report.py` maps each executable ELF section to that physical range using the load address (LMA) from the ELF program headers:

```bash
python3 profiler/report.py firmware.elf profile.csv --out functions.csv
```

To select `--start` and `--stop` for a banked function, convert its ELF symbol address: physical = section LMA + (symbol address − section VMA). `readelf -sW` gives the symbol's address and section number; `r88-elf-objdump -h` gives each section's VMA and LMA. For example, a function at $BB03 in a section with VMA $A000 and LMA $AA000 is at physical 0xABB03. Code in the identity-mapped main bank keeps its ELF address.

Code copied to RAM at run time is counted by address, but `report.py` cannot name it from its load address.

## Validation

**Independent tiny ROM fixtures:** 22 cases, including calls and returns (20 nominal cycles), a repeated start within subroutine calls (15 cycles), ignored stop-before-start (19 cycles), NMI and IRQ preempting the stop PC (24 cycles each under the emulator model), NMI and IRQ preempting the start PC (1 cycle after the handler), masked IRQ wakeup without interrupt entry, physical MMU page 2 and page 8 boundaries (page 8 is above 64 KiB), stop instruction side-effect exclusion, and malformed/missing/duplicate/equal boundaries, logical-vs-physical confusion and early guest exit. Missing/invalid region tests assert a preexisting sentinel output is left untouched. Each successful fixture is repeated and compared byte-for-byte; all cycle, read-penalty and elapsed-work reconciliation assertions must pass. The raw fixture bytes and exact expected address counts are in [address_regions.py](../tests/address_regions.py). No hardware counter claims; the prior bare-core IRQ vs emulator discrepancy remains open.

**Banked fixture:** [banked.py](../tests/banked.py) runs two functions that share logical address $A000 from physical pages 8 and 9, and checks the per-address counts and `report.py` symbol attribution, including an inferred zero-sized symbol and a region starting inside a bank.

**Stock Klondike (official MiSTeRocket Beta 5 release ROM, completely unmodified):**

| Region | Start → stop (exclusive) | Nominal cycles | Elapsed model master clocks | Executed work clocks |
|---|---|---:|---:|---:|
| Initialization, main until loop | 0x0003 → 0x0031 | 1,385,286 | 25,425,214 | 25,425,214 |
| First loop prefix, wait_frame through before input_update | 0x0031 → 0x0051 | 377 | 1,081,935 | 6,854 |

The first region includes 15 hardware-interrupt entries according to the emulator. The loop prefix includes one interrupt entry and illustrates why cycle counts alone can be misleading: most elapsed time is waiting for the next frame, not executing CPU work.

Address provenance: independently rebuilt `examples/klondike/klondike.asm` from pinned MiSTeRocket source using r88asm from pinned Rocket88 CPU submodule. Assembler listing locates main at $0003, loop at $0031 and lp_input at $0051; the rebuilt ROM matched the exact official release binary byte-for-byte (SHA-256 `ad1693f67fe0e00c62924310def4ae5326a97e8e09097476cb964faea51057fe`).
To recreate the address listing, build `r88asm` from the pinned CPU checkout `tools/r88asm/r88asm.c` and run in the pinned MiSTeRocket checkout:
```bash
r88asm -I sdk -l klondike.lst -o klondike.R88 examples/klondike/klondike.asm
sha256sum klondike.R88
```
The replay uses the official stock ROM directly, checks this binary hash and compares both profile CSVs and logs byte-for-byte to recorded reference output in [tests/stock-reference](../tests/stock-reference). The stock results are deterministic measurements from the emulator, not an independent cycle oracle or a physical FPGA measurement.

**Second stock ROM: hires** (original 640×480, 16-color picture demo from Beta 5). The pinned assembly source reassembled byte-identically (SHA-256 `39626a14e86632f107beaf40615655b48e8fb3434a51cc32f4906869185c8453`). Its listing locates `main` at $0003 and the final RTS at $008A. The selected interval 0x0003→0x008A measures 108,221 nominal cycles, 1,975,040 elapsed model master clocks (equal to work clocks here), one interrupt entry. This exercises graphics initialization, palette, and physical copy paths without requiring guest markers or terminating the ROM. Two runs matched the recorded profile CSV and log byte-for-byte. See the stock-reference directory.

**Legacy regression:** the full original replay is retained; it compares the GCC and Clang baseline profiles and outputs, four original semihost fixtures, legend optimization outputs and 512 text tilemaps against the published reference data. New tests are included in the top-level replay script.

**Additional independent cross-validation:** [All eight previous Starfall ROMs](../tests/starfall-crossvalidation/README.md) reproduced the earlier baseline/optimized cycle counts, frame counts and display checks.
