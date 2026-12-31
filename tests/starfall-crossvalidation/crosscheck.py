#!/usr/bin/env python3
"""Reproduce Starfall cross-validation against v0.2 candidate de44491.
Usage: python3 crosscheck.py /path/to/v02/repo /path/to/completed/rocket88-profile-replay.XXXXXX
The completed replay supplies verified toolchains, emulator and both legend variants.
Writes fresh results; does not change repo sources or input ROMs.
"""
from pathlib import Path
import csv, hashlib, re, shutil, subprocess, sys, tempfile

repo, work = (Path(x).resolve() for x in sys.argv[1:])
out = Path(tempfile.mkdtemp(prefix="starfall-crosscheck.", dir=Path.cwd()))
refs = repo / "experiments/legend/reference"
recorded = Path(__file__).resolve().parent / "reference"
runner = work / "prototype/r88-cycle-profile"
assert hashlib.sha256((repo/"profiler/runner.c").read_bytes()).hexdigest() == "ee14d20577e6955cf91e037a408f897e2436eeba3551eaa9123a06d8ecc4d675"
assert hashlib.sha256((repo/"profiler/build.py").read_bytes()).hexdigest() == "b4289d5c35f59f4dac716482b36fcb8092cb61c7fa5cdf3abdefb1776a49b0d7"
assert (work/"prototype/runner.c").read_bytes() == (repo/"profiler/runner.c").read_bytes()
assert (work/"prototype/build.py").read_bytes() == (repo/"profiler/build.py").read_bytes()
legend, = work.glob("legend-check.*")
emu = work/"bundle/MiSTeRocket-v1.0-beta.5/emulator/linux/mremu"
objdump = work/"gcc/r88-gcc-1.0-beta.4-linux-x64/bin/r88-elf-objdump"

def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def log(path): return {k:int(v) for k,v in re.findall(r"(\w+)=(\d+)(?:\s|$)",path.read_text())}
def timed(path):
    return {r["address"]:tuple(int(r[k]) for k in ("timed_hits","timed_steps","timed_penalty"))
            for r in csv.DictReader(path.open()) if int(r["timed_steps"])}
def invoke(exe, rom, name, args):
    p=out/(name+".csv")
    r=subprocess.run([str(exe),str(rom),str(p),*args],capture_output=True,check=True)
    assert not r.stdout, (name,r.stdout)
    (out/(name+".log")).write_bytes(r.stderr)
    return p, out/(name+".log")
def disasm(elf): return subprocess.check_output([str(objdump),"-d",str(elf)],text=True)
def pc_matches(text, pc, instr):
    return re.search(r"^\s*"+format(pc,"x")+r":\s+[^\n]*"+instr, text, re.M|re.I)

benchmarks=(
    ("gcc","baseline",0x610,0x10c7,"a7757bbd215305ab9fab48fa6bfb074da55e7c3c5086f6a3adda38470e8bcfb1"),
    ("gcc","once",0x610,0x10e6,"b208c40619fd70d0454d07b3577c771b56d8c4191faa92649b10d779a3e07b78"),
    ("clang","baseline",0xc17,0x26df,"4468d1ebdb6462f45a20bcfd69de7cdb9813042b42bec2d2569bf01207c54ec8"),
    ("clang","once",0xc17,0x2726,"f766de5f12d5986fd393b6c07146f4748fc992c26fb5a5464a8812d320eb05f6"),
)
for c,mode,start,stop,sha in benchmarks:
    name=f"{c}-{mode}"
    base=work/c if mode=="baseline" else legend/(c+"-once")
    rom=base.with_suffix(".R88")
    assert digest(rom)==sha,(name,"ROM hash")
    text=disasm(base.with_suffix(".elf"))
    marker=r"jsr\s+cc\s+<benchmark_read_cycles>" if c=="gcc" else r"lda\s+\$FEF4"
    assert pc_matches(text,start,marker) and pc_matches(text,stop,marker)
    p,l=invoke(runner,rom,name,["--start",hex(start),"--stop",hex(stop),"--semihost","--fixed-random","1","--max-frames","600"])
    p2,l2=invoke(runner,rom,name+"-repeat",["--start",hex(start),"--stop",hex(stop),"--semihost","--fixed-random","1","--max-frames","600"])
    assert p.read_bytes()==p2.read_bytes() and l.read_bytes()==l2.read_bytes()
    a,b=timed(p),timed(refs/(name+"-1.csv"))
    differences={k:tuple(x-y for x,y in zip(a.get(k,(0,0,0)),b.get(k,(0,0,0)))) for k in a.keys()|b.keys() if a.get(k,(0,0,0))!=b.get(k,(0,0,0))}
    expected={f"0x{start:04x}":(1,10,9),f"0x{stop:04x}":(-1,-10,-9)} if c=="gcc" else {}
    assert differences==expected,(name,differences)
    old,new=log(refs/(name+"-1.log")),log(l)
    offset=10 if c=="gcc" else 0
    assert new["start_steps"]==old["start_steps"]-offset
    assert new["end_steps"]==old["end_steps"]-offset
    assert new["timed_steps"]==old["timed_steps"]
    assert sum(row[2] for row in a.values())==sum(row[2] for row in b.values())
    assert p.read_bytes()==(recorded/(name+".csv")).read_bytes()
    assert l.read_bytes()==(recorded/(name+".log")).read_bytes()
    print(f"{name}: {new['timed_steps']//2:,} cycles, exact legacy match",flush=True)

