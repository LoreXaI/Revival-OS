#!/usr/bin/env python3
"""Offline role mapping and replacement admission. No real block devices."""
import json
import os
from pathlib import Path
import runpy
import shlex
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
REJOIN = runpy.run_path(str(HERE / 'test-raid-rejoin.py'))
UUID, DEVS = REJOIN['UUID'], REJOIN['DEV_UUID']
COMMON = (HERE / 'storage-raid-common.sh').read_text()
REPLACE, marker, tail = (HERE / 'storage-raid-replace').read_text().rpartition('\nmain "$@"\n')
assert marker and not tail
REPLACE = REPLACE.replace('. /usr/libexec/revival/storage-raid-common.sh', COMMON)
REPLACE = REPLACE.replace('/usr/sbin/revival-storage-health-c', 'mock_bbl')
EMPTY = 'Bad Block Log : 512 entries available at offset -8 sectors\n'
PRESENT = EMPTY.rstrip() + ' - bad blocks present.\n'


def metadata(slot, feature, log=''):
    return REJOIN['examine'](slot) + f'Feature Map : {feature}\n' + log


def parse():
    setup = COMMON + f'\nwanted={UUID}; version=1.0; level=raid1; expected_count=2; examine_member "$1"'
    for mode in ('cold', 'boot', 'complete'):
        for feature, log, ok in [('0x0', '', True), ('0x1', EMPTY, True), ('0x8', PRESENT, False),
                                 ('0x9', PRESENT, False), ('0x0', PRESENT, False), ('0x8', '', False)]:
            p = subprocess.run(['sh', '-ec', setup, 'bbl', mode], text=True,
                               input=metadata(0, feature, log), capture_output=True)
            assert p.returncode == (0 if mode == 'cold' or ok else 1), (mode, feature, log, p)


def writable():
    # Keep the actual parser and supply only the already acquired metadata.
    source = (HERE.parent / 'revival-raid-read-write').read_text()
    function = source[source.index('member_events() {'):source.index('ext4_state() {')]
    parser = function[function.index("awk -F ' : '"):function.rindex('}')]
    for features in ('0x0', '0x1'):
        script = f'uuid={UUID} role=0 expected_features={features}\n' + parser
        for feature, log, ok in [(features, '', True), (features, EMPTY, True),
                                 (features, PRESENT, False), ('0x8', '', False), ('0x9', PRESENT, False),
                                 ('0x8', f'Feature Map : {features}\n', False)]:
            p = subprocess.run(['sh', '-ec', script], text=True,
                               input=metadata(0, feature, log), capture_output=True)
            assert p.returncode == (0 if ok else 1), (features, feature, log, p)


def secondary(root):
    # A deferred clients retry has only the ownership file. Refuse a stale
    # generation or a BBL veto.
    boot = (HERE / 'storage-raid-boot').read_text()
    script = COMMON.replace('/usr/sbin/revival-storage-health-c', 'mock_bbl')
    script += '\n' + boot[boot.index('services_bbl() {'):boot.index('resume_services() {')] + """
fixture=$1 mounted=$1/owner volume=secondary rc=$2
mock_bbl() { [ "$1:$2" = "bbl:$fixture/array/md" ] || exit 9; return "$rc"; }
locate_array() { md=$fixture/array; }
services_bbl
"""
    for seq, rc, ok in [(10, 0, True), (10, 3, False), (10, 4, False), (11, 0, False)]:
        (root / 'owner').write_text(f'{seq} 9:0 {UUID} fs 100 raid1 digest stamps\n')
        p = subprocess.run(['sh', '-ec', script, 'bbl', str(root), str(rc)], capture_output=True)
        assert (p.returncode == 0) == ok, (seq, rc, p)


def fixture(root):
    def values(path, **kv):
        path.mkdir(parents=True, exist_ok=True)
        for key, value in kv.items():
            (path / key).write_text(str(value) + '\n')
    array = root / 'array'
    md = array / 'md'
    values(array, diskseq=10, dev='9:0')
    values(md, uuid=UUID, metadata_version='1.0', level='raid1', raid_disks=2,
           reshape_position='none', degraded=0, sync_action='idle', resync_start='none', component_size=98304)
    (root / 'blocks').mkdir()
    for slot, disk in enumerate(('sdb', 'sdc')):
        part = disk + '3'
        member = md / ('dev-' + part)
        values(member, slot=slot, state='in_sync', offset=0)
        (member / 'bad_blocks').touch()
        (member / 'unacknowledged_bad_blocks').touch()
        (md / f'rd{slot}').symlink_to(member)
        (array / 'slaves' / part).mkdir(parents=True)
        values(root / disk / 'queue', logical_block_size=512)
        (root / disk / part).mkdir()
        (root / 'blocks' / part).symlink_to(root / disk / part)
        (member / 'block').symlink_to(root / disk / part)
    return md


