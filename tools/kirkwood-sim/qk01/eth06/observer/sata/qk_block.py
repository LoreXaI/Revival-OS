# SPDX-License-Identifier: GPL-3.0-or-later
"""Run only with the QK-01 throwaway RAID fixture and matching guest kernel."""
from pathlib import Path
import sys
import trial
from standby_guest import overlay
from sync_trial import sub

base, dest, mod, reader = (Path(arg).resolve() for arg in sys.argv[1:5])
stale = int(sys.argv[5])
mode = int(sys.argv[6])
if stale not in (0,1) or mode not in (0,1,2):
    raise ValueError("experiment")
image = base/'base.ext4'
extras = sub(trial.read(image,'/qk-extras').decode(),'umount /sys', '''
read -r a </sys/block/sdb/diskseq
read -r b </sys/block/sdc/diskseq
echo "$a $b" >/run/qk-seq
umount /sys''')
init = trial.read(image,'/qk-init').decode().split('insmod /qk.ko')[0]+f"""
read -r a b </run/qk-seq
sync
insmod /qk_first.ko seq0=$((a+{stale}*100)) seq1="$b" mode={mode}
/qk_io >/events || {{ echo "QK_ERR $?"; exit 1; }}
sync
echo QK_IDLE_DONE
reboot -f
"""
overlay(base,dest,{'/qk-init':init.encode(), '/qk-extras':extras.encode(),
                  '/qk_first.ko':mod.read_bytes(), '/qk_io':reader.read_bytes()})
