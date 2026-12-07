# The caller supplies verified chronological samples and an exact hardware key.
# Keep the time window explicit, and never turn a gap or counter reset into an increase.
function number(value) {
    return value ~ /^(0|[1-9][0-9]*)$/ && length(value)<=12
}
function remember(id,time,value, last,delta,span) {
    if (!number(time) || time>now || !number(value)) return
    if ((id in stamp) && time<=stamp[id]) return
    if (!(id in first)) first[id]=value
    if (id in stamp) {
        last=last_value[id]
        delta=value-last
        span=time-stamp[id]
        if (delta<0 && id!=197 && id!=198 && id!=194) {
            first[id]=value
            increases[id]=0
            recent[id]=0
            last_change[id]=""
            previous_step[id]=0
            speeding[id]=0
            for (window=1;window<=4;window++) delete baseline[id,window]
        }
        if (delta!=0 && id!=194) last_change[id]=time
        if (delta>0 && id!=194) {
            if (time>=now-30*86400) increases[id]++
            if (time>=now-7*86400 && span<=7*86400) recent[id]++
            step=(span<=7*86400 ? delta/span : 0)
            speeding[id]=(previous_step[id]>0 && step>previous_step[id])
            previous_step[id]=step
        }
    }
    stamp[id]=time
    last_value[id]=value
    for (window=1;window<=3;window++) {
        boundary=now-days[window]*86400
        if (time<=boundary && time>=boundary-2*86400) baseline[id,window]=value
    }
}
function field(name, value) { return ",\"" name "\":" (value=="" ? "null" : value) }
function difference(value,basis) { return number(value) && number(basis) ? sprintf("%.0f",value-basis) : "" }
BEGIN {
    n=split("194 5 10 184 187 197 198 199", ids," ")
    days[1]=1; days[2]=7; days[3]=30
    split(metrics,new_value," ")
}
$1==identity && NF==6 {
    remember(194,$2,$3); remember(5,$2,$4); remember(197,$2,$5); remember(198,$2,$6)
}
$1==identity && NF==10 {
    for (i=1;i<=n;i++) remember(ids[i],$2,$(i+2))
}
END {
    for (i=1;i<=n;i++) {
        id=ids[i]
        value=new_value[i]
        if (!number(value)) continue
        previous=last_value[id]
        delta=difference(value,previous)
        remember(id,now,value)
        if (id==5 && recent[id]>=2) reallocate=1
        if (id==199 && number(last_change[id]) && last_change[id]>=now-7*86400 && increases[id]>0) crc=1
        if (id==187 && number(last_change[id]) && last_change[id]>=now-7*86400 && increases[id]>0) reported=1
        items=items (items=="" ? "" : ",") "{\"id\":" id field("initial",first[id]) field("last",value) field("delta",delta) \
            field("delta_24h",difference(value,baseline[id,1])) field("delta_7d",difference(value,baseline[id,2])) \
            field("delta_30d",difference(value,baseline[id,3])) field("increments",id==194 ? "" : increases[id]+0) \
            field("last_change",last_change[id]) ",\"accelerating\":" (speeding[id] ? "true" : "false") "}"
    }
    printf "%d %d %d\n",reallocate+0,crc+0,reported+0
    print "[" items "]"
}
