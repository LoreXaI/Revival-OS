"""Read-only cross-check of the private offline delivery. No device operations."""
import argparse
import json
from pathlib import Path
from report import reduce_guest, digest
from reduce import summary, require

CASES = {'raid5-3','raid5-4','raid6-4','single-ext4','raid1-pair',
         'raid0-2','raid0-3','raid0-4','raid1-2','raid1-3','raid1-4','raid10-4'}


def audit(root):
    kit = root/'kit'
    meta = json.loads((kit/'diag.json').read_text())
    review = json.loads((root/'KIT-REVIEW-B.json').read_text())
    require(digest(kit/'diag.json')==review['diag_json_sha256'] and
            review['verdict']=='PASS offline', 'B review')
    require(not meta['installed'] and not meta['signed_for_device'], 'scope')
    for folder, key in [('forward','forward'),('return','rollback')]:
        sums = kit/folder/'SHA256SUMS'
        require(digest(sums)==meta[key], key)
        lines = [s.split() for s in sums.read_text().splitlines()]
        require(len(lines)==2 and {f for _,f in lines}==
                {'RootFS1-stock.bin','revival-direct.uImage'},'pair')
        for pin, f in lines:
            require(digest(kit/folder/f)==pin, f)
    for path, key in [('kit/diag.ext4','p1'), ('target/return.ext4','return_p1')]:
        require(digest(root/path)==meta[key], path)
    for key in ('notes','obj/Module.symvers','obj/System.map','obj/vmlinux','obj/arch/arm/boot/zImage'):
        require(digest(root/'target'/Path(key).name)==meta['artifacts'][key],key)
    for name,pin in meta['module_sha256'].items():
        module, = (root/'target/modules').glob('lib/modules/*/kernel/'+name)
        require(digest(module)==pin,name)
    guest = reduce_guest(root)
    inputs = guest['boots']['diag']['inputs']
    require(digest(root/'collect.arm')==inputs['collect'], 'collector')
    require(digest(root/'qemu/zImage')==inputs['zImage'], 'guest')
    rescue = root/'rescue'
    require((rescue/'SHA256SUMS').read_text().splitlines()==[
        meta['return_p1']+'  incumbent.ext4', meta['p1']+'  candidate.ext4'], 'rescue roots')
    verdicts = (rescue/'verdict.log').read_text().splitlines()
    require(len(verdicts)==2 and all(s.startswith('PASS ') for s in verdicts),'rescue')
    receipts = {name:pin for pin,name in
                (s.split() for s in (rescue/'inputs.sha256').read_text().splitlines())}
    for path in ('rescue-r4.py','console.log','verdict.log'):
        require(digest(rescue/path)==receipts[path],path)
    matrix = {}
    for case in sorted(CASES):
        path = root/'matrix'/(case+'.json')
        row = json.loads(path.read_text())
        checks = 2 if case.startswith(('raid5','raid6')) else int(case.startswith(('raid1',)))
        require(row['case']==case and row['profile']=='OFF' and row['checks']==checks and
                row['sha_checks']>=5 and row['e2fsck'] and row['clean_exit'] and
                row['reassembled_ro']==(case!='single-ext4') and
                row['log_sha256']==digest(path.with_suffix('.log')) and
                row['kernel_sha256']==inputs['zImage'] and row['root_sha256']==meta['p1'] and
                (case!='raid1-pair' or row['metadata']=='1.0'),case)
        matrix[case] = {k:row[k] for k in ('metadata','log_sha256','checks','sha_checks',
                                         'e2fsck','reassembled_ro','recovery_new_members')}
        matrix[case]['summary_sha256'] = digest(path)
    extra = root/'extra2'
    solo = summary((extra/'solo.bin').read_bytes(),16,0)
    console = (extra/'console').read_text()
    require('PASS reap' in console and 'PASS-ALL' in console and
            'STOPPED %d 0 1'%solo['records'] in console,'extra')
    for t in (guest['traces']['md'], solo):
        require(t['md']['checked'] and not t['md']['unanchored'] and t['md']['marks'] and
                t['counts']['md_request']==t['counts']['md_return']==t['counts']['md_done_sync'],
                'short MD sample')
    return dict(schema=1,kit_sha256=digest(kit/'diag.json'),review_sha256=digest(root/'KIT-REVIEW-B.json'),
                md_off=matrix,guest_columns=guest['medians'],solo=solo,reap_console_sha256=digest(extra/'console'),
                rescue_verdicts=verdicts,rescue_inputs=receipts,
                arm12=json.loads((root/'arm12.log').read_text()),arm5=json.loads((root/'arm5.log').read_text()))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    print(json.dumps(audit(parser.parse_args().archive), indent=2, sort_keys=True))
