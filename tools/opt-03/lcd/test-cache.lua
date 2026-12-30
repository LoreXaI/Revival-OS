-- Compare the nine values returned by the two actual info() implementations.
-- Files are deterministic strings. No bootstrap, serial access or command hooks.
local bytes={}
local function version(path)
    local f=assert(io.open(path,"r"))
    local code=f:read('a')
    f:close()
    local env=setmetatable({register=function() end, io={open=function(name)
        if bytes[name]==nil then return end
        return {read=function(_,n) return bytes[name]:sub(1,n) end,close=function() end}
    end}}, {__index=_G})
    return assert(load(code .. "\nreturn info",path,'t',env))()
end
local ref=version('../a125-monitor.lua')
local trial=version('a125-events.lua')
local key='/run/revival-storage-health/status.json'
local temp='/run/revival-thermal/state'
local fan='/run/revival-thermal/chassis'
local notice='/run/revival-storage-events/active-alert'
local count=0
local function equal(t)
    local a,b=table.pack(ref(t)),table.pack(trial(t))
    assert(a.n==9 and b.n==9)
    for i=1,9 do assert(a[i]==b[i],('trial %d field %d'):format(count+1,i)) end
    count=count+1
    return b
end
local function sample(raid,state)
    return ('{"schema":1,"uptime_seconds":100,"raid":{"state":"%s"},"disks":[{"name":"sda","power_state":"standby","last_smart_state":"%s"}]}'):format(raid,state)
end
local cases={'', 'short', sample('healthy','healthy'), sample('busy','healthy'),
    sample('degraded','warning'), sample('healthy','failed'), sample('healthy','warning'),
    sample('healthy','healthy')..string.rep(' ',24576)}
for _,disk in ipairs(cases) do
    bytes[key]=disk
    for _,sensor in ipairs({'high','ok','missing'}) do
        bytes[temp]='stage sensor='..sensor..' mC=45123 level=medium uptime_s=100\n'
        for _,status in ipairs({'fault','ok','broken'}) do
            bytes[fan]='sample fan_last='..status..' uptime_s=100\n'
            for _,level in ipairs({'error','warning','info','other'}) do
                bytes[notice]='v2 100 '..level..' disk-degrading 2 '..string.rep('a',32)..'\n'
                equal(nil)
                for _,t in ipairs({99,100,100,114,115,116,430,431,99,100}) do equal(t) end
            end
        end
    end
end
bytes[notice],bytes[temp],bytes[fan]=nil,nil,nil
bytes[key]=sample('healthy','warning')
assert(equal(430)[7]=='Allarme SMART')
assert(equal(431)[7]==nil)
bytes[key]=sample('healthy','healthy')
bytes[fan]='stage fan_last=fault uptime_s=100\n'
assert(equal(115)[7]=='Errore ventola')
assert(equal(116)[7]==nil)
bytes[fan]=nil
bytes[temp]='stage sensor=high mC=80123 level=full uptime_s=100\n'
assert(equal(115)[7]=='Temperatura alta')
assert(equal(116)[7]==nil)
print('PASS cache comparisons',count,'fields',count*9)
