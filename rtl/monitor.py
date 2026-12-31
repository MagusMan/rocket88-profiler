from pathlib import Path
import sys
src,dest=map(Path,sys.argv[1:])
s=src.read_text()
monitor="""
// Additional observational monitor: count only enabled edges in hardware entry microcode.
integer entry_steps = 0;
always @(posedge cpuClock) begin
    if (clkEn && cpu.decoder.r_hwInt && cpu.decoder.r_opcode == 8'hF5) begin
        if (cpu.decoder.r_step == 2) entry_steps = 0;
        entry_steps = entry_steps + 1;
        if (cpu.decoder.lastStep) begin
            $display("HW_ENTRY vector=%h enabled_steps=%0d", cpu.decoder.r_vector, entry_steps);
            if (entry_steps != 10) $fatal(1,"Unexpected interrupt entry length");
        end
    end
end
"""
assert s.count("endmodule")==1
dest.write_text(s.replace("endmodule",monitor+"\nendmodule"))
