-- Dedicated A125 transport. The TS-41x Qcontrol profile supplies the
-- lcd_button(state, down, up) event convention.
register("a125", "monitor-only", "/dev/ttyS0")

local function sample(path, limit)
    local file = io.open(path, "r")
    if not file then return "" end
    local data = file:read(limit + 1) or ""
    file:close()
    return #data <= limit and data or ""
end

local function query(command, limit)
    local pipe = io.popen(command, "r")
    if not pipe then return "" end
    local data = pipe:read(limit + 1) or ""
    pipe:close()
    return #data <= limit and data or ""
end

local panel = "/run/revival-lcd/"
local power = "/run/revival-orderly-power/"
local boot = sample("/proc/sys/kernel/random/boot_id", 64):match("^([0-9a-f%-]+)\n$")
local page, last_top, last_bottom, last_phase = 1, nil, nil, nil
local phase_drawn, normal_mode
local cached_ip, next_probe = "", 0
local backlight_timeout = 300
local timeouts = {["0"]=0, ["30"]=30, ["60"]=60, ["120"]=120, ["300"]=300, ["600"]=600, ["900"]=900}
local idle_since, sleeping = nil, false
local shown_alert_id

local banners = {
    checking = {"Verifica stato", "Attendere..."},
    quiescing = {"Arresto Revival", "Attendere..."},
    ["stopping-services"] = {"Arresto servizi", "Attendere..."},
    ["unmounting-volumes"] = {"Smontaggio dati", "Attendere..."},
    ["volumes-unmounted"] = {"Volumi smontati", "Verifica finale"},
    ["safe-poweroff"] = {"Fine arresto", "Spegnere il NAS"},
    rebooting = {"Riavvio", "Attendere..."},
    error = {"Errore arresto", "Non spegnere"},
}

local function power_phase()
    local report = sample(power .. "status", 256)
    local phase, mode, generation = report:match(
        "^REVIVAL_POWER phase=([%w%-]+) step=[%w%-]+ mode=([a-z]+) boot=([0-9a-f%-]+)\n$")
    if not boot or generation ~= boot or not banners[phase] or
        (mode ~= "prepare" and mode ~= "reboot") then
        return nil
    end
    if phase == "safe-poweroff" or phase == "rebooting" then
        local expected_mode = phase == "safe-poweroff" and "prepare" or "reboot"
        if mode ~= expected_mode or sample(power .. "safe-poweroff", 64) ~= boot .. "\n" or
            query("/usr/sbin/revival-orderly-power status 2>/dev/null", 256) ~= report then
            return "error"
        end
    end
    return phase
end

local function age(now, stamp, seconds)
    return now and stamp and now >= stamp and now - stamp <= seconds
end

local storage_alert_labels = {
    ["raid-degraded"] = "RAID degradato",
    ["raid-failed"] = "Errore RAID",
    ["sata-errors"] = "Errori SATA",
    ["scsi-timeouts"] = "Timeout SCSI",
    ["ext4-errors"] = "Errori ext4",
    ["space-low"] = "Spazio ridotto",
    ["smart-warning"] = "Allarme SMART",
    ["smart-failed"] = "Errore SMART",
    ["smart-failure"] = "Errore SMART",
    ["disk-degrading"] = "Disco in degrado",
    ["raid-rebuild"] = "RAID ricostruz.",
    ["volume-full"] = "Volume pieno",
    ["filesystem-unavailable"] = "Dati indispon.",
    ["heat"] = "Temperatura alta",
    ["fan-fault"] = "Errore ventola",
    ["protective-shutdown"] = "Arresto protetto",
}
-- Only v2 carries the current mirror alert and its acknowledgement ID.
-- Never replay a cleared mirror alert via the v1 history cache.
local mirror_alerts = {
    ["raid-bbl"] = {"error", "Copia a rischio"},
    ["raid-bbl-overlap"] = {"error", "Rischio 2 copie"},
    ["raid-bbl-unknown"] = {"warning", "Verifica copie"},
}
local alert_probe, alert_stamp, alert_label
local event_dir = "/run/revival-storage-events/"

local function active_alert(now)
    if not now then return end
    local raw = sample(event_dir .. "active-alert", 100)
    local stamp, level, code, bay, id = raw:match("^v2 (%d+) ([a-z]+) ([a-z0-9%-]+) ([1-4%-]) ([0-9a-f]+)\n$")
    if not stamp or #stamp > 12 or (#stamp > 1 and stamp:sub(1, 1) == "0") or #id ~= 32 or
        not age(now, tonumber(stamp), level == "error" and now or 330) then return end
    local mirror = mirror_alerts[code]
    if mirror and (level ~= mirror[1] or bay ~= "-") then return end
    local label = mirror and mirror[2] or storage_alert_labels[code]
    if not label then return end
    if level == "info" then return nil, nil, nil, code end
    if level ~= "warning" and level ~= "error" then return end
    local remembered = sample(event_dir .. "alert-acknowledged", 1056)
    local acknowledged = ("\n" .. remembered):find("\n" .. id .. "\n", 1, true) ~= nil
    local detail = bay == "-" and (acknowledged and "Gia visto" or "Due tasti: OK")
        or ("Baia " .. bay .. (acknowledged and " - visto" or " OK: 1+2"))
    return label, detail, not acknowledged and id or nil, code
