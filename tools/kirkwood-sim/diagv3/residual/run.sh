set -eu
umask 077
case "$1" in g[1-9][0-9]) ;; *) exit 2;; esac
test ! -e "$RR/STOP"
test ! -e "$W/STOP"
name="$1"
dest="$RR/residual/$name"
mkdir -m700 "$dest"
work="$W/residual-$name"
mkdir -m700 "$work"
python3 -B generate.py "$work/recipe"
cp -a "$work/recipe" "$dest/"
rc=0
python3 -B "$work/recipe/retry.py" "$R/out" "$W/tools/raid1-opt-02/guest" "$W/trace/obj/arch/arm/boot" "$work/log" 0617104b59e22ef2e085a6d7f631ed4fceb9ba8482be71a6f1a545481d435b52 "$RR" >"$dest/host.log" 2>&1 || rc=$?
cp -a "$work/log/." "$dest/"
tail -8 "$dest/host.log"
exit "$rc"
