# Source only in the synthetic ARM926 guest.
grep -qw opt01.synthetic=1 /proc/cmdline
test "$dev" = /dev/md0
test "$(stat -c %s /tmp/data/big)" = 276824064
ifconfig lo 127.0.0.1 up
cat >/tmp/light.conf <<'CONF'
server.modules = ("mod_access")
server.bind = "127.0.0.1"
server.port = 8099
server.document-root = "/tmp/data"
server.max-connections = 4
server.max-request-size = 4
mimetype.assign = ("" => "application/octet-stream")
$HTTP["request-method"] != "GET" { url.access-deny = ("") }
CONF
mark() {
    if test -r /proc/opt02_pipe; then cat /proc/opt02_pipe; fi
    grep sym53c8xx /proc/interrupts
    grep '^Tcp:' /proc/net/snmp
}
ra=/sys/block/md0/queue/read_ahead_kb
initial=$(cat "$ra")
echo "RA-INITIAL $initial"
case '@ORDER@' in
    ac) sequence='128 256'; servers="dist media ref alt";;
    ca) sequence='256 128'; servers="alt ref media dist";;
    *) exit 2;;
esac
for window in $sequence; do
    echo "$window" > "$ra"
    for srv in $servers; do
        test "$(cat "$ra")" = "$window"
        echo "PROFILE $srv $window"
        case "$srv" in
            dist) ./ld-linux.so.3 --inhibit-cache --library-path /mnt /mnt/lighttpd -D -f /tmp/light.conf > /tmp/log 2>&1 & ;;
            media) ./media > /tmp/log 2>&1 & ;;
            *) ./light.$srv -D -f /tmp/light.conf > /tmp/log 2>&1 & ;;
        esac
        pid=$!
        sleep 1
        kill -0 "$pid" || { cat /tmp/log; exit 1; }
        for test_get in stream cold hot paced pair abort tail; do
            case "$test_get" in stream|cold|pair|abort) sync;echo 3 > /proc/sys/vm/drop_caches;; esac
            echo "MODE $test_get"
            mark
            if test "$test_get" = pair; then
                ./receive one >/tmp/one &
                first=$!
                ./receive two >/tmp/two &
                second=$!
                wait "$first"
                wait "$second"
                cat /tmp/one /tmp/two
            else
                ./receive "$test_get" || { cat /tmp/log; exit 1; }
            fi
            mark
            echo END-MODE
        done
        kill "$pid"
        wait "$pid" || :
        if test "$srv" = media; then cat /tmp/log; fi
        echo END-PROFILE
    done
done
echo "$initial" > "$ra"
test "$(cat "$ra")" = "$initial"
echo "RA-RESTORED $initial"
