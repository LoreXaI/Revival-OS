"""Replacements during a real readlinkat call on synthetic files only."""
from pathlib import Path
import os, subprocess, sys, tempfile, shutil
import json

def stat(t):
    return '42 (test) S ' + '1 ' * 18 + f'{t} 0 0\n'

def run(exe):
    runner = [*exe[:-1], str(Path(exe[-1]).resolve(strict=True))]
    cases = {}
    for mode in ('listener', 'fds'):
        faults = ['ok', 'lost', 'inode', 'start', 'replaced', 'image']
        if mode == 'fds':
            faults.append('added')
        for fault in faults:
            with tempfile.TemporaryDirectory(dir='.') as tmp:
                root = Path(tmp).resolve()
                f = root/'fixture'
                d = f/'42'
                (d/'fd').mkdir(parents=True)
                (f/'.synthetic').touch()
                (f/'net').mkdir()
                (f/'net/tcp').write_text('0: 0100007F:05A5 none 0A 0 0 0 0 0 123\n')
                (d/'stat').write_text(stat(700))
                (f/'restart').write_text(stat(701))
                image = root/'image'
                image.touch()
                (d/'exe').symlink_to(image)
                (d/'fd/2').symlink_to('socket:[123]')
                (f/'new-link').symlink_to('socket:[124]')
                (f/'new-image').symlink_to(root/'other')
                shutil.copytree(d, f/'other', symlinks=True)
                args = [mode, '42', '700' if mode=='fds' else '0100007F:05A5', str(image)]
                p = subprocess.run(runner+args, cwd=root, capture_output=True, timeout=5,
                                   env=dict(os.environ,CENSUS_PROC=str(f), FAULT=fault))
                expected = b'1 123\n' if mode=='fds' else b'42:700:123\n'
                if fault == 'ok':
                    ok = p.returncode == 0 and p.stdout == expected
                else:
                    ok = p.returncode == 1 and not p.stdout
                if not ok or p.stderr:
                    raise ValueError((mode, fault, p.returncode, p.stdout, p.stderr))
                cases[mode+'-'+fault] = p.returncode
    print(json.dumps(cases, indent=2, sort_keys=True))
if __name__ == '__main__':
    run(sys.argv[1:])