def finish(root):
    script = REPLACE + f"""
state=$1 md=$1/array blocks=$1/blocks registry=$1/registry intent=$1/intent rc=$2
volume=primary level=raid1 expected_count=2 recorded_level=raid1 recorded_fs=x fs=x
recorded_slot=0 recorded_version=1.0 recorded_array={UUID} recorded_component=196608
replacement_identity=NEW saved_proof=' 1:{DEVS[1]}:KEEP ' new_record=after new_write=-
registered_nodes='/dev/sdb3 8:19 12 196640 NEW
/dev/sdc3 8:35 13 196640 KEEP'
thermal_ready() {{ :; }}
read_intent() {{ :; }}
load_record() {{ :; }}
registry_matches_intent() {{ :; }}
load_intended_members() {{ :; }}
withdraw_unused_intent() {{ return 1; }}
locate_array() {{ :; }}
confirm_volume() {{ :; }}
owned_recovery() {{ return 1; }}
mdadm() {{ [ "$1" = --examine ] && cat "$state/${{2##*/}}.metadata"; }}
mock_bbl() {{ [ "$1:$2" = "bbl:$md/md" ] || exit 9; echo checked >"$state/called"; return "$rc"; }}
save_record() {{ echo "$2" >"$1"; }}
sync() {{ :; }}
finish_replacement
"""
    intent = root / 'intent'
    registry = root / 'registry'
    called = root / 'called'
    for rc, veto_role in [(3, None), (4, None), (127, None), (0, 0), (0, 1), (0, None)]:
        intent.write_text('pending\n')
        registry.write_text('before\n')
        called.unlink(missing_ok=True)
        for slot, name in enumerate(('sdb3.metadata', 'sdc3.metadata')):
            text = metadata(slot, '0x8', PRESENT) if slot == veto_role else metadata(slot, '0x0')
            (root / name).write_text(text)
        p = subprocess.run(['sh', '-ec', script, 'bbl', str(root), str(rc)], capture_output=True)
        veto = rc != 0 or veto_role is not None
        assert p.returncode == (3 if veto else 0), (p.returncode, p.stderr, rc, veto_role)
        assert called.exists() == (veto_role is None)
        assert registry.read_text() == ('before\n' if veto else 'after\n')
        assert intent.exists() == veto
        if veto:
            assert intent.read_text() == 'pending\n'


def inventory(root, md):
    # Host jansson and OpenSSL headers. Use CPPFLAGS/LDFLAGS for a private prefix.
    code = r"""
#define main storage_main
#include "storage-layout.c"
#undef main
int main(int argc, char **argv)
{
    bool truncated=false;
    struct bbl_result bbl=bbl_scan(argv[1]);
    json_auto_t *rows=read_array_members(argv[1], &truncated, argc==2 ? &bbl : NULL);
    json_auto_t *array=json_pack("{s:O,s:o}", "members", rows, "bbl", array_bbl(&bbl));
    return truncated || !array || json_dumpf(array,stdout,JSON_COMPACT);
}
"""
    binary = root / 'inventory'
    flags = lambda name: shlex.split(os.environ.get(name, ''))
    subprocess.run(['cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', '-ffunction-sections',
                    '-fdata-sections', '-Wl,--gc-sections', '-I', str(HERE), *flags('CPPFLAGS'),
                    '-x', 'c', '-', *flags('LDFLAGS'), '-ljansson', '-o', str(binary)],
                   text=True, input=code, check=True)

    def members(*options):
        rows = json.loads(subprocess.check_output([binary, md, *options]))['members']
        return {row['device']: row for row in rows}
    assert all('bbl' not in row for row in members('other').values())
    assert [row['bbl']['status'] for row in members().values()] == ['clear', 'clear']
    (md / 'rd0/bad_blocks').write_text('512 8\n')
    (md / 'rd1/state').write_text('in_sync,write_error\n')
    spare = md / 'dev-sdd3'
    spare.mkdir()
    (spare / 'slot').write_text('0\n')
    (spare / 'state').write_text('replacement\n')
    rows = members()
    assert rows['/dev/sdb3']['bbl'] == dict(status='risk', sectors=8, pending=0, flags=0)
    assert rows['/dev/sdc3']['bbl'] == dict(status='risk', sectors=0, pending=0, flags=1)
    assert rows['/dev/sdd3']['bbl'] == dict(status='unknown', sectors=None, pending=None, flags=None)
    (md / 'rd1/state').write_text('in_sync\n')
    (md / 'rd1/bad_blocks').write_text('516 32\n')
    bbl = json.loads(subprocess.check_output([binary, md]))['bbl']
    assert bbl['status'] == 'overlap' and bbl['overlap'] == 4 and bbl['affected'] == 3, bbl
    (md / 'rd1/bad_blocks').unlink()
    row = members()['/dev/sdc3']['bbl']
    assert row['status'] == 'unknown' and row['sectors'] is None


if __name__ == '__main__':
    parse()
    writable()
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        md = fixture(root)
        secondary(root)
        finish(root)
        inventory(root, md)
    print('PASS boot, RO, RW, secondary services, replacement veto and commit, duplicate role and overlap')
