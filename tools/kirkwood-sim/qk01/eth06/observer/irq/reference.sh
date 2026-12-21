set -eu
read -r id_stat <proc/self/stat
id_rest=${id_stat##*) }
set -- $id_rest
test "$#" -ge 20
printf 'a=%s,%s ' "407" "${20}"
set -eu
while IFS= read -r seq; do
    case "$seq" in ''|*[!0-9]*) exit 2;; esac
    (
        stage=storage
        trap 'rc=$?; if test "$rc" -ne 0; then echo "$seq fail=$stage,$rc"; fi' 0
stage=uptime
read -r uptime rest <proc/uptime
stage=interrupts
irq=$(awk -v v=30: '$1==v && $NF=="eth0" {print $2; n++} END{exit n!=1}' proc/interrupts)
stage=spurious
{
    read -r label count
    test "$label" = count
    read -r label unhandled
    test "$label" = unhandled
    read -r label last unit
    test "$label:$unit" = last_unhandled:ms
} <proc/irq/30/spurious
obs="$uptime,$irq,$count,$unhandled,$last"

        printf '%s %s obs=%s\n' "$seq" aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa "$obs"

    )
done
