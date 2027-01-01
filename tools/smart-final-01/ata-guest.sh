# Synthetic only. Use a fresh regular file. The shim rejects all devices.
set -eu
umask 077
grep -Eq '(^| )opt01[.]synthetic=1( |$)' /proc/cmdline
mkdir /tmp/ata-cdb
cd /tmp/ata-cdb
: >disk
export LC_ALL=C TEMP=33 REPLY=255
unset RUNNING DONE
case_ata() {
    label=$1
    shift
    for v in builtin trial; do
        test -f disk && ! test -L disk
        rc=0
        LD_PRELOAD=/mnt/ata-reply.so "/mnt/$v" -d sat,16 -n standby,90,91 "$@" "$PWD/disk" >text 2>"$v.trace" || rc=$?
        if [ "$rc" != "$expected" ]; then cat text "$v.trace"; exit 91; fi
        printf 'ATA %s %s %s' "$label" "$v" "$rc"
        awk '/^85/ {printf " %s",$1} END{print ""}' "$v.trace"
        case "$label" in
            before) grep -q '^No self-tests have been logged' text ;;
            start) grep -Fxq 'Testing has begun.' text ;;
            running) grep -q 'Self-test routine in progress' text ;;
            after) grep -Eq '^# *1 +Extended offline +Completed without error' text ;;
        esac
    done
    cmp builtin.trace trial.trace
}
expected=0
case_ata power
case_ata admit -H -c
case_ata before -b exit -l xselftest,selftest
case_ata start -t long
export RUNNING=1
case_ata running -H -c -A -b exit
case_ata full -H -A -c -b exit -l error -l selftest
unset RUNNING
export DONE=1
case_ata terminal -H -c -A -b exit
case_ata after -b exit -l xselftest,selftest
case_ata standard -b exit -l selftest
REPLY=0 expected=90
case_ata standby -t long
echo 'PASS ATA SAT16 guard, start, poll, terminal and logs'
