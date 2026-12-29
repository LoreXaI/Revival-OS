set -eu
for variant in probe-cache cache obj ref; do
    if test "$variant" = probe-cache; then python3 -B probe.py;fi
    python3 -B variants.py "$variant"
    bash make.sh "$variant"
done
for unit in native U.ko U.note; do cmp "ref/$unit" "$R/out/lab-results/raid1-opt-02/c/kit/$unit"; done
