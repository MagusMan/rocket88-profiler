# Physical validation ROMs

Build the four exact ROMs from the pinned upstream data with the source patches here, after running the software replay:

```bash
bash hardware/build.sh /path/to/profile-replay.XXXXXX/rocket88-profile-replay.XXXXXX
```

Checks all four output SHA-256 values against the ROMs used for testing. The inputs are the same upstream Starfall and benchmark header from MiSTeRocket Beta 5, with separate GCC and Clang patches (differ only in the final report label) and a compile-time option for the redundant legend. No ROMs or upstream binaries included.

Run using official unmodified [MiSTeRocket Beta 5](https://github.com/SlithyMatt/misterocket/releases/tag/v1.0-beta.5) on a compatible MiSTer device. Tested on SuperStation One. Core file `MiSTeRocket_20261221.rbf` SHA-256 `2f795efeb03737600c1ac57092b1ecab67ed5f76af8f2d44f034e4d9f759bbc1`. Keep other cores and firmware intact. Load the baseline or once ROM through the core's program loader, wait for the static report (no input), record the checksum/iterations/elapsed frame count and reload to repeat. Expected checksum 848188457; iterations 512; SYS 82, VER 3. No save RAM/data disk writes.

The frame counter provides coarse elapsed time, not exact CPU cycles. These are workload validation ROMs, not an FPGA profiler. See [validation results](../docs/validation.md).
