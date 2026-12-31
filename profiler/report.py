"""Aggregate exact physical PC microsteps into ELF code ranges (flat or banked ROM)."""
import argparse, csv, collections, subprocess, bisect, re, pathlib
p=argparse.ArgumentParser()
p.add_argument("elf");p.add_argument("profile");p.add_argument("--out", required=True)
a=p.parse_args()
def readelf(flag): return subprocess.check_output(["readelf",flag,a.elf],text=True)
# LOAD segments: file offset, virtual address, load (physical ROM) address, file size.
loads=[tuple(int(v,16) for v in m.groups()) for m in re.finditer(
    r"^\s*LOAD\s+(0x\w+)\s+(0x\w+)\s+(0x\w+)\s+(0x\w+)",readelf("-lW"),re.M)]
# Executable sections by index. Banked code sections share virtual addresses, so
# map each to its physical range using the load address of the containing segment.
code={}
for m in re.finditer(r"\[\s*(\d+)\]\s+\S+\s+PROGBITS\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)\s+\S+\s+([A-Za-z]+)\s",readelf("-SW")):
    index=int(m[1]); vma,offset,size=(int(m[i],16) for i in (2,3,4))
    if "A" not in m[5] or "X" not in m[5] or not size: continue
    lma=next((paddr+offset-start for start,vaddr,paddr,filesz in loads
              if start<=offset<start+filesz and vaddr+offset-start==vma),vma)
    code[index]=(lma,lma+size,vma)
if not code: raise ValueError("Missing executable sections")
symbols=collections.defaultdict(list)
for line in readelf("-sW").splitlines():
    x=line.split()
    if len(x)>=8 and x[3]=="FUNC" and x[6].isdigit() and int(x[6]) in code:
        lma,_,vma=code[int(x[6])]
        symbols[lma+int(x[1],16)-vma].append((x[7],int(x[2],0)))
starts=sorted(symbols)
if not starts:raise ValueError("Missing function symbols; use the matching unstripped ELF")
def identify(address):
    if not address.startswith("0x"):return address,"special"
    pc=int(address,16)
    section=next(((low,high) for low,high,_ in code.values() if low<=pc<high),None)
    if not section:return "Outside .text","unmapped"
    candidates={name for s, syms in symbols.items() for name,size in syms if size and s<=pc<s+size}
    if candidates: return " / ".join(sorted(candidates)), "exact" if len(candidates)==1 else "overlapping/alias"
    i=bisect.bisect_right(starts,pc)-1
    if i>=0 and starts[i]>=section[0] and all(size==0 for _,size in symbols[starts[i]]):
        return " / ".join(sorted({name for name,_ in symbols[starts[i]]})), "inferred next entry"
    return "Unknown .text","unmapped"
data=collections.defaultdict(lambda:[0,0,0])
with open(a.profile) as f:
    for row in csv.DictReader(f):
        hits,steps,penalty=(int(row[k]) for k in ("timed_hits","timed_steps","timed_penalty"))
        if steps:
            group=identify(row["address"])
            for i,v in enumerate((hits,steps,penalty)):data[group][i]+=v
total=sum(s for _,s,_ in data.values())
with open(a.out,"w",newline="") as f:
    w=csv.writer(f);w.writerow(["symbol_or_region","mapping","instructions_or_entries","microsteps","cpu_cycles","percent","read_penalty_master_clocks"])
    for (name,kind),(hits,steps,penalty) in sorted(data.items(),key=lambda t:-t[1][1]):
        w.writerow([name,kind,hits,steps,steps/2,f"{steps/total*100:.4f}",penalty])
print(f"Total timed microsteps={total:,}, cycles={total/2:,.1f}")
for (name,kind),(hits,steps,penalty) in sorted(data.items(),key=lambda t:-t[1][1])[:12]:
    print(f"{steps/2:>13,.1f} {steps/total:>7.2%}  {name} ({kind})")
