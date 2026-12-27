#!/usr/bin/env python3
"""Exercise generated assets on loopback with synthetic API replies. Run from ui/phase4."""

import sys, runpy, threading, json
from pathlib import Path
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path.cwd()))
b = runpy.run_path("test-storage-bays.py")
Fixture = b["Fixture"]
F = runpy.run_path("test-files.py")["Fixture"]
from urllib.parse import urlsplit, parse_qs

S = runpy.run_path("test-share-permissions.py")["Fixture"]
domains = dict(
    system=Fixture.system_settings,
    lcd=Fixture.lcd_settings,
    thermal=Fixture.thermal_settings,
    samba=Fixture.state,
    rtorrent=Fixture.torrent_state,
    media=Fixture.media_settings,
)
for key, path in {
    "nfs": "buildroot/full-system/config/domains/nfs.json",
    "energy": "buildroot/full-system/config/domains/energy.json",
    "maintenance": "buildroot/full-system/storage-policy/maintenance.json",
    "storage-protection": "buildroot/full-system/storage-protection/protection-domain.json",
    "remote": "buildroot/full-system/remote-access/remote.json",
    "amule": "apps/amule/domain.json",
}.items():
    domain = json.loads((Path("../../") / path).read_text())
    values = {
        f["key"]: f.get(
            "legacy_default",
            (
                f.get("options")
                or [
                    False
                    if f["type"] == "boolean"
                    else f.get("min", 0)
                    if f["type"] == "integer"
                    else ""
                ]
            )[0],
        )
        for f in domain["fields"]
    }
    domains[key] = dict(
        domain, domain=key, revision="a" * 64, values=values, effective=values
    )
replies = {}


class Demo(Fixture):
    def write(self, status, value, media_type="application/json"):
        if self.path.startswith("/api/"):
            replies[self.path] = [status, value]
        return super().write(status, value, media_type)

    def reply(self, body, status=200, mime="application/json"):
        replies[self.path] = [status, body]
        return F.reply(self, body, status, mime)

    folders = F.folders
    reads = []
    revoked = False

    amule_visible = True
    media_destinations = []

    def do_GET(self):
        if self.path.startswith("/api/config"):
            name = parse_qs(urlsplit(self.path).query).get("domain", [None])[0]
            return self.write(
                200,
                domains.get(
                    name,
                    dict(
                        domains=[
                            dict(domain=k, title=v["title"]) for k, v in domains.items()
                        ]
                    ),
                ),
            )
        if self.path.startswith("/api/share-permissions"):
            return self.write(200, S.config)
        if self.path.startswith("/api/files"):
            return F.do_GET(self)
        return super().do_GET()

    def log_message(self, *a):
        pass


Fixture.public = Path(sys.argv[1])
b["install_inventory"](
    [
        dict(
            b["disk"](i, "md0"),
            sata_port=i,
            capacity_bytes=2000000000000,
            model="WDC WD20EARX",
        )
        for i in [1, 2]
    ],
    [{"name": "md0", "level": "raid1", "state": "clean", "missing": 0}],
    [{"number": i, "state": "empty"} for i in [3, 4]],
)
Fixture.media_state.update(
    installed=True,
    enabled=True,
    running=True,
    version="1.0.0",
    reason="running",
    port=8200,
    directories=["/volume/Video", "/volume/Musica"],
    indexed={"video": 36, "audio": 79, "photos": 14},
    index_state="idle",
    last_index=1731731217,
    active_streams=None,
    rss_kib=8192,
)
Fixture.sftp_data = dict(
    supported=True,
    revision="4" * 64,
    enabled=False,
    active=False,
    available=True,
    port=2223,
    address="192.168.1.12",
    authentication="password",
    accounts=[dict(uid=3000, name="lore", locked=False, enabled=True)],
    groups=[dict(gid=3105, name="famiglia", members=["lore"])],
    shares=[],
)
Fixture.telemetry_override.update(release="1.91 · simulazione")
sample = Fixture.telemetry_override
a = sample["storage_protection"]["arrays"][0]
a.update(availability="read-write", tolerance_remaining=1, smart_failed_members=0)
sample["storage_protection"].update(
    volumes=[
        dict(
            mountpoint="/srv/revival/data",
            device="md0",
            availability="read-write",
            used_percent=25,
            services=["smb", "nfs", "rtorrent", "media"],
        )
    ]
)
data = sample["storage_health"]["disks"]
Fixture.layout.update(
    disks=[
        dict(
            Fixture.storage_disk,
            id=key * 64,
            device="/dev/" + row["name"],
            port=row["ata_port"],
            bay=row["bay"],
            sata_port=row["sata_port"],
            smart_identity=row["identity"],
            model=row["model"],
            size_bytes=row["capacity_bytes"],
            protection="mounted",
            partitions=[
                dict(number=3, size_bytes=1999000000000, start_bytes=1000000000)
            ],
        )
        for key, row in zip("ab", data)
    ],
    arrays=[
        dict(
            a,
            uuid="9" * 32,
            device="/dev/md0",
            degraded=0,
            members=[dict(device="/dev/sd" + n + "3", state="in_sync") for n in "bc"],
        )
    ],
    managed=dict(array_uuid="9" * 32, state="mounted", access="read-write"),
)
for opt in Fixture.layout["choices"]:
    opt.update(reason="existing_data_policy")
