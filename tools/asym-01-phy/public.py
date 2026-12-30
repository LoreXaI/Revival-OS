"""Generate compact GE0 statistics from the private RX84 archive offline."""
import json
from pathlib import Path
import sys
from frames import all_rows
from replay import RAM,NET,contrasts,require
from ram.reduce import read,geometry

def extract(folder):
    result=json.loads((folder/'result.json').read_text())
    rows=all_rows(folder)
    require(result['ok'] is True and result['ssh_rc']==0 and len(result['steps'])==13,'completion')
    require([r['mode'] for r in rows]==RAM+NET,'matrix')
    require(all(r['timing_eligible'] for r in rows),'major fault')
    for r in rows:
        for scope,prefix in [('frame',''),('tcp','peer_')]:
            for group,names in [('Tcp',('RetransSegs','InErrs','InSegs','OutSegs')),
                               ('TcpExt',('TCPLossProbes','TCPLossProbeRecovery','TCPTimeouts','TCPFastRetrans','TCPSlowStartRetrans',
                                          'TCPZeroWindowDrop','TCPFromZeroWindowAdv','TCPToZeroWindowAdv','TCPWantZeroWindowAdv',
                                          'TCPRcvQDrop','TCPBacklogDrop','TCPDSACKRecv','TCPDSACKOfoRecv','TCPOFOQueue','TCPSpuriousRTOs'))]:
                key=prefix+group
                if key in r.get(scope,{}):
                    v=r[scope][key]
                    r[scope][key]={k:v[k] for k in names if k in v}
    copies=read(folder/'00-rxcopy.txt','linux-arm')
    return dict(rows=rows,process_delta_ms_MiB=contrasts(rows),copies=copies,
                geometry={k['mode']:geometry(k['mode']) for k in copies})

if __name__=='__main__':
    print(json.dumps(extract(Path(sys.argv[1])),sort_keys=True,indent=2))
