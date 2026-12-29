set -eu
for v in cache ref obj;do
    python3 -B variants.py "$v"
    python3 -B alloc.py "$v"
    bash make.sh "slab-$v"
done
python3 -B variants.py ref