server = ThreadingHTTPServer(("127.0.0.1", 0), Demo)
threading.Thread(target=server.serve_forever, daemon=True).start()
from urllib.request import urlopen
from urllib.parse import urlencode
from collections import Counter
import os
from shutil import which

origin = "http://127.0.0.1:%s" % server.server_port
out = Path(sys.argv[2])
out.mkdir(exist_ok=True)
with sync_playwright() as pw:
    br = pw.chromium.launch(
        executable_path=os.environ.get("CHROMIUM")
        or which("chromium")
        or str(
            next(
                Path.home().glob(
                    ".cache/ms-playwright/chromium-*/chrome-linux64/chrome"
                )
            )
        )
    )
    p = br.new_page(viewport=dict(width=1440, height=960))
    errors = []
    calls = []

    def capture(response):
        url = urlsplit(response.url)
        if url.path.startswith("/api/"):
            calls.append(url.path)

    p.on("response", capture)
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.set_default_timeout(5000)
    p.add_init_script(
        "sessionStorage.setItem('revival.native-session','admin:admin');localStorage.setItem('revival-theme','dark')"
    )
    p.goto(origin + "/#overview")
    p.wait_for_selector("#connection-state[data-state=online]")
    p.wait_for_timeout(150)
    resources = p.evaluate(
        'performance.getEntriesByType("resource").map(t=>new URL(t.name).pathname.slice(1))'
    )
    resources = ["index.html"] + [
        r for r in resources if (Fixture.public / r).is_file()
    ]
    summary = dict(
        browser=br.version,
        initial={r: (Fixture.public / r).stat().st_size for r in resources},
        initial_api=dict(Counter(calls)),
        static_total=sum(
            f.stat().st_size for f in Fixture.public.iterdir() if f.is_file()
        ),
    )
    summary["initial_bytes"] = sum(summary["initial"].values())
    assert summary["initial_bytes"] <= 204800 and len(resources) <= 7
    print(summary, flush=True)
    if not p.locator("#finder").count():
        (out / "results.json").write_text(json.dumps(summary, indent=2))
        p.screenshot(path=out / "overview1440.png")
        br.close()
        sys.exit()
    for i in range(3):
        p.click("#telemetry-refresh:not([aria-disabled=true])")
        p.wait_for_timeout(120)
    p.wait_for_selector("#summary-line:visible")
    count = len(calls)
    p.keyboard.press("Control+k")
    p.locator("#finder input").fill("smart")
    assert p.locator("#finder a").first.get_attribute("href") == "#storage/disks"
    p.keyboard.press("Escape")
    assert len(calls) == count
    p.click("#chassis a:first-of-type")
    p.wait_for_selector(".smart-disk[data-selected]")
    assert p.evaluate("location.hash") == "#storage/disks/bay/1"
    p.click("[aria-controls=nav-storage]")
    p.click('#nav-storage a[href="#storage"]')
    p.wait_for_selector(".bay-volumes button")
    p.click(".bay-volumes button")
    p.wait_for_selector('#bay-detail a[href="#files"]')
    assert "SMB" in p.inner_text("#bay-detail")
    p.click('#bay-detail a[href="#files"]')
    p.wait_for_selector("#files:visible")
    p.click(".bar .brand")
    p.wait_for_selector("#overview:visible")
    assert p.evaluate("""() => {
   const d={stable:true,bay:1,sata:2}, grid=rows=>resourceSlots(rows,[]).slots;
   return grid([d,d])[0].state==="unknown" && resourceSlots([d],[{number:1,state:'empty'}]).slots[0].state==='unknown'
    && !resourceSlots([{...d,bay:null},{...d,bay:null}],[]).byPort
    && !observedStorage({uptime_seconds:999,storage_health:{schema:1,uptime_seconds:50,disks:[d]}}).observed.length;
 }""")
    # Native health only publishes ata_port. The controller supplies SATA numbers.
    original = sample["storage_health"]
    for row in Fixture.layout["disks"]:
        row.pop("bay", None)
    sample["storage_health"] = dict(
        original,
        bays=[],
        disks=[
            {
                key: value
                for key, value in disk.items()
                if key not in ("bay", "sata_port")
            }
            for disk in data
        ],
    )
    p.reload()
    p.wait_for_selector("#chassis-lcd")
    assert p.inner_text("#door-info").startswith("sdb")
    assert p.locator("#chassis a").first.get_attribute("href") == "#storage"
    before = calls.count("/api/storage-layout")
    p.click("#chassis a:first-of-type")
    p.wait_for_selector(".bay-tower[aria-pressed=true]")
    p.wait_for_function(
        "document.querySelector('.bay-tower').textContent.includes('SATA')"
    )
    assert calls.count("/api/storage-layout") == before + 1
    # Actual reducer output, including reversed MD roles. Never activate hardware.
    sys.path.insert(0, str(Path("../../tools/dashboard-191/sata02").resolve()))
    import led, test_led
    receipt = led.review(test_led.fixture())
    assert not p.get_by_role("button", name="Identifica disco").count()
    p.click("#storage-technical-toggle")
    count = len(calls)
    p.get_by_role("button", name="Verifica baie").click()
    dialog = p.locator("dialog.identify")
    def select_report(report):
        dialog.locator("input").set_input_files(dict(
            name="esito.json",mimeType="application/json",buffer=json.dumps(report).encode()))
    select_report(dict(receipt, identities={"1":"f"*64,"2":"2"*64}))
    p.wait_for_function("document.querySelector('.identify-status').textContent.includes('non valido')")
    for invalid in [dict(receipt,port_to_green={1:1,2:1}),
                    dict(receipt,pulses_cs=[[0,1],[9,20],[30,40]])]:
        dialog.locator(".identify-status").evaluate("n=>n.textContent=''")
        select_report(invalid)
        p.wait_for_function("document.querySelector('.identify-status').textContent.includes('non valido')")
    select_report(dict(receipt,port_to_green={1:4,2:3},nominal_order=False))
    dialog.locator(".identify-status").filter(has_text="LED verde 4").wait_for()
    p.keyboard.press("Escape")
    p.get_by_role("button", name="Verifica baie").click()
    select_report(receipt)
    dialog.get_by_text("Riproduci sul frontale").click()
    p.wait_for_selector('.identify rect[fill="#59ff96"]')
    dialog.screenshot(path=out/"identify.png")
    p.wait_for_function("document.querySelector('#guide-chassis-lcd').textContent.includes('SATA 2')")
    p.wait_for_function("document.querySelector('#guide-chassis-lcd').textContent==='FINE REPLAY'")
    assert not dialog.locator('rect[fill="#59ff96"]').count()
    p.keyboard.press("Escape")
    assert not dialog.count()
    p.get_by_role("button",name="Verifica baie").click()
    dialog.get_by_text("LED rossi",exact=True).click()
    p.set_viewport_size(dict(width=320,height=844))
    assert dialog.evaluate("d=>d.scrollWidth<=d.clientWidth")
    dialog.screenshot(path=out/"empty.png")
    dialog.get_by_text("Annota osservazioni").click()
    for i in [3,4,1,2]:
        dialog.get_by_text("Vano "+str(i)).click()
    assert dialog.locator("li").count()==4
    p.keyboard.press("Escape")
    p.set_viewport_size(dict(width=1440,height=960))
    assert len(calls)==count
    summary["identification"] = dict(physical=False, extra_calls=0, red_notes=4, wrong_disk_rejected=True)
    p.click(".bar .brand")
    p.wait_for_selector("#chassis a[data-smart-id]")
    p.click("#chassis a:nth-of-type(2)")
    p.wait_for_function(
        "document.activeElement.closest('.smart-disk')?.dataset.key === '2'.repeat(64)"
    )
    assert calls.count("/api/storage-layout") == before + 1
    # Exercise the existing consumers without requesting a second inventory.
    count = len(calls)
    assert p.evaluate("""() => {
      const api = window.revivalDashboard, obs = observedStorage(latestSample);
      const old = storageResources.inventory, [disk] = obs.observed;
      const port = () => api.knownSataPort(disk.identity,disk.ata_port);
      if (obs !== observedStorage(latestSample) || !obs.at || obs.generation !== 7 ||
          obs.evaluated !== 415036 || !old.data.revision || port() !== 1) return false;
      const changed = structuredClone(latestSample);
      changed.storage_health.disks[0].identity = 'a'.repeat(64);
      display(changed);
      if (port() !== null || api.knownOtherDisks()) return false;
      display(obs.sample);
      if (port() !== null) return false;
      api.rememberRecoveryInventory(old.data);
      if (port() !== 1) return false;
      display({...obs.sample,uptime_seconds:1});
      return !storageResources.inventory && !port() && !observedStorage(latestSample).fresh;
    }""")
    assert len(calls) == count
    summary["local_resources"] = dict(layout_requests=1, extra_requests=0,
                                      replacement=True, uptime_reset=True)
    sample["storage_health"] = original
    for i, row in enumerate(Fixture.layout["disks"], 1):
        row["bay"] = i
    p.click("#telemetry-refresh:not([aria-disabled=true])")
    p.wait_for_selector(".smart-disk[data-bay]")
    summary["routes"] = {}
    for route in p.evaluate("Array.from(routes.keys())"):
        p.evaluate("r=>location.hash=r", route)
        p.wait_for_function("r=>currentRoute?.hash===r", arg=route)
        p.wait_for_timeout(220)
        assert p.locator("#observer>.view:visible").count() == 1
        assert p.locator("#view-nav [aria-current]").count() == 1
        summary["routes"][route] = p.title().split(" · ")[0]
        print(route, flush=True)
        for width in [1440, 390, 320]:
            p.set_viewport_size(dict(width=width, height=960 if width == 1440 else 844))
            p.wait_for_timeout(60)
            if p.evaluate("document.documentElement.scrollWidth>innerWidth"):
                errors.append([route, width, "overflow"])
            if width != 320:
                p.screenshot(
                    path=out / (route.replace("/", "-") + str(width) + ".png"),
                    full_page=True,
                )
    for share, path in F.folders:
        for offset in range(0, len(F.folders[(share, path)]) + 1, 2):
            with urlopen(
                origin
                + "/api/files?"
                + urlencode(dict(share=share, path=path, offset=offset))
            ) as response:
                response.read()
    # Native administrator, synthetic responses only. No disk or external URL.
    p.set_viewport_size(dict(width=390,height=844))
    Fixture.layout["identify_ports"] = [1,2]
    sample["storage_alert"] = None
    sample["storage_protection"]["mode"] = "normal"
    posted = []
    failures = []
    def identify(route):
        req = route.request
        assert req.method == "POST"
        body = req.post_data_json
        posted.append(body)
        if failures:
            return route.fulfill(status=409,json={"error":failures.pop()})
        route.fulfill(json=dict(schema=1,port=1,disk=body["disk"],revision=body["revision"]))
    p.route("**/api/storage-layout?action=identify",identify)
    p.goto(origin + "/?test=identify#storage")
    action = p.locator("#bay-detail").get_by_role("button",name="Identifica disco")
    action.wait_for(timeout=5000)
    p.evaluate("""() => {
        const original=window.fetch;
        window.fetch=(url,...args)=>String(url).endsWith("?action=identify") ?
          new Promise(resolve=>{window.resumeIdentify=()=>{window.fetch=original;resolve(original(url,...args))}}) :
          original(url,...args);
    }""")
    action.click()
    dialog.locator(".identify-running").wait_for()
    dialog.screenshot(path=out/"active.png")
    p.evaluate("resumeIdentify()")
    dialog.get_by_text("Sequenza completata",exact=False).wait_for(timeout=3000)
    assert posted == [dict(revision=Fixture.layout["revision"],disk="a"*64,wake=False)]
    assert not dialog.locator("input").count()
    dialog.wait_for(state="detached")
    failures.append("wake_confirmation_required")
    action.click()
    dialog.get_by_text("Annulla").click()
    assert len(posted)==2 and not posted[-1]["wake"]
    data[0]["power_state"] = "standby"
    p.reload()
    action.click(timeout=5000)
    dialog.get_by_text("Annulla").wait_for(timeout=3000)
    assert len(posted)==2
    dialog.screenshot(path=out/"standby.png")
    failures.append("identify_busy")
    dialog.get_by_role("button",name="Identifica disco").click()
    dialog.get_by_text("Il NAS sta già",exact=False).wait_for(timeout=3000)
    assert len(posted)==3 and posted[-1]["wake"] is True
    p.keyboard.press("Escape")
    summary["identify_post"] = dict(requests=len(posted),standby_cancel=True,busy=True)
    p.set_viewport_size(dict(width=320,height=844))
    p.goto(origin + "/login.html")
    p.wait_for_timeout(200)
    p.screenshot(path=out / "login320.png", full_page=True)
    summary["errors"] = errors
    print(errors, flush=True)
    (out / "results.json").write_text(json.dumps(summary, indent=2))
    (out / "replies.json").write_text(json.dumps(replies))
    br.close()
    assert not errors, errors
