for profile in 0 1 3 4; do
    printf '?Q' | /mnt/hold "$profile" 3</tmp/data/big
done
printf '215?Q' | /mnt/hold 4 3</tmp/data/big
status=0
/mnt/hold 3 </dev/null 3</tmp/data/big || status=$?
test "$status" = 6
status=0
printf '2' | /mnt/hold 3 3</tmp/data/big || status=$?
test "$status" = 6
echo PASS-KEEPER
