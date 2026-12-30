"""Reduce only the public counters from the candidate's existing GE0 receipts."""
from pathlib import Path
import json
from hashlib import sha256
import sys
import subprocess as sp


def extract(repo):
    files=['wiki/docs/testing/evidence/hr-softirq-01/ge0-v1/'+x+'.json' for x in ('samples','report')]
    files.append('tools/hr-softirq-01/ge0_flows.py')
    files.append('wiki/docs/testing/evidence/hr-softirq-01/ge0-v1/sources.json')
    pins=['26632c50b4e4cb0a242bbc6977926a33570417f79451ff56fde662dcf09dc1d7',
          'b1000b406a5d6de3fd5a69eb92191ffed5d7770e099a99c8f97a440f6ef0ae26',
          '4f66858150da24bb0bb62b74622bf4b6e9b2759b7d1529a63d9844412842a49a',
          '63c623748e5b4a55bc9b3e9e4062d3422380cece96e775cef513b4d732f45b6f']
    if any(sha256((repo/p).read_bytes()).hexdigest()!=h for p,h in zip(files,pins)):
        raise ValueError('GE0 profile revision')
    reviewed=json.loads(sp.check_output([sys.executable,'-B',repo/files[2],repo/files[0]]))
    if reviewed!=json.loads((repo/files[1]).read_bytes()):
        raise ValueError('candidate reducer')
    one,both=reviewed[-2:]
    d=one['directions']['ge0']
    rx=both['directions']['ryzen']
    if (d['retrans'],d['return_no_payload'],rx['retrans'],rx['dsack'])!=(8,14140,58,40):
        raise ValueError('window')
    return dict(pins=dict(zip(files,pins)),free=[one,both],fit_allowed=False,
                single_reverse_controls_per_s=d['return_no_payload']*1000/d['sender']['span_ms'],
                single_data_per_reverse=d['data_out']/d['return_no_payload'],
                bidi_rx_segment_delta=rx['data_out']-rx['data_in'])


if __name__=='__main__':
    print(json.dumps(extract(Path(sys.argv[1]).resolve()),indent=2,sort_keys=True))
