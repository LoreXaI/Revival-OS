ctl=/sys/module/md_mod/parameters
echo Y > "$ctl/probe08"
grep -qx Y "$ctl/probe08"
