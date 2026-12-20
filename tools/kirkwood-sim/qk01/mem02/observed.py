# SPDX-License-Identifier: GPL-3.0-or-later
"""H3 S1 diagnostic observation and paired control of its full-copy phases."""
import json
from ram.study import check
from mem02 import words

# Source 40 modulo 64 in all seven messages. Offset 8 preserves modulo 32.
PAIRS = tuple((s,d) for s in (40,8) for d in (0,16,24,32,56,8,40,48)
              if s==40 or d in (0,16,24,56))


def plan():
    return words.sequence("observed", PAIRS)


def mix(rows, table):
    check(len(rows)==7 and [r["message_B"] for r in rows]==[8388688]*6+[1048656]
          and [r["full"] for r in rows]==[67]*6+[7], "S1 trace shape")
    check(all(set(r)=={"message_B","src_mod64","dst_mod64","full","payload_mod64"} and
              all(type(v) is int for v in r.values()) and r["src_mod64"]==40
              and r["payload_mod64"]==56 and r["dst_mod64"] in (16,24,56)
              for r in rows), "unexpected S1 residues")
    check(table.schema=="mem02-observed-v1","wrong grid")
    def time(dst):
        totals=[0.0,0.0]
        for r in rows:
            costs=table.cost("copy",122880,r["src_mod64"],r["dst_mod64"] if dst is None else dst)
            for i,c in enumerate(costs):
                totals[i] += r["full"]*c/1e6
        return totals
    standard=time(None)
    aligned={str(dst):time(dst) for dst in (0,32)}
    return dict(schema="mem02-observed-mix-v1", source_kind="scenario",fit_allowed=False,
                transfers=1, full_slots=409, observed_mix_ms=standard,
                aligned_ms=aligned,
                gross_saving_ms={d:[x-y for x,y in zip(standard,t,strict=True)]
                                 for d,t in aligned.items()},
                service_gain=None)


if __name__=="__main__":
    print(json.dumps(plan(),indent=2))
