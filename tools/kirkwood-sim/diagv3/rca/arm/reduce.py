"""Private RCA replay of a single truncated ARM926 console. No toolchain or guest needed."""
import hashlib
import json
from pathlib import Path
import re

import os
HERE = Path(os.environ["D3"])/"rca-asm"
G2 = HERE.parent/'rr/private/g2'
PINS = {
    'fault0/console': '80dcae250445040346650b0bccc35dd87c8b14ce8e29d42b2c8046cd9a790f2e',
    'fault0/start.json': '2797d19027da6b942d70bdc7e4333bcd4a0c4affd4180ab27f0b1c22a30d2620',
    'layout.json': 'b5c00e5356e8b9d779d8fcc360ad0f73b4d518206bac4a9ee0b00015eb249e5d',
    'evidence.json': '806009a9cc9a191b43fe13fe6687fa44528bd06010eb70c9b36dd04a6c3f17af',
}

def expect(ok,label):
    if not ok:
        raise ValueError(label)

def read(folder,name):
    raw = (folder/name).read_bytes()
    expect(hashlib.sha256(raw).hexdigest()==PINS[name],name)
    return raw

def fmt(n):
    return f'{n:08x}'

def analyse(raw,ev,layout):
    log = raw.decode().replace('\r','')
    expect(len(raw)==4096 and log.endswith('0xd0841000 allocated at') and
           'Register r7 information:' in log and 'Call trace:' not in log,'truncation')
    stages = [
        'md0 : active raid1 sdc3[1] sdb3[0]', '65472 blocks super 1.0 [2/2] [UU]',
        'RETRY-BEGIN sdb 32768', 'I/O error, dev sdb, sector 34816 op 0x0:(READ)',
        'md/raid1:md0: sdb3: rescheduling sector 32768',
        'md/raid1:md0: redirecting sector 32768 to other mirror: sdc3', 'REDIRECT-OK',
        'mdadm: hot removed /dev/sdb3 from /dev/md0','DEGRADED-OK',
        'mdadm: added /dev/sdd3','RECOVER-READ','8<--- cut here ---',
    ]
    positions = [log.index(s) for s in stages]
    expect(positions==sorted(positions) and 'RR-RETURN' not in log,'MD order')
    hashes = re.findall(r'^([0-9a-f]{64})  /tmp/got$',log,re.M)
    expect(len(hashes)==3 and len(set(hashes))==1,'MD hashes')
    for s in ['sym1: bad DSA (8c50ff) in done queue.', 'ABORT operation complete.',
              'Internal error: Oops: 5 [#1] ARM', 'IRQs off', 'Mode SVC_32', 'ISA ARM']:
        expect(s in log,s)
    ctx = re.search(r'^CPU: .+$',log,re.M).group()
    info = log[log.index('pc : [<'):log.index('Flags: ')]
    regs = dict(re.findall(r'(pc|lr|psr|ip|sp|fp|r\d+)\s*:\s*(?:\[<)?([0-9a-f]{8})',info))
    expect(len(regs)==17,'register set')
    r = {k:int(v,16) for k,v in regs.items()}
    for key in ('pc','lr'):
        sym,off,length = re.search(rf'^{key.upper()} is at (\S+)\+0x(\w+)/0x(\w+)$',log,re.M).groups()
        base,size,_,_ = next(s.split() for s in ev['symbols'] if s.endswith(' '+sym))
        expect(int(base,16)+int(off,16)==r[key] and int(length,16)==int(size,16),key)
    asm = {int(s[:8],16):s.split()[1] for s in ev['arm']}
    pc,lr = r['pc'],r['lr']
    expect(asm[pc]=='e5d01214' and asm[lr-4]=='ebfff539','PC/LR')
    # A32 BL is relative to instruction +8 with a signed, scaled imm24.
    imm24 = int(asm[lr-4],16)&0xffffff
    destination = lr+4+4*((imm24^0x800000)-0x800000)
    expect(destination==pc-0x20,'BL destination')
    f = layout['layout_bytes']
    np,cp,idx = r['r5'],r['r1'],r['r4']
    tp = np+f['hcb.target']+f['size.sym_tcb']*idx
    field = tp+f['tcb.starget']
    expect(r['r3']==np+idx*f['size.sym_tcb'] and field==r['r3']+180==np+f['hcb.target2.starget'],'TCB')
    expect(r['r7']==cp and r['r2']==cp+f['ccb.scsi_smsg2']+1 and f['ccb.target']==966,'CCB')
    expect(r['r8']==f['SIR_BAD_SCSI_STATUS']==1 and r['r9']==idx==2 and r['r6']==0,'SIR')
    expect(f['reg.dsps']==48 and f['reg.sdid']==6 and f['HF_SENSE']==16,'SIR offsets')
    expect(f['wide_mask']==2 and f['wide_from_starget']==f['starget.data']+f['wide_byte']==532,'SPI')
    addr = r['r0']+f['wide_from_starget']
    expect(f'virtual address {fmt(addr)} when read' in log and
           f'[{fmt(addr)}] *pgd=00000000' in log,'fault address')
    residues = {key:hex(v%f['size.cluster']) for key,v in
                [('np',np),('tp',tp),('starget_slot',field),('cp',cp),('r0',r['r0'])]}
    return dict(
        md=dict(stages=stages,block_bytes=4096,readbacks=len(hashes),readback_sha256=hashes[0],
                earlier_dsa='008c50ff',rr_return=False,sync_completed=None),
        console=dict(bytes=len(raw),truncated=True,last_partial='Register r7',call_trace=None,
                     context=ctx,registers=regs,pgd='00000000',read_fault=fmt(addr)),
        arm=dict(pc=asm[pc],lr_minus_4=asm[lr-4],callee=fmt(destination),symbols=ev['symbols'],
                 inferred_path=['sym_interrupt','sym_int_sir','sym_sir_bad_scsi_status',
                                'sym_prepare_nego.constprop.0','sym_check_goals','spi_support_wide'],
                 sir=r['r8'],sdid_low4=r['r9'],ccb_target=idx,
                 possible_status=[f['S_CHECK_COND'],f['S_TERMINATED']],hf_sense=False,
                 request_sense_submitted_by_this_path=False),
        addresses=dict(np=fmt(np),cp=fmt(cp),tp=fmt(tp),slot_starget=fmt(field),
                       loaded_starget=regs['r0'],wide_offset=f['wide_from_starget'],
                       cluster_residue=residues,dma_mapping_of_r0=None),
        scope=dict(disposition='excluded',cause_of_pointer_value=None,
                   target_driver_enabled=False,md_fault_attributed=False))