end

local function previous_alert(now)
    if not now then return nil end
    if not alert_probe or now < alert_probe or now - alert_probe >= 5 then
        local raw = sample(event_dir .. "lcd-alert", 96)
        local stamp, level, code = raw:match("^v1 (%d+) ([a-z]+) ([a-z0-9%-]+)\n$")
        alert_probe, alert_stamp = now, tonumber(stamp)
        alert_label = (level == "warning" or level == "error") and storage_alert_labels[code] or nil
    end
    if age(now, alert_stamp, 120) then return alert_label end
end

-- Cache parsed fields only, keyed by complete bytes. Every refresh samples
-- each source again and evaluates age, alert priority and UI state afresh.
local health, therm, pic = {}, {}, {}

local function storage(now)
    local raw = sample("/run/revival-storage-health/status.json", 24576)
    if raw ~= health.raw then
        local stamp, raid = raw:match('^{"schema":1,"uptime_seconds":(%d+),"raid":{"state":"([a-z]+)"')
        health = {raw=raw, stamp=tonumber(stamp), raid=raid}
    end
    if not age(now, health.stamp, 330) then return nil, 0, 0, 0, nil end
    if not health.disks then
        local standby, known, disks, disk_alarm = 0, 0, 0, nil
        for disk in raw:gmatch('{"name":"[a-z0-9]+".-}') do
            disks = disks + 1
            local power = disk:match('"power_state":"([a-z%-]+)"')
            local smart = disk:match('"last_smart_state":"([a-z%-]+)"')
            if power == "standby" or power == "spinning" then known = known + 1 end
            if power == "standby" then standby = standby + 1 end
            if smart == "failed" then disk_alarm = "Errore SMART"
            elseif smart == "warning" and not disk_alarm then disk_alarm = "Allarme SMART" end
        end
        health.standby, health.known = standby, known
        health.disks, health.disk_alarm = disks, disk_alarm
    end
    return health.raid, health.standby, health.known, health.disks, health.disk_alarm
end

local function info(now)
    -- Consume existing RAM telemetry. Reading the panel never polls a drive.
    local raid, standby, known, disks, disk_alarm = storage(now)
    local thermal = sample("/run/revival-thermal/state", 256)
    if thermal ~= therm.raw then
        local sensor, mC, thermal_time = thermal:match(" sensor=([a-z]+) mC=([%d%-]+) .-uptime_s=(%d+)\n$")
        local level = thermal:match(" level=([a-z]+) ")
        if not level and thermal:match(" full%-write=submitted ") then level = "full" end
        therm = {raw=thermal, sensor=sensor, temp=tonumber(mC), stamp=tonumber(thermal_time), fan=level}
    end
    local sensor = therm.sensor
    local thermal_fresh = age(now, therm.stamp, 15)
    local temp = thermal_fresh and sensor == "ok" and therm.temp or nil
    local fan = temp and therm.fan or nil
    local chassis = sample("/run/revival-thermal/chassis", 256)
    if chassis ~= pic.raw then
        local fan_time = chassis:match("uptime_s=(%d+)\n$")
        pic = {raw=chassis, stamp=tonumber(fan_time), fault=chassis:match(" fan_last=fault ") ~= nil}
    end
    local fan_fault = age(now, pic.stamp, 15) and pic.fault

    local alarm, detail, id, code = active_alert(now)
    if not alarm and code == "raid-rebuild" and (raid == "busy" or raid == "healthy") then raid = "rebuild" end
    local local_alarm
    if fan_fault then
        if code ~= "fan-fault" and code ~= "protective-shutdown" then local_alarm = "Errore ventola" end
    elseif thermal_fresh and sensor == "high" then
        if code ~= "heat" and code ~= "protective-shutdown" then local_alarm = "Temperatura alta" end
    elseif thermal_fresh and sensor ~= "ok" then local_alarm = "Sensore termico" end
    if local_alarm then alarm, detail, id = local_alarm, nil, nil
    elseif not alarm then
        if raid == "degraded" then alarm = "RAID degradato"
        elseif disk_alarm then alarm = disk_alarm
        else
            alarm = previous_alert(now)
            if not alarm and (raid == "unavailable" or raid == "unmanaged") then alarm = "RAID da verific." end
        end
    end
    return temp, fan, raid, standby, known, disks, alarm, detail, id
end

