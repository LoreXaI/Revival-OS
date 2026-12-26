# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a separate, fixture-only active profile using the P4 standby chain."""
from pathlib import Path
from hashlib import sha256
import subprocess
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent/'standby_p4'


def once(text, key, value):
    if text.count(key) != 1:
        raise ValueError('unexpected source: '+key[:32])
    return text.replace(key, value)


def prepare(original, policy, output):
    subprocess.run([sys.executable,'-B',BASE/'prepare.py',original,policy,output],check=True)
    tree = output/'source'/'health'
    source = tree/'health.c'
    for name,pin in [('health.c','c36149251374311db985ec4645c8c2c5d897439af44ebfd2e6a54c7597675f3b'),
                     ('health_reader.c','3dd9d6f16bfbde5584f0b9fa99ccd8453cfece6644e2c18ea51c912f01486756')]:
        if sha256((tree/name).read_bytes()).hexdigest() != pin:
            raise ValueError('standby source mismatch')
    header = tree/'health.h'
    header.write_text(once(header.read_text(), 'id[2],stamp[2];', 'id[2],stamp[2],temp[2];'))
    text = once(source.read_text(), 'uint64_t key;', 'uint64_t key,attr,temp;')
    text = once(text, 'if(key!=id[0] && key!=id[1]) continue;',
                'if(BAD(UNKNOWN_MEMBER, key!=id[0] && key!=id[1])) return HALT;')
    text = once(text, '!eq(v[2],"standby")', '!eq(v[2],"spinning")')
    text = once(text, '!eq(v[3],"-")', '!decimal(v[3],&attr) || !attr || attr>published')
    text = once(text, '!eq(v[4],"-")', '!decimal(v[4],&temp) || !temp || temp>=50')
    text = once(text, 'struct bytes h=m->diagnostic[i],a[5];',
                'if(BAD_AT(ATTR_STALE, i, now-attr>300)) return HALT;\n        struct bytes h=m->diagnostic[i],a[5];')
    text = once(text, '/* This stamp identifies a diagnostic cache, never a current attribute. */',
                'if(BAD_AT(DIAG_SAMPLE, i, stamp!=attr)) return HALT;')
    text = once(text, 'out->stamp[i]=stamp;', 'out->stamp[i]=stamp; out->temp[i]=temp;')
    source.write_text(text)
    reader = tree/'health_reader.c'
    text = reader.read_text()
    for i in ('0','1'):
        key = f's->stamp[{i}]!=prev.stamp[{i}]'
        text = once(text,key,key.replace('!=','<'))
    text = once(text, 'BAD_AT(ID_CHANGED, 0,', '''BAD_AT(TEMP_CHANGED, 0, s->stamp[0]==prev.stamp[0] && s->temp[0]!=prev.temp[0]) ||
           BAD_AT(TEMP_CHANGED, 1, s->stamp[1]==prev.stamp[1] && s->temp[1]!=prev.temp[1]) ||
           BAD_AT(ID_CHANGED, 0,''')
    text = once(text, ' standby=%', ' spinning=%')
    text = once(text, '",30"', '",300"')
    text = once(text, 'Fixed 30-minute policy, verified independently at both edges.',
                'Active profile, maximum age of actual attributes in seconds.')
    reader.write_text(text)
    decoder = output/'decode.py'
    text = once(decoder.read_text(),'CLOCK_BACK GATE_CLOCK','UNKNOWN_MEMBER CLOCK_BACK GATE_CLOCK')
    decoder.write_text(once(text,'ATTR_TIME DIAG_DISK','ATTR_STALE DIAG_SAMPLE TEMP_CHANGED ATTR_TIME DIAG_DISK'))
    for src in (BASE/'check.py',output/'check_overlap.py'):
        text = src.read_text()
        for seq,stamp in [('81','3200'),('82','3190')]:
            text = once(text,seq+' x standby - -',seq+' x spinning '+stamp+' 38')
        text = once(text,'82 passed good 1410 yes','82 passed good 3190 yes')
        if src.name == 'check_overlap.py':
            text = once(text, "patch = (here/'storage.patch').read_text()",
                        "patch = (here/'storage.patch').read_text() + (tree/'health/health.c').read_text() + (tree/'health/health_reader.c').read_text()")
        (output/src.name).write_text(text.replace("b' standby='","b' spinning='"))


if __name__ == '__main__':
    prepare(*map(Path,sys.argv[1:]))