def replay():
    raw = read(G2,'fault0/console')
    start = json.loads(read(G2,'fault0/start.json'))
    layout = json.loads(read(HERE,'layout.json'))
    ev = json.loads(read(HERE,'evidence.json'))
    variants = json.loads((HERE.parent/'variants.json').read_text())
    hashes,conf = ev['sha256'],ev['configs']
    expect(start['boot']['kernel']==hashes['zImage']==variants['guests']['RR'],'kernel')
    expect(start['runner']==ev['fixture']['sha256'] and start['mode']=='fault0','runner')
    expect(start['kit']['fault.sh']==hashlib.sha256((G2/'retry.sh').read_bytes()).hexdigest(),'script')
    expect(hashes['driver']==hashes['guest_base_driver']==layout['sha256']['object']==
           layout['sha256']['reproduced'],'driver')
    expect(start['boot']['cc']==layout['sha256']['compiler'],'compiler')
    expect(conf['target']==conf['napi96'] and conf['target']['sha256']==variants['common']['config'],'config')
    expect('# CONFIG_SCSI_SYM53C8XX_2 is not set' in conf['target']['settings'] and
           'CONFIG_SATA_MV=m' in conf['target']['settings'] and
           'CONFIG_SCSI_SYM53C8XX_2=y' in conf['grr']['settings'],'driver config')
    out = analyse(raw,ev,layout)
    out.update(sha256={**PINS,**hashes,'retry.sh':start['kit']['fault.sh']},configs=conf)
    return out

if __name__ == '__main__':
    print(json.dumps(replay(),indent=2,sort_keys=True))
