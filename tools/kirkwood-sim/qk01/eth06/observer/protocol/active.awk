# Only the spinning profile. Never use a publication time as an attribute time.
BEGIN {
    now=int(now)
    for (i=0;i<2;i++) {
        path="./mock/sys/block/md0/md/rd" i "/block/../diskseq"
        if ((getline seq < path)!=1 || seq !~ /^[1-9][0-9]*$/ || seq in source) {
            bad=1
            exit 1
        }
        source[seq]=i
        close(path)
    }
}
NR==1 {
    if (NF!=1 || $1 !~ /^(0|[1-9][0-9]*)$/ || $1>now || now-$1>330) {
        bad=1
        exit 1
    }
    pub=$1
    next
}
{
    if (NF!=9 || $1 !~ /^(0|[1-9][0-9]*)$/) {
        bad=1
        exit 1
    }
    if (!($1 in source)) next
    i=source[$1]
    if (seen[i]++ || $3!="spinning" || $4 !~ /^(0|[1-9][0-9]*)$/ ||
        $4>pub || now-$4>=1800 || $6!="passed" || $7!="good") {
        bad=1
        exit 1
    }
    out[i]=now-$4
}
END {
    if (bad || !seen[0] || !seen[1]) exit 1
    for (i=0;i<2;i++) printf " passed,good,%d",out[i]
}
