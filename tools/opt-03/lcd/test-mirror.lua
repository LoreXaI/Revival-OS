-- Exercise v2 mirror alerts without an LCD, a clock, or access to the disks.
local f = assert(io.open(arg[1], "r"))
local code = f:read("a")
f:close()
local events = "/run/revival-storage-events/"
local active = events .. "active-alert"
local seen = events .. "alert-acknowledged"
local old = events .. "lcd-alert"
local files = {}
local env = setmetatable({ register=function() end, io={open=function(name)
    if not files[name] then return end
    return {read=function(_,n) return files[name]:sub(1,n) end, close=function() end}
end}}, {__index=_G})
local info,screen = assert(load(code .. "\nreturn info, screen",arg[1],"t",env))()
local id=string.rep("e",32)
local count=0
local function check(t, label, detail, token)
    local values=table.pack(info(t))
    assert(values[7]==label and values[8]==detail and values[9]==token, count+1)
    count=count+1
end
for _,case in ipairs({{"warning","raid-bbl-unknown","Verifica copie"},
                     {"error","raid-bbl","Copia a rischio"},
                     {"error","raid-bbl-overlap","Rischio 2 copie"}}) do
    local level,key,label=table.unpack(case)
    local function record(l,bay,token) return "v2 100 "..l.." "..key.." "..bay.." "..token.."\n" end
    local valid=record(level,"-",id)
    assert(#label<=16 and label:match("^[ -~]+$"))
    files[old]="v1 100 "..level.." "..key.."\n"
    check(100)
    for _,bad in ipairs({record(level,"2",id),record(level,"-",id:sub(2)),
            record(level=="error" and "warning" or "error","-",id), valid.."x"}) do
        files[active]=bad
        check(100)
    end
    files[active]=valid
    check(99)
    check(430,label,"Due tasti: OK",id)
    if level=="warning" then check(431) else check(431,label,"Due tasti: OK",id) end
    files[seen]=id.."\n"
    check(110,label,"Gia visto")
    files[active]=record(level,"-",string.rep("c",32))
    check(110,label,"Due tasti: OK",string.rep("c",32))
    files["/run/revival-thermal/state"]="stage sensor=high mC=80123 level=full uptime_s=110\n"
    check(110,"Temperatura alta")
    assert(screen(110,"checking","ready\n",nil,nil,nil,nil,nil,nil,label)=="Verifica stato")
    assert(screen(110,nil,"stopping\n",nil,nil,nil,nil,nil,nil,label)=="Arresto Revival")
    files["/run/revival-thermal/state"],files[seen],files[active]=nil,nil,nil
    check(111)
end
print("PASS mirror alerts",count,"and shutdown priority")
