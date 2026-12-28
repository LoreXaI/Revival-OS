# SPDX-License-Identifier: GPL-3.0-or-later
# Include only inside B's existing passive edge. sys is its verified sysfs root.
# No subprocess per attribute, new transport, device I/O, lock or setter.
(
    set -eu
    : "${sys:?missing sysfs root}"
    for field in irq_coalescing_io_count irq_coalescing_usecs msi; do
        file=$sys/module/sata_mv/parameters/$field
        value=null
        status=unavailable
        if [ -f "$file" ]; then
            status=unreadable
            {
                extra=
                if IFS= read -r line; then
                    status=malformed
                    if ! IFS= read -r extra && [ -z "$extra" ]; then
                        case "${line#-}" in
                            ''|*[!0-9]*|0?*) ;;
                            *) if [ "$line" != -0 ] && [ "${#line}" -le 11 ] &&
                                  [ "$line" -ge -2147483648 ] && [ "$line" -le 2147483647 ]; then
                                   value=$line
                                   status=read
                               fi ;;
                        esac
                    fi
                fi
            } 2>/dev/null < "$file" || status=unreadable
        fi
        printf 'sata_mv %s %s %s\n' "$field" "$value" "$status"
    done
)
