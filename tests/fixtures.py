"""Known cycle fixtures, based on Rocket88 ISA tables at 2b9f0ead.
Invoke with path to v0.1 r88-cycle-profile runner from a replay workspace."""
from pathlib import Path
import subprocess,csv,sys
runner=Path(sys.argv[1]).resolve()
p=Path("fixtures");p.mkdir(exist_ok=True)
prefix=bytes.fromhex("F0 F7 00 D0") # SEI; LDS $D000
read=bytes.fromhex("15 F4 FE") # LDA $FEF4
end=read+bytes.fromhex("10 1D F3 FE") # LDAZ; STA semihost exit
def put(name,a,regions):
 b=bytearray(a)
 for pos,raw in regions:
  if len(b)<pos+len(raw):b.extend(bytes(pos+len(raw)-len(b)))
  b[pos:pos+len(raw)]=raw
 (p/(name+".R88")).write_bytes(b)
put("calls",prefix+read+bytes.fromhex("4D 20 00 4D 20 00 00")+end,[(0x20,bytes.fromhex("00 14 02 F2"))])
for page in [2,8]:
 put("mmu"+str(page),prefix+read+bytes([0x14,page])+bytes.fromhex("1D 02 FE 4D 00 20")+end,[(page*8192,bytes.fromhex("00 F2"))])
# NMI at $0040; set 100us period, enable after marker, HLT, interrupt, disable in handler, RTI.
put("nmi",prefix+bytes.fromhex("14 64 1D 1B FE 14 40 1D FC FF 10 1D FD FF")+read+
 bytes.fromhex("14 01 1D 1A FE F4 00")+end,[(0x40,bytes.fromhex("10 1D 1A FE F3"))])
expected={
 "calls":{"0x0004":(1,4),"0x0007":(1,5),"0x000a":(1,5),"0x000d":(1,1),"0x0020":(2,2),"0x0021":(2,4),"0x0023":(2,4)},
 "mmu2":{"0x0004":(1,4),"0x0007":(1,2),"0x0009":(1,4),"0x000c":(1,5),"0x4000":(1,1),"0x4001":(1,2)},
 "mmu8":{"0x0004":(1,4),"0x0007":(1,2),"0x0009":(1,4),"0x000c":(1,5),"0x10000":(1,1),"0x10001":(1,2)},
 "nmi":{"0x0012":(1,4),"0x0015":(1,2),"0x0017":(1,4),"0x001a":(1,2),"0x001b":(1,1),"0x0040":(1,2),"0x0041":(1,4),"0x0044":(1,4),"IRQ":(1,6)}
}
# NMI exception explicitly expected according to emulator's model (STEPS_INT=12);
# pinned CPU README states 5 cycles = 10 steps. This is the mismatch to investigate.
for c,expect in expected.items():
 out=p/(c+".csv")
 subprocess.run([str(runner),str(p/(c+".R88")),str(out)],check=True)
 got={r["address"]:(int(r["timed_hits"]),int(r["timed_steps"])/2) for r in csv.DictReader(out.open()) if int(r["timed_steps"])}
 assert got==expect,(c,got,expect)
 print(c,sum(cycles for _,cycles in got.values()),"cycles", "EMULATOR AGREEMENT ONLY - CPU README predicts 28 total" if c=="nmi" else "matches ISA-derived intervals and PC attribution")
