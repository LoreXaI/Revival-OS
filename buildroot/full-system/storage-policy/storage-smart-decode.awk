# Decode the ATA format printed by the packaged smartmontools under LC_ALL=C.
# Output a bounded summary followed by two validated JSON lines.
function number(s, max) {
    return s ~ /^[0-9]+$/ && length(s) <= 12 && s+0 <= max ? sprintf("%.0f",s+0) : "null"
}
function quoted(s) {
    s=substr(s,1,72)
    gsub(/[^ -~]/," ",s)
    # Emit JSON escapes character by character; awk gsub backslash semantics vary.
    escaped=""
    for (q=1;q<=length(s);q++) {
        char=substr(s,q,1)
        if (char=="\\" || char=="\"") escaped=escaped "\\"
        escaped=escaped char
    }
    return "\"" escaped "\""
}
function expected(id,name) {
    if (id==5) return name=="Reallocated_Sector_Ct"
    if (id==10) return name=="Spin_Retry_Count"
    if (id==184) return name=="End-to-End_Error"
    if (id==187) return name=="Reported_Uncorrect"
    if (id==194) return name=="Temperature_Celsius" || name=="Temperature_Celsius_x10"
    if (id==197) return name=="Current_Pending_Sector"
    if (id==198) return name=="Offline_Uncorrectable"
    if (id==199) return name=="UDMA_CRC_Error_Count"
    return 0
}
/^SMART overall-health self-assessment test result: PASSED[[:space:]]*$/ { if (firmware=="") firmware="passed"; else firmware="unknown" }
/^SMART overall-health self-assessment test result: FAILED[![:space:]]*$/ { if (firmware=="") firmware="failed"; else firmware="unknown" }
/^ATA Error Count: [0-9]+([[:space:]]|$)/ { errors=number($4,999999999999) }
/^No Errors Logged/ { if (errors=="") errors="0" }
function explicit_failure(line) {
    return line ~ /Completed: (unknown failure|electrical failure|servo\/seek failure|read failure|handling damage\?\?)[[:space:]]/
}
/^# *([2-9]|[1-9][0-9]+) +/ && explicit_failure($0) { previous_failure=1 }
/^# *1 +/ && !seen_test {
    seen_test=1
    line=$0
    test_result="unknown"
    if (line ~ /Completed without error/) test_result="passed"
    else if (line ~ /Fatal or unknown error/) test_result="incomplete"
    else if (explicit_failure(line)) test_result="failed"
    else if (line ~ /Self-test routine in progress/) test_result="in-progress"
    else if (line ~ /Aborted|Interrupted/) test_result="aborted"
    if (line ~ /[[:space:]][0-9][0-9]%[[:space:]]+[0-9]+[[:space:]]/) {
        tail=line
        sub(/^.*[[:space:]][0-9][0-9]%[[:space:]]+/,"",tail)
        split(tail,parts,/[[:space:]]+/)
        test_hours=number(parts[1],999999)
    }
}
NF>=10 && $1~/^[0-9]+$/ && $1>=1 && $1<=255 &&
    $2~/^[A-Za-z0-9_.+-]+$/ && $3~/^0x[0-9a-fA-F]+$/ && !seen[$1]++ && n<30 {
    id=$1+0
    name=substr($2,1,32)
    raw=$10
    for (field=11;field<=NF && length(raw)<48;field++) raw=raw " " $field
    normalized=number($4,255)
    threshold=number($6,255)
    attributes=attributes sprintf("%s{\"id\":%d,\"name\":%s,\"raw\":%s,\"normalized\":%s,\"threshold\":%s}",
        (n++ ? "," : ""),id,quoted(name),quoted(substr(raw,1,48)),normalized,threshold)
    if ($9=="FAILING_NOW" && normalized!="null" && threshold!="null" &&
        threshold>0 && normalized+0<=threshold+0) failing=1
    # Match the name after smartmontools database overrides, and reject packed
    # or composite RAW fields. Many drive-specific attribute IDs are reused.
    if (expected(id,name)) {
        value=number($10,999999999999)
        if (id==194 && value!="null") {
            if (name=="Temperature_Celsius_x10") value=int(value/10)
            if (value+0>0 && value+0<=100) values[id]=value
        } else if (NF==10) values[id]=value
    }
}
END {
    if (firmware=="passed" && failed) firmware="unknown"
    if (firmware=="failed" && !failed) firmware="unknown"
    if (firmware!="passed" && firmware!="failed") exit 1
    printf "%s %d %s %s %d\n",firmware,failing+0,(errors=="" ? "null" : errors),(test_result=="" ? "unknown" : test_result),previous_failure+0
    split("194 5 10 184 187 197 198 199", ids," ")
    for (i=1;i<=8;i++) printf "%s%s",(i==1 ? "" : " "),(ids[i] in values ? values[ids[i]] : "null")
    print ""
    print "[" attributes "]"
    if (seen_test) printf "{\"result\":\"%s\",\"lifetime_hours\":%s}\n",test_result,(test_hours=="" ? "null" : test_hours)
    else print "null"
}
