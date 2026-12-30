cat >/tmp/light.conf <<'CONF'
server.modules = ("mod_access")
server.bind = "127.0.0.1"
server.port = 8099
server.document-root = "/tmp/data"
server.max-connections = 4
mimetype.assign = ("" => "application/octet-stream")
CONF
for v in @LIGHT@;do
    echo "LIGHT $v"
    /mnt/light.$v -D -f /tmp/light.conf &
    pid=$!
    sleep 1
    kill -0 "$pid"
    for m in cold hot slow early again;do
        case "$m" in cold|early) sync;echo 3 >/proc/sys/vm/drop_caches;; esac
        mark
        ./httpget "$m"
        mark
    done
    kill "$pid"
    wait "$pid" || :
done
