"""Rebase only against audited upstream 7.4. No changes to the caller's ATA sequence."""
from pathlib import Path
import sys
import hashlib

src = Path(sys.argv[1])
inc = Path(__file__).with_name("profiles.inc").read_bytes()
db = hashlib.sha256((src / "drivedb.h").read_bytes()).hexdigest()
if db != 'c0afeb70783dec94d7c0bb130fe79bdca1316cf871366d7a2463a65bfdc758a8':
    sys.exit('review DEFAULT and database generation')
pin = hashlib.sha256(inc + db.encode()).hexdigest()
(src / "revival.inc").write_bytes(('#define REVIVAL_PIN "' + pin + '"\n').encode() + inc)


def original(name, digest):
    path = src / name
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        sys.exit('unexpected smartmontools source ' + name)
    return raw.decode()


s = original("knowndrives.cpp", '864079c064f2d98831cb495218698a6ed830c6522065a5537cc17599884e0e76')
i = s.index('static const drive_settings * lookup_drive(')
j = s.index('\n}', i)
s = s[:i] + s[i:j].replace('knowndrives', 'db').replace('dbversion = nullptr)',
            'dbversion = nullptr, drive_database & db = knowndrives)') + s[j:]
s = s.replace('const drive_settings * lookup_drive_apply_presets(',
              'static const drive_settings * revival_lookup(const char *, const char *, std::string &);\n'
              'const drive_settings * lookup_drive_apply_presets(')
s = s.replace(' = lookup_drive(model, firmware, &dbversion);', ' = revival_lookup(model, firmware, dbversion);')
p = original('smartctl.cpp', 'eec8c5e5926a4a7df0b544fd7f1c568adc444b0775e3acabfc672e1ed3f5aaa0')
p = p.replace('          int cnt = showmatchingpresets', '''          if (!use_default_db && optind+2 == argc &&
              (!strcmp(argv[optind],"REVIVAL_CHECK") || !strcmp(argv[optind],"REVIVAL_REBUILD"))) {
            extern int revival_validate(const char *, bool);
            return revival_validate(argv[optind+1], !strcmp(argv[optind],"REVIVAL_REBUILD"));
          }
          int cnt = showmatchingpresets''')
p = p.replace('  // No error, continue in main_worker()', '''  extern bool revival_auto;
  revival_auto = use_default_db;
  // No error, continue in main_worker()''')
(src / 'knowndrives.cpp').write_text(s + '\n#include "revival.inc"\n')
(src / 'smartctl.cpp').write_text(p)
