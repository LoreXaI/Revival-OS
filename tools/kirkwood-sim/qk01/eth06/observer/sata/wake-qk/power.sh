[ "$$" -gt 1 ] && [ -f /qk.ko ] && grep -qw qk_idle=1 /proc/cmdline || exit 99
read -r state <"/run/state-${disk##*/}"
echo "CALL ${disk##*/} $state $#" >>/run/calls
case "$state" in
    standby) echo 'Device is in STANDBY mode, exit(90)'; exit 90 ;;
    unknown) exit 91 ;;
    spinning) ;;
    *) exit 99 ;;
esac
