"""Aggregate exact physical PC microsteps into ELF code ranges (flat ROM only)."""
import argparse, csv, collections, subprocess, bisect, re, pathlib
p=argparse.ArgumentParser()
p.add_argument("elf");p.add_argument("profile");p.add_argument("--out", required=True)
a=p.parse_args()
sections=subprocess.check_output(["readelf","-SW",a.elf],text=True)
m=re.search(r"\[\s*(\d+)\]\s+\.text\s+\S+\s+([0-9a-fA-F]+)\s+\S+\s+([0-9a-fA-F]+)",sections)
if not m: raise ValueError("Missing .text")
section=int(m[1]); text_base=int(m[2],16); text_end=text_base+int(m[3],16)
if text_base != 0 or text_end>65536: raise ValueError("Only flat 64 KiB ROM .text supported")
symbols=collections.defaultdict(list)
for line in subprocess.check_output(["readelf","-sW",a.elf],text=True).splitlines():
    x=line.split()
    if len(x)>=8 and x[3]=="FUNC" and x[6]==str(section):
        symbols[int(x[1],16)].append((x[7],int(x[2])))
starts=sorted(symbols)
if not starts:raise ValueError("Missing function symbols; use the matching unstripped ELF")
def identify(address):
    if not address.startswith("0x"):return address,"special"
    pc=int(address,16)
    if not text_base<=pc<text_end:return "Outside .text","unmapped"
    candidates={name for s, syms in symbols.items() for name,size in syms if size and s<=pc<s+size}
    if candidates: return " / ".join(sorted(candidates)), "exact" if len(candidates)==1 else "overlapping/alias"
    i=bisect.bisect_right(starts,pc)-1
    if i>=0 and all(size==0 for _,size in symbols[starts[i]]):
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
