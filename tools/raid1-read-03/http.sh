cat >/tmp/light.conf <<'CONF'
server.modules = ("mod_access")
server.bind = "127.0.0.1"
server.port = 8099
server.document-root = "/tmp/data"
server.max-connections = 4
mimetype.assign = ("" => "application/octet-stream")
CONF
ifconfig lo 127.0.0.1 up
/usr/sbin/lighttpd -D -f /tmp/light.conf &
pid=$!
sleep 1
kill -0 "$pid"
run_dose http 0 128 270336 128
run_dose http 3 128 270336 128
run_dose http 4 128 270336 128
kill "$pid"
wait "$pid" || :