# Regenerate the precise physical test ROMs using the already-pinned toolchain.
build=subprocess.check_output(["bash",str(repo/"hardware/build.sh"),str(work)],text=True)
hw_dir=Path(re.search(r"^Verified four ROMs: (.+)$",build,re.M)[1])

# Observer-only copy: logs the hardware-style frame counter before each
# selected frame latch. Does not change emulator/guest state or profile data.
obs=out/"observer";obs.mkdir()
for filename in ("build.py","runner.c"): shutil.copyfile(repo/"profiler"/filename,obs/filename)
s=(obs/"runner.c").read_text()
assert s.count("start_clocks = clocks;")==s.count("end_clocks = clocks;")==1
s=s.replace("start_clocks = clocks;","start_clocks = clocks;\n        fprintf(stderr,\"observed_start_frame=%u\\n\",(unsigned)M.frame_cnt);")
s=s.replace("end_clocks = clocks;","end_clocks = clocks;\n        fprintf(stderr,\"observed_stop_frame=%u\\n\",(unsigned)M.frame_cnt);")
(obs/"runner.c").write_text(s)
with (obs/"build.log").open("w") as f: subprocess.run(["python3",str(obs/"build.py"),str(work/"upstream/emu")],stdout=f,stderr=subprocess.STDOUT,check=True)
hardware=(
 ("gcc","baseline",0x592,0x1064,256,23477976,"ed3b796b2a323dfdadaf68496c65759cd7824ae4c73b676d1d2e9fe0c3a850de","ddf607d27761e8bec1e3c7f144f1f3c596adceb977faf10cf2737545534a6f5a"),
 ("gcc","once",0x592,0x1071,200,18302599,"df5599b2628edb85f7d87bcc87dd4257e6130e914426bb327dfa73522ca2d6b9","3aef9131f29e849d83b8db3d868e8e26b2a4919f3e7c633432592f5b17cd2049"),
 ("clang","baseline",0xc30,0x2741,303,27738620,"5e708e2f052fc9043faf5e73be26abbaf8564abc808a2f3955b4aceeb0eda7e7","55ecd0dcbb570b7e887f6404b030140071b1fc95287363e37470769040e73247"),
 ("clang","once",0xc30,0x2784,248,22625557,"da95c6a1a6ef15cf424c2f95dd9dd9802bf9693a681d40b2b883860f7fa60375","1a83ac97797f11a949b9dd4a567c344cf02e1557e784b73b4034647c15db1b3b"),
)
for c,mode,start,stop,frames,cycles,sha,screen_sha in hardware:
    name=f"hw-{c}-{mode}"
    base=hw_dir/(("starfall" if c=="gcc" else "clang")+"-hw-"+mode)
    rom=base.with_suffix(".R88"); assert digest(rom)==sha
    text=disasm(base.with_suffix(".elf"))
    assert pc_matches(text,start,r"lda\s+\$FE12") and pc_matches(text,stop,r"lda\s+\$FE12")
    args=["--start",hex(start),"--stop",hex(stop),"--max-frames","600"]
    p,l=invoke(runner,rom,name,args)
    p2,l2=invoke(obs/"r88-cycle-profile",rom,name+"-observer",args)
    assert p.read_bytes()==p2.read_bytes()
    assert l.read_text()=="\n".join(x for x in l2.read_text().splitlines() if not x.startswith("observed_"))+"\n"
    d=log(l2)
    assert (d["observed_stop_frame"]-d["observed_start_frame"])%65536==frames
    assert d["timed_steps"]==cycles*2
    assert p.read_bytes()==(recorded/(name+".csv")).read_bytes()
    assert l2.read_bytes()==(recorded/(name+"-observer.log")).read_bytes()
    # Separately let the original, uninstrumented release emulator finish the
    # same ROM. Check final data with semihost printf and display without it.
    flags=[str(emu),"--headless","--no-audio","--no-save","--frames","600","--fixed-random","7"]
    final=subprocess.check_output([*flags,"--semihost",str(rom)])
    assert final==(recorded/("release-"+name+".log")).read_bytes(),(name,final)
    ppm=out/(name+".ppm")
    subprocess.run([*flags,"--screenshot",str(ppm),str(rom)],check=True,capture_output=True)
    assert digest(ppm)==screen_sha,(name,"screen hash")
    print(f"{name}: {cycles:,} cycles, {frames} observed emulator frames, checksum and display unchanged",flush=True)
print("PASS: all eight original Starfall ROMs;",out)
