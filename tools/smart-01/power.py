"""Generate a separate OFFLINE overlay. Never activate it or replace smartctl on error."""
from pathlib import Path
import os
import subprocess as sp
from arm import archived, here, opt

old = '''                output=$(storage_smart "$dev/$name" 2>&1) || status=$?
                power_probes=$((power_probes + 1))
                power=$(storage_smart_power "$status" "$output") || power=unknown'''
new = '''                case "$role:$raid_state:$pm" in
                    [01]:healthy:active)
                        /run/smart-01/power "$role" "$name" "$sequence" || status=$?
                        case "$status" in 0) power=spinning ;; 90) power=standby ;; *) power=unknown ;; esac ;;
                    *)
                        output=$(storage_smart "$dev/$name" 2>&1) || status=$?
                        power=$(storage_smart_power "$status" "$output") || power=unknown ;;
                esac
                power_probes=$((power_probes + 1))'''


def build(dest, sources):
    native = sources/'storage-health-native'
    native.mkdir(parents=True)
    for filename in ['storage-power.h', 'storage-bbl.h'] + ['storage-health-native/'+n for n in
            ('health.c', 'identity.h', 'policy.h', 'passive.h')]:
        (sources/filename).write_bytes(archived(opt, 'buildroot/full-system/'+filename))
    (sources/'mock.c').write_bytes(archived(opt, 'tools/opt-04/passive/mock.c'))
    flags = [os.environ['CC'], '-O2', '-Wall', '-Wextra', '-Werror', '-s', '-fstack-protector-strong',
             '-I', native, '-I', sources, '-ffunction-sections', '-fdata-sections', '-Wl,--gc-sections']
    sp.run([*flags, here/'power.c', '-o', dest/'power'], check=True)
    sp.run([*flags, here/'bench.c', here/'d0.c', '-o', dest/'bench'], check=True)
    for name in ('health-compat.sh','revival-storage-health'):
        s = (dest/name).read_text()
        if s.count(old)!=1:
            raise ValueError(name)
        (dest/('power-'+name)).write_text(s.replace(old,new))
