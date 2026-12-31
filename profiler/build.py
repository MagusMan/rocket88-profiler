"""Produce a standalone headless profiler from pinned MiSTeRocket Beta 5 source."""
import pathlib, subprocess, sys
emu = pathlib.Path(sys.argv[1]).resolve()
out = pathlib.Path(__file__).resolve().parent
source = (emu / 'machine.c').read_text()
def replace_once(old, new):
    global source
    if source.count(old) != 1:
        raise ValueError(f"Source mismatch: {old}")
    source = source.replace(old, new, 1)
replace_once('#include "gdbstub.h"', '#include "gdbstub.h"\nextern void prof_latch(uint64_t steps);\nextern void prof_step(uint32_t address, int steps, int penalty);\nextern int prof_boundary(uint32_t address, uint64_t steps, uint64_t clocks);')
replace_once('cycles = (uint32_t)(m->steps / 2);',
             'prof_latch(m->steps);\n\t\tcycles = (uint32_t)(m->steps / 2);')
replace_once('steps = r88_step(&m->cpu);', '''/* Attribute interrupt entry apart from instructions. Capture mapping before the instruction. */
            uint16_t pc = m->cpu.pc;
            int irq_entry = (m->cpu.nmi || (m->cpu.irq && !m->cpu.i)) &&
                            (!m->cpu.hold || m->cpu.halted);
            uint32_t addr = irq_entry ? UINT32_MAX : (pc >> 8 == 0xFE ?
                UINT32_MAX - 1 : (uint32_t)m->page[pc >> 13] * 0x2000u + (pc & 0x1FFFu));
            /* r88_step returns 0 on an idle HLT. A pending accepted IRQ/NMI
             * also does not execute the instruction at the current PC.
             * Only a real instruction boundary can select a region. */
            int idle_hlt = m->cpu.halted && !m->cpu.irq && !m->cpu.nmi;
            if (!irq_entry && !idle_hlt && prof_boundary(addr, m->steps, m->t))
                return 0; /* selected stop: do not fetch or execute it */
            steps = r88_step(&m->cpu);
            if (steps) prof_step(addr, steps, m->penalty);''')
generated = out / 'machine-profiled.c'
generated.write_text(source)
subprocess.run(['gcc','-std=c99','-Wall','-O2','-I'+str(emu),'-o',str(out/'r88-cycle-profile'),
                str(out/'runner.c'),str(generated),*[str(emu/x) for x in ('cpu.c','vdp.c','apu.c','gdbstub.c','nuked-opm/opm.c')]],check=True)
