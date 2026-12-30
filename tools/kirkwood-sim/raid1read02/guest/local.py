"""Use the same file, guest-only device guards and unique pattern as READ-01."""
def install(here,out,mode):
    c=out/'local.c'
    s=c.read_text().replace('int main(', 'static int seedmain(')
    c.write_text(s+(here/'probe.inc').read_text())
    if mode=='live':
        src=c.read_text().replace('int main(', (here/'pid.inc').read_text()+'\nint main(')
        c.write_text(src.replace('unsigned count=atoi', """
    if(!strcmp(mode,"pid")) return pidtest();
    if(!strcmp(mode,"cut") || !strcmp(mode,"drain")) return contraction(mode);
    unsigned count=atoi"""))
        p=out/'ra.sh'
        org=p.read_text()
        p.write_text(org[:org.index('for profile in')]+"""
for scenario in pid drain cut; do
    echo PROFILE "$scenario"
    if test "$scenario" = pid; then echo 512 > "$ra"; else echo 128 > "$ra"; fi
    sync
    echo 3 >/proc/sys/vm/drop_caches
    /mnt/local "$scenario" 0 0
    echo COMPLETE "$scenario"
done
"""+org[org.index('echo 0 > "$selector"'):])
        return
    short=['plain:128:1','seq:128:1','late:128:1','plain:512:1','plain:1024:1',
           'plain:128:512','plain:128:1024','plain:128:8192']
    long=short[:5]+['seq:512:1','late:512:1']+short[5:]
    profiles=[]
    if mode=='hints':
        for length in (64,1024,16384):
            profiles.extend(f'{k}:{length}' for k in short)
        for k in ('keep:128:1','again:128:1','alias:128:1','keep:512:1',
                  'again:512:1','alias:512:1','random:128:1','once:128:1',
                  'warm:128:1','scatter:128:1','scatter:128:8192','seek:128:8192',
                  'clean:128:1','prime:128:8192'):
            profiles.append(k+':4096')
    elif mode in ('forward','reverse'):
        profiles=[k+':270336' for k in long]
        if mode=='reverse': profiles.reverse()
    else:
        raise ValueError(mode)
    p=out/'ra.sh'
    orig=p.read_text()
    text=orig[:orig.index('for profile in')]
    text+='for profile in '+' '.join(profiles)+'''; do
    IFS=:; set -- $profile; unset IFS
    echo "$2" > "$ra"
    test "$(cat "$ra")" = "$2"
    test "$(cat "$selector")" = 0
    sync
    echo 3 >/proc/sys/vm/drop_caches
    echo PROFILE "$profile"
    /mnt/local "$1" "$4" "$3"
    sleep 0.1
    cat "$watch"
    echo COMPLETE "$profile"
done
'''
    p.write_text(text+orig[orig.index('echo 0 > "$selector"'):])
