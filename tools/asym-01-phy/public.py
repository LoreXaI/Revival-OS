"""Generate compact GE0 statistics from the private RX84 archive offline."""
import json
from pathlib import Path
import sys
from frames import all_rows
from replay import RAM,NET,contrasts,require
from ram.reduce import read,geometry

def extract(folder,tail=None):
    result=json.loads((folder/'result.json').read_text())
    rows=all_rows(folder,tail)
    steps=result['steps']
    if tail:
        require(result['ok'] is False and len(steps)==11 and result['ssh_rc']==1,'first portion')
        require(b'GE0_VETO storage closing-token 1' in (folder/'stdout.log').read_bytes() and
                not (folder/'11-copy.rx.json').exists(),'excluded before reception')
        closing=json.loads((tail/'result.json').read_text())
        require(closing['ok'] is True and closing['ssh_rc']==0,'tail')
        steps+=closing['steps']
    else:
        require(result['ok'] is True and result['ssh_rc']==0,'completion')
    for origin in ([folder,tail] if tail else [folder]):
        post=json.loads((origin/'independent-post.json').read_text())
        require(post['complete'] and 'ge0_scope_absent yes' in post['lines'],'return')
    require(steps==[dict(mode=n,index=i,guard='pass',rx_verified=n=='full')
                    for i,n in enumerate(['rxcopy']+RAM+NET)],'steps')
    require([r['mode'] for r in rows]==RAM+NET,'matrix')
    require(all(r['timing_eligible'] for r in rows),'major fault')
    for r in rows:
        for scope,prefix in [('frame',''),('tcp','peer_')]:
            for group,names in [('Tcp',('RetransSegs','InErrs','InSegs','OutSegs')),
                               ('TcpExt',('TCPLossProbes','TCPLossProbeRecovery','TCPTimeouts','TCPFastRetrans','TCPSlowStartRetrans',
                                          'TCPZeroWindowDrop','TCPFromZeroWindowAdv','TCPToZeroWindowAdv','TCPWantZeroWindowAdv',
                                          'TCPRcvQDrop','TCPBacklogDrop','TCPDSACKRecv','TCPDSACKOfoRecv','TCPOFOQueue','TCPOFODrop','TCPOFOMerge','TCPSpuriousRTOs','TCPWinProbe','TCPDSACKOldSent','TCPDSACKOfoSent','TCPRetransFail','TCPSynRetrans'))]:
                key=prefix+group
                if key in r.get(scope,{}):
                    v=r[scope][key]
                    r[scope][key]={k:v[k] for k in names if k in v}
    copies=read(folder/'00-rxcopy.txt','linux-arm')
    return dict(window_lengths=[11,2] if tail else [13],rows=rows,process_delta_ms_MiB=contrasts(rows),copies=copies,
                geometry={k['mode']:geometry(k['mode']) for k in copies})

if __name__=='__main__':
    print(json.dumps(extract(*map(Path,sys.argv[1:])),sort_keys=True,indent=2))
