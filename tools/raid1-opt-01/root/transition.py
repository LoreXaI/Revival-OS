#!/usr/bin/env python3
"""Offline verification of paired USB receipts. Never exports the signed package."""
from pathlib import Path
from hashlib import file_digest
import argparse
import json
import re
from identity import NOTES, expected, require

PAIRS = {
    "p1-forward":"c0095f67a542f7cdfdb50104397dd455e162fd26c985505d360660ddf102ae2b",
    "p1-second":"fa6dcf474a36d892a445ae04eae52d890cfa7eed8a9638219da4dd4ebfc37249",
}


def digest(path):
    require(path.is_file() and not path.is_symlink(), 'file')
    with path.open('rb') as f:
        return file_digest(f,'sha256').hexdigest()


def validate(edge, old, new):
    identities = [x['identity'] for x in (old,new)]
    for tag,rec,ident in zip(edge.split('-'), (old,new),identities,strict=True):
        e = expected(tag)
        require(ident['p1_sha256']==e['p1'] and ident['kernel_notes_sha256']==e['kernel_notes'],
                'root and kernel')
        require(rec['live_notes']=={'raid1':NOTES[tag], 'md-mod':e['md_mod_note']}, 'loaded modules')
        guard = rec['protection']
        require(guard['boot_id_sha256']==ident['boot_id_sha256'] and guard['current'] is True
                and guard['mode']=='normal' and guard['thermal_sensor']=='ok'
                and all(guard[k] is False for k in ('overflow','pending','expired')), 'protection')
    a,b = identities
    for k in ('gpt_sha256','fdt_sha256','boot_id_sha256'):
        require(re.fullmatch('[a-f0-9]{64}',a[k]) and re.fullmatch('[a-f0-9]{64}',b[k]),k)
        require((a[k]!=b[k])==(k=='boot_id_sha256'),k)
    require(new['phase']=='installed' and new['writer_phase'] in ('installed','trial') and
            new['p2_mounted'] is True and old['torrent']==new['torrent'], 'installed phase')


def reduce(edge, path, release, gate, pin):
    require(digest(gate)==pin, 'gate')
    auth = json.loads(gate.read_bytes())
    require(auth['edge']==edge and all(auth[k] is True for k in
            ('bench_stop_confirmed','authorization','authorizes_install','authorizes_reboot')), 'scope')
    pair = release/'pair.json'
    require(digest(pair)==auth['signed_pair_sha256']==PAIRS[release.parent.name], 'pair')
    metadata = json.loads(pair.read_bytes())[edge]
    require(metadata['ram_signature'] is True and metadata['verified_by_ordinary_signer'] is True,
            'signed route receipts')
    for name in ('release.sig','release.json','system-update.swu'):
        require(digest(path/edge/name)==metadata['files'][name], 'archive '+name)
    images = json.loads((path/edge/'release.json').read_bytes())['images']
    receipts = {name: digest(path/(name+'.json')) for name in ('before','capacity','arm','complete')}
    def read(name):
        return json.loads((path/(name+'.json')).read_bytes())
    old,new = read('before'),read('complete')
    validate(edge,old,new)
    require(auth['identity']==old['identity'] and old['identity']['p1_sha256']==images['rollback']
            and images['candidate']==new['identity']['p1_sha256']==auth['target_p1_sha256'],'pairing')
    intent = dict(boot=old['identity']['boot_id_sha256'],candidate=images['candidate'])
    if edge!='REF-C4':
        apps = old['apps']
        require(auth['source_apps']==apps and auth['source_torrent']==old['torrent'] and
                new['apps']==dict(amule=apps['amule'],media=apps['media']['running']),
                'explicit application census')
        intent.update(apps=apps,before_sha256=receipts['before'])
        if (path/'arm-accepted.json').exists():
            require(read('arm-accepted')==dict(phase='armed'), 'writer reply')
            receipts['arm-accepted']=digest(path/'arm-accepted.json')
    require(read('arm')==intent,'transition intent')
    budget = read('capacity')
    require(budget['free_kib']>=budget['required_kib']==auth['minimum_p2_kib']>=metadata['p2_min_kib'],
            'capacity')
    archived = (path/'prior-update.sha256').read_text().split()
    require(archived==[digest(path/'prior-update.tar'),'prior-update.tar'],'terminal archive')
    return dict(edge=edge, gate_sha256=pin, receipt_sha256=receipts, previous_terminal_sha256=archived[0],
                pair_sha256=digest(pair), bundle_sha256=metadata['files']['system-update.swu'],
                bytes=metadata['bytes'], p2_KiB=budget, p1_images=images, live_notes=new['live_notes'],
                new_boot=True, kernel_fdt_gpt_unchanged=True, update=new['phase'],
                storage_protection='current/normal',p2_mounted=new['p2_mounted'])


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('edge',choices=['REF-C4','C4-REF','C4-LDMIA','LDMIA-REF'])
    cli.add_argument('path',type=Path)
    cli.add_argument('release',type=Path)
    cli.add_argument('gate',type=Path)
    cli.add_argument('sha256')
    args=cli.parse_args()
    print(json.dumps(reduce(args.edge,args.path,args.release,args.gate,args.sha256),sort_keys=True,indent=2))
