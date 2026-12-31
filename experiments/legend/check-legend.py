from pathlib import Path
import csv,hashlib,sys,re
q=Path(sys.argv[1])
expected=bytes(x for ch in "ARROWS/WASD MOVE   SPACE/A FIRE" for x in [ord(ch)-32,0xf0])
for c,b,a in [('gcc',23484617,18309268),('clang',27735727,22625736)]:
 for mode,cycles in [('baseline',b),('once',a)]:
  output=(q/f'{c}-{mode}-1.out').read_text()
  assert 'Checksum: 848188457' in output and 'Iterations: 512' in output
  assert int(re.search(r'CPU cycles: (\d+)',output)[1])==cycles
  blob=(q/f'{c}-{mode}-1.bin').read_bytes()
  assert len(blob)==512*4096
  for i in range(512):assert blob[i*4096+3712:i*4096+3712+62]==expected
  assert hashlib.sha256(blob).hexdigest()=='44b5b6ee184d93f87223a3e1b635214b2daf3e6f0a7994185333f2e85840520b'
 print(c,b,a,b-a,(b-a)/b*100)