local function ip_address(now)
    if now and now >= next_probe then
        local output = query("/bin/busybox ip -4 -o addr show 2>/dev/null", 4096)
        local eth0 = output:match("%d+:%s+eth0%s+inet%s+([%d.]+)/%d+")
        local eth1 = output:match("%d+:%s+eth1%s+inet%s+([%d.]+)/%d+")
        local device, active = sample("/run/interface", 64):match("^(eth[01]) ([%d.]+) [%a%-]+\n$")
        local selected
        for interface, address in output:gmatch("%d+:%s+(eth[01])%s+inet%s+([%d.]+)/%d+") do
            if interface == device and address == active then selected = address end
        end
        cached_ip, next_probe = selected or eth0 or eth1 or "", now + 5
    end
    return cached_ip ~= "" and cached_ip or "IP non assegnato"
end

local function screen(now, phase, stage, temp, fan, raid, standby, known, disks, alarm, detail)
    if phase then return banners[phase][1], banners[phase][2] end
    if stage == "stopping\n" then return "Arresto Revival", "Attendere..." end
    if stage ~= "ready\n" then return "Avvio Revival", "Attendere..." end
    if alarm then return alarm, detail or ip_address(now) end
    if page == 1 then
        local idle = raid == "healthy" and disks == 2 and standby == 2
        return idle and "Dischi standby" or "Revival pronto", ip_address(now)
    elseif page == 2 then
        return temp and string.format("SoC %d.%d C", temp // 1000, temp // 100 % 10) or "SoC sconosciuto",
            fan and "Ventola " .. fan or "Ventola n.d."
    elseif page == 3 then
        local raid_labels = {
            healthy = "RAID integro", busy = "RAID in verifica", rebuild = "RAID ricostruz.",
            absent = "RAID assente",
            degraded = "RAID degradato", unavailable = "RAID incerto", unmanaged = "RAID non gestito",
        }
        local status = "Dischi n.d."
        if disks > 0 and known == disks then
            status = string.format("Standby %d/%d", standby, disks)
        elseif disks > 0 and known == 0 then
            status = "Standby ignoto"
        elseif disks > 0 then
            status = string.format("Standby %d ND %d", standby, disks - known)
        end
        return raid_labels[raid] or "RAID sconosciuto", status
    end
    local release = sample("/etc/revival/release", 64):match("^([%w.%-]+)\n$") or "Revival OS"
    local uptime = now and string.format("Su %dg %dh %dm", now // 86400, now // 3600 % 24, now // 60 % 60)
    return release, uptime or "Uptime n.d."
end

function lcd_button(state, down, _up)
    if shown_alert_id and state == 3 and down ~= 0 then
        os.execute("/bin/busybox timeout -k 1 4 /usr/sbin/revivalctl storage acknowledge " ..
            shown_alert_id .. " >/dev/null 2>&1")
        return
    end
    if not normal_mode or down == 0 then return end
    idle_since = nil
    if sleeping then return end
    if state == 3 then
        page = 1
    elseif down == 1 and state == 1 then
        page = page % 4 + 1
    elseif down == 2 and state == 2 then
        page = (page + 2) % 4 + 1
    end
end

function lcd_refresh()
    local phase = power_phase()
    local stage = sample(panel .. "stage", 16)
    local now = tonumber(sample("/proc/uptime", 64):match("^(%d+)%.%d+ "))
    local ready = not phase and stage == "ready\n"
    local timeout = timeouts[sample(panel .. "backlight-timeout", 4):match("^(%d+)\n$")] or 300
    if timeout ~= backlight_timeout then
        backlight_timeout = timeout
        idle_since = nil
    end
    local temp, fan, raid, standby, known, disks, alarm, detail, id
    if ready then temp, fan, raid, standby, known, disks, alarm, detail, id = info(now) end
    shown_alert_id = id
    normal_mode = ready and not alarm

    if not normal_mode or not now then
        idle_since = nil
    elseif not idle_since or now < idle_since then
        idle_since = now
    end
    if backlight_timeout > 0 and idle_since and now - idle_since >= backlight_timeout then
        if not sleeping then piccmd("lcd-backlight", "off") end
        sleeping = true
        return
    end

    local top, bottom = screen(now, phase, stage, temp, fan, raid, standby, known, disks, alarm, detail)
    top, bottom = top:sub(1, 16), bottom:sub(1, 16)
    if top ~= last_top or bottom ~= last_bottom or phase ~= last_phase then
        last_top, last_bottom, last_phase, phase_drawn = top, bottom, phase, phase
        os.remove(panel .. "ack")
        piccmd("lcd-panel", top, bottom)
    end
    if sleeping then
        piccmd("lcd-backlight", "on")
        sleeping = false
    end
end

function lcd_drawn()
    if not phase_drawn or not boot then return end
    local temp = panel .. "ack.new"
    local file = io.open(temp, "w")
    if not file then return end
    local written = file:write(boot, " ", phase_drawn, "\n")
    local closed = file:close()
    if written and closed then os.rename(temp, panel .. "ack") end
    os.remove(temp)
end
