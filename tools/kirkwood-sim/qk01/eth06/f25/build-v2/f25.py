# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce the two existing images and check the 01B pairing in memory."""
import contextlib
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import runpy
import struct
import zlib
from relink import relink


def need(ok, what):
    if not ok:
        raise ValueError(what)


def digest(blob):
    return sha256(blob).hexdigest()


def read(path, ref):
    need(path.is_file() and not path.is_symlink(), path.name)
    raw = path.read_bytes()
    need(digest(raw) == ref, path.name)
    return raw


def parameters(elf, rows, active, f25):
    """Read the exact 32-bit little-endian Linux 6.12 kernel_param records."""
    raw = elf.read_bytes()
    need(raw[:6] == b'\x7fELF\x01\x01', 'ELF32 LE')
    off, = struct.unpack_from('<I', raw, 32)
    width, count = struct.unpack_from('<HH', raw, 46)
    need(width == 40, 'section headers')
    sections = [struct.unpack_from('<10I', raw, off+i*width) for i in range(count)]
    table = {r[7]: (int(r[1], 16), int(r[2]), sections[int(r[6])])
             for r in rows if r[6].isdigit() and ('t0_' in r[7] or 'f25_' in r[7])}

    def value(name):
        return table[name][0]

    def data(name):
        addr, size, sec = table[name]
        need(sec[1] == 1 and sec[3] <= addr and addr+size <= sec[3]+sec[5], name)
        begin = sec[4] + addr-sec[3]
        return raw[begin:begin+size]

    names = ('t0_ifindex', 't0_peer', 't0_port', 't0_offset', 't0_capture')
    if f25:
        names += ('f25_sizes','f25_capture')
        need(table['mv_f25_active'][2][1]==8 and table['mv_f25_active'][1]==1,'initially inactive')
    need(all(('__param_'+p in table) == active for p in names), 'T0 parameters')
    if not active:
        return []
    for name in names:
        expected = '__param_str_' + name
        need(data(expected) == ('mv643xx_eth.'+name+'\0').encode(), name)
        text, mod, ops, perm, level, flags, arg = struct.unpack('<IIIHbBI', data('__param_'+name))
        need(text == value(expected) and mod == flags == 0 and perm == 0o600, name+' mode')
        if name in ('t0_capture','f25_capture','f25_sizes'):
            prefix = name.removesuffix('_capture')
            need(ops == value(prefix+'_ops') and arg == 0, 'capture binding')
            need(struct.unpack('<4I',data(prefix+'_ops')) ==
                 (0,value(prefix+'_set'),value(prefix+'_get'),0), 'capture callbacks')
        else:
            need(arg == value(name), name+' binding')
    need(table['t0_stride'][2][1] == 8 and table['t0_stride'][1] == 4, 'zero-initialized stride')
    need(table['t0_banks'][2][1] == 8 and (f25 or table['t0_banks'][1] == 95536), 'banks')
    return list(names)


