# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a separate P4 reader tree and decoder from unmodified SD1."""
from pathlib import Path
import hashlib
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / 'standby_diagnostic'
POLICY = 'acdb211f65a36b410a2f2555e8574278dce95289273e2d1c18284ae42796aa91'
THERMAL = '7ca4d7ccfa417e5e47ddcc97ba4b842d3b15bb67b076480aa786d54cb2777d9c'
HELPER = 'e8939e700b995d19798083f9482e1c4cce06ae5063e5cab6a9007cbbbcd486da'
MOCK = hashlib.sha256(b'helper-p4\n').hexdigest()


def once(text, key, value):
    if text.count(key) != 1:
        raise ValueError('unexpected source: '+key[:32])
    return text.replace(key, value)


def prepare(original, policy, output):
    if hashlib.sha256(policy.read_bytes()).hexdigest() != POLICY:
        raise ValueError('wrong candidate policy')
    output.mkdir(mode=0o700)
    tree = output/'source'
    subprocess.run(['sh', BASE/'prepare.sh', original, tree], check=True)
    reader = tree/'health/health_reader.c'
    text = reader.read_text()
    start = text.index('static const char *observe(')
    end = text.index('static int channel(', start)
    text = text[:start]+'#include "proof.inc"\n\n'+text[end:]
    text = once(text, 'Only for the storage-protection contract at 5585262.', 'P4 transactional gate.')
    text = once(text, 'storage(int fd)', 'storage(int fd,struct bytes gate)')
    text = once(text, 'm.gate=get(fd,"run/revival-storage-protection/gate",160);', 'm.gate=gate;')
    text = once(text, 'struct response *r)', 'struct response *r,struct bytes gate)')
    text = once(text, '!storage(g->fd)', '!storage(g->fd,gate)')
    text = once(text, 'struct standby_status prev={0};', 'struct proof_token token={0};\n    struct standby_status prev={0};')
    text = once(text, 'observe(g,&r)', 'observe(g,&r,&token)')
    text = once(text, '!thermal(g))', '!pinned(g->fd,"usr/sbin/revival-storage-health-c",HELPER_PIN,0755) ||\n       !thermal(g))')
    for owner, helper in (('getuid()',MOCK),('0',HELPER)):
        line = '#define OWNER '+owner
        text = once(text, line, '#define HELPER_PIN "'+helper+'"\n'+line)
    text = once(text, '78eb993906ffda00d16e8fc0815aa4932074301a8786993c9b5bc39ceece3ed6', THERMAL)
    text = once(text, '9360b1a65dfb81e885f0de1fa3e0f05323cd3fc30c5ed8377693b8cb21be9e7f"\n#define THERMAL_PIN "ed21',
                POLICY+'"\n#define THERMAL_PIN "ed21')
    reader.write_text(text)
    shutil.copyfile(HERE/'proof.inc', tree/'health/proof.inc')
    fixture = tree/'health/fixture.py'
    fixture.write_text(once(fixture.read_text(), '    for command in', '''    gate=root/'run/revival-storage-protection/gate'
    gate.chmod(0o644)
    proof=gate.with_name('gate-proof')
    proof.write_text(f'v1 1001 {gate.stat().st_ino} 3200 0 0 0 0 0 0 0 0 0 0\\n')
    proof.chmod(0o644)
    helper=root/'usr/sbin/revival-storage-health-c'
    helper.write_text('helper-p4\\n')
    helper.chmod(0o755)
    for command in'''))
    codes = sorted(set(re.findall(r'BAD\(([A-Z0-9_]+),', (HERE/'proof.inc').read_text())))
    decoder = (BASE/'decode.py').read_text()
    (output/'decode.py').write_text(once(decoder,'CLOCK_BACK GATE_CLOCK',' '.join(codes)+'\nCLOCK_BACK GATE_CLOCK'))
    shutil.copyfile(BASE/'regression.py', output/'regression.py')
    overlap = (BASE/'check_overlap.py').read_text()
    overlap = once(overlap, '            publish(gate, gate.read_bytes())', '''            publish(gate, gate.read_bytes())
            proof = prot/'gate-proof'
            words = proof.read_text().split()
            words[2] = str(gate.stat().st_ino)
            proof.write_text(' '.join(words)+'\\n')''')
    overlap = once(overlap, '    tmp.replace(path)', '    tmp.chmod(0o644)\n    tmp.replace(path)')
    overlap = once(overlap, "patch = (here/'storage.patch').read_text()",
                   "patch = (here/'storage.patch').read_text() + (tree/'health/proof.inc').read_text()")
    shutil.copyfile(BASE/'storage.patch', output/'storage.patch')
    (output/'check_overlap.py').write_text(overlap)


if __name__ == '__main__':
    if len(sys.argv) != 4:
        raise SystemExit('prepare.py LEGACY_POLICY P4_POLICY NEW_DIRECTORY')
    prepare(*map(Path,sys.argv[1:]))
