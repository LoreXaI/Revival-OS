"""Verifica analitica ASYM-01-PHY. Python puro, solo stdout."""
from collections import Counter
import json

def pairs(offset, size):
    # 32 B allineati, al massimo due pagine da 4 KiB
    assert (offset | size) % 32 == 0 and 0 <= offset < 4096 and 0 < size <= 1536
    first = min(4096 - offset, size)
    return (first + 1023) // 1024 + (size - first + 1023) // 1024

sizes = [96, 128, 512, 1024, 1536]
slots = [(32768 - j * 1824 + 32) % 4096 for j in range(1, 18)]
report = {k:dict(pairs=sum(pairs(o,k) for o in slots),
                 saved_per_offset=Counter(pairs(o,1536)-pairs(o,k) for o in range(0,4096,32)))
          for k in sizes}
assert [v['pairs'] for v in report.values()] == [17, 17, 19, 21, 38]
assert report[1024]['saved_per_offset'][0] == 16
print(json.dumps(dict(unit='coppie L2 unmap/sync. Modello, nessuna misura fisica.',
                      all_offsets=128,geometria=report, mem_delta=128*(1824+192+4+16),
                      break_even_ns=250*0.02178/(1-0.02178)),indent=2))
