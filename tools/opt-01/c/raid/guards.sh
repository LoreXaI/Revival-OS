set -eu
for mode in fault0 edge functional writer services;do
for tag in obj cache; do
    python3 -B guard.py "$tag-$mode:$tag:$mode:0" || echo REJECT "$tag-$mode"
done
done
