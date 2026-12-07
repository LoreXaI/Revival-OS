# Shared LCD-only hardware gate. The caller defines skip().
device=/dev/ttyS0
tree=/sys/firmware/devicetree/base
runtime=/run
marker=/etc/revival/lcd-hardware
[ "$(id -u)" -eq 0 ] || skip root-required
[ -f "$marker" ] && [ ! -L "$marker" ] &&
    printf '%s\n' qu43-v1.3-a125-uart0 | cmp -s - "$marker" || skip profile-disabled
[ -r "$tree/compatible" ] &&
    tr '\000' '\n' <"$tree/compatible" | grep -Fxq qnap,ts419 || skip board-unverified
[ -r /proc/cmdline ] && [ -r /sys/class/tty/console/active ] && [ -r /etc/inittab ] ||
    skip console-status-unavailable
if grep -Eq '(^|[[:space:]])(ttyS0)([[:space:]]|$)' /sys/class/tty/console/active ||
    grep -Eq '(^|[[:space:]])(console=(ttyS0|uart)|earlycon(=|[[:space:]]|$)|earlyprintk(=|[[:space:]]|$)|kgdboc=ttyS0)' /proc/cmdline ||
    grep -Eq '^[[:space:]]*[^#[:space:]].*( |/|:)ttyS0( |:|$)|^[[:space:]]*ttyS0:' /etc/inittab; then
    skip uart0-console
fi
[ -d "$tree/chosen" ] && [ ! -e "$tree/chosen/stdout-path" ] &&
    [ ! -e "$tree/chosen/linux,stdout-path" ] || skip device-tree-console
[ -c "$device" ] && [ ! -L "$device" ] &&
    awk '
        $1=="0:" && tolower($3)=="mmio:0x00000000f1012000" ||
        $1=="0:" && tolower($3)=="mmio:0xf1012000" { matched=($2=="uart:16550A") }
        END { exit !matched }
    ' /proc/tty/driver/serial || skip uart0-unverified
