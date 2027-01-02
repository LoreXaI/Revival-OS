# ALIGN-01B · Admission and renewal

Offline only, from `tools/kirkwood-sim`. The [dossier](../../../../wiki/docs/testing/align-01b.md) defines the contrasts. No target, firmware writer or mount on the host.

```sh
V=../../wiki/docs/testing/evidence/align-01b/v1
python3 -B -m align01.admission.review | cmp - "$V/analysis.json"
python3 -B -m unittest align01.admission.test_admission
```

The public test exercises the compiled C helper with a 32-bit page index. It checks the archived dose pairs and rebuilds the sensitivity matrix using the original ALIGN calendar. The historical coefficients come from the PIPELINE archive. The code does not estimate scheduling probabilities or replay the out-of-order interval as a timed event.

## Private evidence and regeneration

Use the local root `R` from the laboratory register, with the original PIPELINE-01, ALIGN-01 and GROW512 material. To audit the original private captures without rebuilding or rebooting use

```sh
L=$R/out/lab-results
python3 -B -m align01.admission.capture "$L" | cmp - "$V/capture.json"
```

For an independent replay use an empty output tree. Run one guest at a time under nice 19. The two object comparisons use the Kirkwood build tree, independently of the instrumented Versatile kernels.

```sh
set -eu
O=$(mktemp -d "$L/align01b.XXXXXXXX")
PY=$R/out/smb-191-server/env/bin/python
for k in G E; do
    python3 -B -m align01.admission.pair object "$L/grow512-191/build/target2" "$O/out$k" "$k" > "$O/code$k.json"
    cmp "$O/code$k.json" "$V/code$k.json"
done
for m in ref W E pG pE; do
    case "$m" in
      p*) python3 -B -m align01.admission.pair build "$R" "$O/$m" "$(echo "$m" | cut -c2)" ;;
      *) k=$m
         if test "$m" = ref; then k=G; fi
         python3 -B -m align01.admission.guest build "$R" "$O/$m" "$k" ;;
    esac
    if test "$m" != pE; then
        "$PY" -B -m align01.admission.guest boot "$R" "$O/$m" 0
    fi
    "$PY" -B -m align01.admission.ordered "$R" "$O/$m"
done
"$PY" -B -m align01.admission.shared "$R" "$O/ref"
python3 -B -m align01.admission.capture "$L" "$O" > "$O/capture.json"
python3 -B -m align01.admission.review "$O" > "$O/analysis.json"
```

`capture` checks console hashes, kernel, p1, module, payload, trace bounds and RPC counts. Each element of `steps` is a count, first and last event. Only consecutive credit increments are compacted. `first_exception` includes the VFS context of the first break with positive credit. Worker numbers are assigned per dose. `bio_pages` groups ext4 submissions by size in pages, based on their first page in [3968,4864). Historical `cache` rows give start MiB, stride KiB, request KiB, resident pages and grants. Files and clocks may change across runs. Compare the controlled contrasts and investigate differences before interpreting the natural worker order. A nonmatching RPC count invalidates the corresponding comparison.

The guest trace requires one vCPU with PREEMPT_NONE and the dedicated fixture. No live kernel use. `pair` is experimental. Do not deploy the objects or apply the emitted diff to the candidate.
