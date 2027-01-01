"""Cross-check the independent scheduler, USB coordinator and writer replays."""
import json
from pathlib import Path
import runpy
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
lab = runpy.run_path(str(HERE/'rescue-turn.py'))
need, sha = lab['need'], lab['sha']
base, protect, combined = lab['BASE'], lab['PROTECT'], lab['COMBINED']
migration, recovery, writer = map(Path, sys.argv[1:])
report = json.loads((migration/'report.json').read_text())
runpy.run_path(str(HERE/'verify-turn.py'))['validate'](report)
receipt = json.loads((recovery/'receipt.json').read_text())
need(receipt['migration'] == sha(migration/'report.json') and
     receipt['kernel'] == lab['KERNEL'] and receipt['fixture'] == lab['TEST'] and
     receipt['rootfs_input'] == lab['ROOT'] and receipt['offline'] is True and
     receipt['p1_written'] is False, 'mixed experiments')
tests = receipt['tests']
need(list(tests) == ['invalid','held','protect','combined','final'], 'missing or unexpected boot')
need(len({t['boot'] for t in tests.values()} | {t['boot'] for t in report.values()}) == 11, 'boots')
need(tests['invalid']['outside'] == tests['held']['outside'], 'reboot boundary')
rows = {}
for key, expected in zip(tests, (base, base, protect, combined, base)):
    r = tests[key]
    source = 'lost' if key == 'final' else 'start'
    snapshot = report[source]
    pre = lab['pin'](migration/source/'p2.ext4', snapshot['p2'])
    post = lab['pin'](recovery/(key+'.ext4'), r['after_p2'])
    log = lab['pin'](recovery/(key+'.log'), r['console']).read_text()
    need(r['p1'] == expected and r['fixture'] == source and
         r['before_p2'] == (tests['invalid']['after_p2'] if key=='held' else sha(pre)), key)
    need(r['journal'] == lab['journal'](pre, snapshot) == lab['journal'](post, snapshot), 'journal')
    need(log.index('REVIVAL_USB_ROOT_RESCUE retained') < log.index('LAB_READY') <
         log.index('LAB_END '+key+' '+r['boot']) and 'USB_ROOT_SWITCH' not in log and
         'Kernel panic' not in log, 'handoff')
    if key in ('invalid','held'):
        name, result = ('held',b'revival-system-update-v1\n') if key=='invalid' else ('result',b'rolled-back\n')
        data = sp.check_output(['debugfs','-R','cat /system-update/'+name,post],stderr=sp.DEVNULL)
        need(data == result and sha(post) != sha(pre), 'system-update')
        if key == 'held':
            need('LAB_AUTO_RC0_BUT_VETO' in log and 'LAB_CLEAR_BUT_VETO' in log and
                 'REVIVAL_USB_MAINTENANCE retained held' in log, 'auto-rollback')
        else:
            need(log.count('expected a protected bundle directory') == 2, 'missing bundle')
    else:
        need(sha(post) == sha(pre), 'state changed')
    rows[key] = dict(p1=expected, console=r['console'], state=r['records'],
                     journal=r['journal'], unchanged_ext4=sha(post)==sha(pre))
evidence = {}
for route, ref in [('protected-combined-8',protect), ('original-combined-8',base),
                   ('protected-interrupted-8',protect)]:
    path = writer/route/'receipt.json'
    b = json.loads(path.read_text())
    console = lab['pin'](path.parent/'console.log', b['console']).read_text()
    marker = 'PASS p1 readback, p2 contents and both GPT windows'
    need(b['route'] == route and b['offline'] is True and b['signed_for_device'] is False and
         b['rootfs1'] == lab['ROOT'] and b['kernel'] == lab['KERNEL'] and b['original_test'] == lab['TEST']
         and b['initial_final_p1'] == ref and b['variant_p1'] == combined and b['verified_writes'] == 2
         and b['rejected_ed25519'] == 1 and b['rejected_mounted_p2'] == 2 and
         console.count(marker) == 2 and b['verdict'].startswith('PASS '), route)
    if route == 'protected-interrupted-8':
        damaged = 'PASS p1 hybrid corruption attested on host before protected rollback'
        need(b['corrupted_p1_before_rollback'] is True and console.count(damaged) == 1 and
             console.index(marker) < console.index(damaged) < console.rindex(marker), 'hybrid order')
    evidence[route] = dict(receipt=sha(path), console=b['console'], initial_final_p1=ref)
print(json.dumps(dict(scheduler=receipt['migration'], coordinator=sha(recovery/'receipt.json'),
                      observations=rows, independent_writer=evidence, operational_bfbc_at_half=False,
                      scope='Separate offline ARM926 fixtures. No physical handoff or end-to-end writer with SMART p2.'),
                 indent=2))