def main():
    os.umask(0o077)
    fixture = Path(os.environ['FIXTURE']).resolve()
    alternate = Path(os.environ['B01']).resolve()
    runner = fixture / 'arm/image/wrapper/wrapper.py'
    runner_pin = '7fda2dbc46780ecf924c5340fc424c49d1887d67308cd463c2ff69a34729e3c0'
    read(runner,runner_pin)
    baseline = json.loads(read(runner.with_name('result.json'),
        'f2faaca7f6903c554520b53e07e5b718e1642fa268cf7f1cea610429316a2245'))
    earlier = runpy.run_path(str(runner))
    nor, layout = earlier['nor'], earlier['layout']
    ref = json.loads(read(alternate/'receipt.json',
        '02917fc71141dac0b6f7166e9fa444f1ab8efc34d8721dd47d04d317563ca49f'))
    dtb = read(alternate/'H3-01B.dtb',ref['dtb'])
    root = read(alternate/'pair/RootFS1-stock.bin',ref['pair']['RootFS1-stock.bin'])
    control = read(alternate/'pair/revival-direct.uImage',ref['pair']['revival-direct.uImage'])
    need(root == earlier['root'] and len(root) == 9 << 20, 'rescue mismatch')
    need(len(dtb) == 11828 and earlier['dtb'] != dtb, 'alternate DTB')
    results = {}
    records = {}

    def inspect(w, mode, env, prefix, build, tree, h3, out):
        earlier['checked'](w,mode,env,prefix,build,tree,h3,out)
        need(earlier['result'][mode] == baseline[mode], 'prior wrapper drift')
        pack(w,mode,out[mode])
        if mode=='T0':
            records.update(relink(w,env,prefix,build,tree,h3,earlier))
            pack(w,'F25' if records['enabled_in_build'] else 'T0',records['image'])

    def pack(w,mode,info):
        elf = w/'vmlinux'
        params = parameters(elf, earlier['symbols'](elf), mode != 'H3', mode=='F25')
        z = read(w/'arch/arm/boot/zImage',info['zImage'])
        entry = layout['ZIMAGE_ENTRY']
        label = b'Revival Kirkwood direct' if mode == 'H3' else b'ETH-T0 v4 + 01B'
        if mode=='F25':
            label = b'ETH-F2.5 v2 + 01B'
            records['allocated_B'] = {r[7]:int(r[2]) for r in earlier['symbols'](elf)
                                      if r[7] in ('t0_banks','f25_b','mv_f25_active')}
        wrapped = nor['legacy'](z+dtb,2,0,entry,label)
        cap = 7*256*1024
        if mode == 'H3':
            need(wrapped == control, 'archived H3-01B mismatch')
        need(6*256*1024 < len(wrapped) <= cap, 'prefix capacity')

        def validate(blob):
            body,load,pc = nor['payload'](blob,2,0)
            need(len(body)+64 == len(blob), 'exact extent')
            need(load == pc == entry == 0x04000000, 'load and entry')
            need(layout['check_dtb'](body,dtb) == len(z), 'DTB identity and alignment')
            need(body == z+dtb, 'kernel identity')
            need(blob[32:64].rstrip(b'\0') == label, 'label')
            need(zlib.crc32(blob[:4]+bytes(4)+blob[8:64]) == int.from_bytes(blob[4:8],'big')
                 and zlib.crc32(body) == int.from_bytes(blob[24:28],'big'), 'CRC')
        validate(wrapped)
        with contextlib.redirect_stdout(io.StringIO()) as msg:
            footprint = layout['check_decompression'](z+dtb,len(z),elf,w/'arch/arm/boot/compressed/vmlinux')
        need(footprint == info['resident_B'], 'residency')
        dest = layout['KERNEL_DESTINATION']
        spans = [(0,dest,'low memory'),(dest,dest+footprint,'kernel'),
                 (0x800000,0xa00000,'kernel stage'),(0xa00000,0xa00000+len(root),'RootFS1'),
                 (entry,entry+len(z)+len(dtb)+layout['ZIMAGE_WORKSPACE'],'execution')]
        layout['validate_intervals'](spans,False)
        def flip(b, i):
            return b[:i]+bytes([b[i]^1])+b[i+1:]
        tests = dict(header_crc=flip(wrapped,4), kernel_crc=flip(wrapped,64),
                     truncated=wrapped[:-1], extra=wrapped+b'x',
                     wrong_load=nor['legacy'](z+dtb,2,0,entry+4,label),
                     wrong_dtb=nor['legacy'](z+earlier['dtb'],2,0,entry,label),
                     altered_kernel=nor['legacy'](flip(z,100)+dtb,2,0,entry,label),
                     wrong_label=nor['legacy'](z+dtb,2,0,entry,b'wrong'))
        for test,blob in tests.items():
            try:
                validate(blob)
            except ValueError:
                continue
            raise ValueError('accepted '+test)
        results[mode+'+01B'] = dict(label=label.decode(), wrapper_sha256=digest(wrapped),
              wrapper_B=len(wrapped),prefix_free_B=cap-len(wrapped),slot_free_B=(2<<20)-len(wrapped),
              zImage_sha256=digest(z),zImage_B=len(z),elf_sha256=info['vmlinux'],
              driver_sha256=info['driver'],notes_sha256=info['notes'],bad_inputs_rejected=sorted(tests),
              parameters_0600=params, stage_gap_B=0x800000-dest-footprint,
              resident_B=footprint,workspace=msg.getvalue().strip())
    fn = earlier['mod']['main']
    fn.__globals__['image'] = inspect
    with contextlib.redirect_stdout(io.StringIO()) as buf:
        fn()
    need(json.loads(buf.getvalue()) == earlier['prior'], 'old image replay')
    ref_h3 = earlier['h3']/'pair'
    need(read(ref_h3/'revival-direct.uImage', baseline['H3']['wrapper_sha256']) == earlier['original']
         and read(ref_h3/'RootFS1-stock.bin',baseline['rootfs1_sha256']) == root,'rollback pair')
    earlier['result']['stock_pair_reverified'] = True
    need(earlier['result'] == baseline, 'old wrapper replay')
    control = dict(schema='eth-t0-v4-sata-01b-offline-1', variants={k:v for k,v in results.items() if not k.startswith('F25')},
                dtb_sha256=digest(dtb),dtb_B=len(dtb),rootfs1_sha256=digest(root),
                stock_pair_reverified=True, prior_wrapper_reproduced=True, wrapper_fixture_sha256=runner_pin,
                input_members=earlier['prior']['members'],shared_inputs_sha256=earlier['prior']['common_inputs'],
                exports=baseline['T0']['exports'],checked_modules=baseline['archive_modules'],
                strong_imports=baseline['unique_strong_imports'],images_saved=False,
                booted=False,physical=False,driver_runtime_checked=False,modules_loaded=False,
                live_reservations_checked=False,fit_allowed=False)


    need(digest((json.dumps(control,indent=2,sort_keys=True)+'\n').encode()) ==
         '4e644f7f259d3a060fd505f225b878dfbc67f0265ee302b1a9e6a89f54486eb3','H3 and T0 pairing')
    control.update(schema='eth-f25-sata-01b-v2',variants=results,additional_link=records)
    return control


if __name__ == '__main__':
    print(json.dumps(main(), indent=2, sort_keys=True))
