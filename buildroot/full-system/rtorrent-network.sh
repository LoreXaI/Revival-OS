# Read only kernel sockets of the managed client. The supervisor supplies
# managed_running, client_owns_socket, and the private control socket path.
torrent_tcp_endpoints() {
    local owner=$1
    set -- /proc/net/tcp
    if [ -r /proc/net/tcp6 ]; then set -- "$@" /proc/net/tcp6; fi
    awk -v owner="$owner" '
        function hex(s, n, i) {
            n=0
            for(i=1; i<=length(s); i++) n=n*16+index("0123456789ABCDEF", substr(s,i,1))-1
            return n
        }
        function address(s, result, i, part) {
            # The ARM build can expose the same IPv4 bind in tcp or tcp6.
            if (length(s)==32 && substr(s,1,24)=="0000000000000000FFFF0000") s=substr(s,25)
            if (length(s)==8)
                return hex(substr(s,7,2)) "." hex(substr(s,5,2)) "." hex(substr(s,3,2)) "." hex(substr(s,1,2))
            for (i=1; i<=32; i+=8) {
                part=substr(s,i+6,2) substr(s,i+4,2) ":" substr(s,i+2,2) substr(s,i,2)
                result=result (i==1 ? "" : ":") part
            }
            return tolower(result)
        }
        FNR>1 && $4=="0A" && $8==owner && $10~/^[1-9][0-9]*$/ {
            split($2, local, ":")
            if ((length(local[1])!=8 && length(local[1])!=32) ||
                local[1] !~ /^[0-9A-F]+$/ ||
                local[2] !~ /^[0-9A-F][0-9A-F][0-9A-F][0-9A-F]$/ ||
                ++count>128) exit 1
            print address(local[1]), hex(local[2]), $10
        }
    ' "$@"
}

torrent_scgi_inode() {
    awk -v path="$control/scgi.sock" '
        NF==8 && $4=="00010000" && $5=="0001" && $6=="01" &&
        $7~/^[1-9][0-9]*$/ && $8==path {
            if (++count>1) exit 1
            print $7
        }
    ' /proc/net/unix
}

torrent_network_status() (
    running=null tcp=null dht_state=unknown dht_ip=null udp_port=null
    scgi_state=unknown scgi_path=null
    if managed_running; then
        running=true
        identity="$client $client_generation"
        if owner=$(id -u revival) && [ "$owner" -gt 0 ] && endpoints=$(torrent_tcp_endpoints "$owner"); then
            tcp=$(
                count=0 separator=
                printf '['
                while read -r address port inode; do
                    if client_owns_socket "$inode"; then
                        count=$((count+1))
                        [ "$count" -le 16 ] || exit 1
                        printf '%s{"address":"%s","port":%s}' "$separator" "$address" "$port"
                        separator=,
                    fi
                done <<EOF_TCP
$endpoints
EOF_TCP
                printf ']'
            ) || tcp=null
        fi

        if [ -z "$dht_address$dht_port" ]; then
            dht_state=disabled
        else
            . /usr/lib/revival/config-data-policy.sh
            if policy_uint "$dht_port" 65535 && [ "$dht_port" -ge 1024 ] &&
                inodes=$(policy_torrent_socket_inodes "$dht_address" "$dht_port" "$dht_port" udp yes); then
                dht_state=unavailable
                for inode in $inodes; do
                    if client_owns_socket "$inode"; then
                        dht_state=listening dht_ip="\"$dht_address\"" udp_port=$dht_port
                        break
                    fi
                done
            fi
        fi

        if inode=$(torrent_scgi_inode); then
            scgi_state=unavailable
            if [ -S "$control/scgi.sock" ] && [ ! -L "$control/scgi.sock" ] &&
                client_owns_socket "$inode"; then
                scgi_state=local-socket scgi_path="\"$control/scgi.sock\""
            fi
        fi
        if ! managed_running || [ "$identity" != "$client $client_generation" ]; then
            running=null tcp=null dht_state=unknown dht_ip=null udp_port=null
            scgi_state=unknown scgi_path=null
        fi
    elif [ ! -e "$record" ] && [ ! -L "$record" ]; then
        running=false tcp=[] dht_state=unavailable scgi_state=unavailable
    fi
    printf '{"schema":1,"running":%s,"peer_tcp":%s,"dht":{"state":"%s","address":%s,"port":%s,"nodes":null},' \
        "$running" "$tcp" "$dht_state" "$dht_ip" "$udp_port"
    printf '"scgi":{"state":"%s","path":%s},"wan":{"tcp":"not-verified","udp":"not-verified","forward":"unknown"}}\n' \
        "$scgi_state" "$scgi_path"
)
