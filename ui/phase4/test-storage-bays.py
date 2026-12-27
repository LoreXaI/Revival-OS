#!/usr/bin/env python3
"""Exercise the existing dashboard with synthetic bay inventories in Firefox."""
import argparse
from base64 import b64decode
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import runpy
import socket
import subprocess
from tempfile import TemporaryDirectory
import threading
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
dashboard = runpy.run_path(str(HERE/"test-settings.py"))
Fixture = dashboard["Fixture"]
browser = dashboard["browser_request"]
eventually = dashboard["eventually"]


def disk(number, array=None, bay=True, identity=None):
    return {"name":f"sd{chr(97+number)}", "identity":identity or str(number)*64,
            "model":"IronWolf ST4000VN006", "capacity_bytes":4_000_000_000_000,
            "bay":number if bay else None, "ata_port":f"ata{number+2}",
            "raid_membership":array, "power_state":"spinning", "temperature_c":29+number,
            "sampled_uptime_seconds":415035, "diagnostics":{"health":"good","firmware":"passed"}}


def install_inventory(disks, arrays=(), slots=()):
    Fixture.telemetry_override = {
        "storage_health":{"schema":1,"uptime_seconds":415036,"system_device":"/dev/sda",
                          "bays":list(slots),"disks":list(disks),"raid":{"state":"healthy"}},
        "storage_protection":{"schema":1,"sample_uptime":415036,"evaluated_generation":7,"mode":"normal","arrays":list(arrays),"volumes":[]},
        "storage_alert":None,
    }


class Preview(Fixture):
    def do_GET(self):
        if urlsplit(self.path).path == "/review":
            self.send_response(200)
            self.send_header("Content-Type","text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"<!doctype html><meta charset=utf-8><title>Revival</title><body style='margin:0'></body>")
        else:
            super().do_GET()


@contextmanager
def browser_session(public):
    Preview.public = public
    with ThreadingHTTPServer(("127.0.0.1",0),Preview) as fixture:
        threading.Thread(target=fixture.serve_forever,daemon=True).start()
        with socket.create_server(("127.0.0.1",0)) as available:
            port = available.getsockname()[1]
        driver = f"http://127.0.0.1:{port}"
        with subprocess.Popen(["geckodriver","--allow-system-access","--host","127.0.0.1","--port",str(port)],
                              stdout=subprocess.DEVNULL) as process:
            def ready():
                try:
                    return browser(driver,"/status")["ready"]
                except OSError:
                    return False
            eventually(ready)
            session = browser(driver,"/session",{"capabilities":{"alwaysMatch":{
                "browserName":"firefox","moz:firefoxOptions":{"args":["-headless"],"prefs":{
                    "network.proxy.type":0,"intl.accept_languages":"it","toolkit.telemetry.enabled":False}}}}})["sessionId"]
            path = f"/session/{session}"
            def command(suffix,data=None,method=None):
                return browser(driver,path+suffix,data,method)
            try:
                command("/window/rect",{"width":1390,"height":975})
                command("/url",{"url":f"http://127.0.0.1:{fixture.server_port}/review"})
                command("/execute/sync",{"script":"sessionStorage.setItem('revival.native-session','admin:admin')","args":[]})
                yield command
            finally:
                command("",method="DELETE")
                process.terminate()
                fixture.shutdown()


def exercise(command, out, baseline=False):
    selector = "#raid table" if baseline else ".bay-tower[aria-label*='IronWolf']"
    def run(script):
        return command("/execute/sync",{"script":script,"args":[]})
    def frame(route,width):
        run(f"""document.querySelector("iframe")?.remove();
                const frame=document.createElement("iframe");
                Object.assign(frame.style,{{display:"block",border:"0",width:"{width}px",height:"900px"}});
                frame.src={json.dumps(route)};document.body.append(frame);""")
        eventually(lambda: evaluate(f"return Boolean(doc.querySelector({json.dumps(selector)})?.getClientRects().length)"))
    def evaluate(body):
        return run("const win=document.querySelector('iframe').contentWindow,doc=win.document;"+body)
    def screenshot(label):
        if out is None:
            return
        if not baseline:
            eventually(lambda: evaluate("""
              return [...doc.querySelectorAll('.bay-tower')].every(button =>
                button.getAnimations().every(animation => animation.playState === 'finished'));
            """))
        identity = next(iter(command("/element",{"using":"css selector","value":"iframe"}).values()))
        (out/(label+".png")).write_bytes(b64decode(command(f"/element/{identity}/screenshot")))
    a = {"name":"md0","level":"raid1","state":"clean","missing":0}
    b = {"name":"md1","level":"raid1","state":"clean","missing":0}
    install_inventory([disk(1,"md0"),disk(2,"md1"),disk(3,"md0"),disk(4,"md1")],[a,b])
    observations = []
    for width in (320,390,768,1280):
        frame("/#storage",width)
        if not baseline:
            assert evaluate("return doc.querySelectorAll('.bay-tower').length") == 4
            assert evaluate("return [...doc.querySelectorAll('.bay-band-line')].map(e=>[...e.children].map(c=>c.dataset.start+':'+c.dataset.span))") == [["1:1","3:1"],["2:1","4:1"]]
            evaluate("const b=doc.querySelectorAll('.bay-tower')[0];b.focus();")
            command("/actions",{"actions":[{"type":"key","id":"keys","actions":[
                {"type":"keyDown","value":"\ue00d"},{"type":"keyUp","value":"\ue00d"}]}]})
            assert evaluate("return doc.querySelectorAll('.bay-tower')[0].getAttribute('aria-pressed')") == "true"
            assert evaluate("return [...doc.querySelectorAll('.bay-tower.bay-associated')].map(e=>e.firstChild.textContent)") == ["3"]
            assert evaluate("return doc.activeElement === doc.querySelector('.bay-tower')")
            evaluate("doc.querySelector('.bay-volumes button:nth-child(2)').click()")
            assert evaluate("return [...doc.querySelectorAll('.bay-tower.bay-associated')].map(e=>e.firstChild.textContent)") == ["2","4"]
            evaluate("doc.querySelector('.bay-tower').click()")
            assert evaluate("return [...doc.querySelectorAll('#bay-detail button')].some(b=>b.textContent==='SMART')")
        metrics = evaluate("""return {width:win.innerWidth, scroll:doc.documentElement.scrollWidth,
          resources:win.performance.getEntriesByType('resource').map(e=>new URL(e.name).pathname).sort()};""")
        assert metrics["width"] == width and metrics["scroll"] <= width, metrics
        observations.append(metrics)
        screenshot("volumi-"+str(width))
    if not baseline:
        install_inventory([disk(1,"md0"),disk(2,"md0"),disk(3)], [a], [{"number":4,"state":"empty"}])
        frame("/#storage",1280)
        eventually(lambda:evaluate("return doc.querySelector('.bay-tower:nth-child(4)').dataset.state") == "empty")
        evaluate("doc.querySelector('.bay-tower:nth-child(3)').click()")
        screenshot("disco-nuovo-1280")
        evaluate("doc.querySelector('.bay-tower:nth-child(4)').click()")
        assert evaluate("return doc.querySelectorAll('#bay-detail button,#bay-detail a').length") == 0
        install_inventory([disk(1,"md0",bay=False),disk(2,"md0",bay=False)], [{**a,"missing":1}])
        selector = ".bay-tower:not([hidden])[aria-label*=ATA]"
        frame("/#storage",1280)
        assert evaluate("return [...doc.querySelectorAll('.bay-tower:not([hidden])')].map(e=>e.firstChild.textContent)") == ["ATA3","ATA4"]
        assert evaluate("return doc.querySelectorAll('.bay-band').length") == 0
        evaluate("doc.querySelector('.bay-workspace-header > button').click()")
        assert evaluate("return doc.querySelectorAll('.bay-text-rows button').length") == 2
        evaluate("doc.querySelector('.bay-text-rows button:first-child').click();doc.querySelector('.bay-workspace-header > button').click()")
        screenshot("posizioni-ignote-1280")
        install_inventory([disk(1,"md0"),disk(2,"md0")],[{**a,"missing":1}],[{"number":3,"state":"error"}])
        selector = ".bay-tower[aria-label*='IronWolf']"
        frame("/#storage",320)
        assert evaluate("return doc.querySelector('.bay-tower:nth-child(3)').dataset.state") == "error"
        evaluate("const b=doc.querySelector('.bay-tower');b.click(); b.focus()")
        install_inventory([disk(1,"md0",identity="a"*64),disk(2,"md0")],[{**a,"missing":1}],[{"number":3,"state":"error"}])
        evaluate("doc.querySelector('#telemetry-refresh').click()")
        eventually(lambda:evaluate("return doc.querySelector('.bay-tower').getAttribute('aria-pressed')") == "false")
        assert evaluate("return doc.activeElement === doc.querySelector('.bay-tower')")
        assert evaluate("return !doc.querySelector('#bay-detail').textContent.includes('11111111')")
        screenshot("diagnostica-320")
        for width in (320,1280):
            selector = "#maintenance-status"
            frame("/#storage/maintenance",width)
            eventually(lambda:evaluate("return doc.querySelector('#maintenance-status').textContent.includes('Verifica RAID')"))
            screenshot("manutenzione-"+str(width))
            assert evaluate("return doc.documentElement.scrollWidth <= win.innerWidth")
            selector = "#storage-event-list li"
            frame("/#storage/events",width)
            assert evaluate("return doc.documentElement.scrollWidth <= win.innerWidth")
            screenshot("eventi-"+str(width))
            evaluate("const q=doc.querySelector('#storage-event-filter');q.value='sata';q.dispatchEvent(new win.Event('input'))")
            eventually(lambda:evaluate("return doc.querySelectorAll('#storage-event-list li').length") == 1)
            assert evaluate("return doc.querySelector('#storage-event-list').textContent.includes('Errori SATA')")
        # Layout IDs are per attachment. SMART keys survive sdX reordering.
        original = Fixture.layout
        entries = [{**disk(i,"md0",bay=False), "sata_port":i, "ata_port":f"ata{i+6}",
                    "model":"WDC WD20EARX", "capacity_bytes":2_000_000_000_000} for i in (1,2)]
        install_inventory(entries,[a])
        Fixture.layout = {"schema":1,"revision":"c"*64,"controller":"ready","job":None,
            "disks":[{**Fixture.storage_disk,"id":key*64,"device":device,"port":row["ata_port"],
                      "sata_port":row["sata_port"],"smart_identity":row["identity"],"model":row["model"],
                      "size_bytes":row["capacity_bytes"],"partitions":[{"number":3,"size_bytes":1000000000,"start_bytes":0}]}
                     for key,device,row in zip("ab",("/dev/sdc","/dev/sdb"),entries)],
            "arrays":[{**a,"uuid":"9"*32,"device":"/dev/md0","degraded":0,
                "members":[{"device":f"/dev/sd{n}3","state":"in_sync"} for n in "bc"]}],
            "managed":{"array_uuid":"9"*32,"state":"mounted","access":"read-write"},"choices":[]}
        other = {"device":"/dev/sde","model":"External","size_bytes":10_000_000}
        Fixture.layout["disks"].append({**Fixture.storage_disk,**other,"id":"9"*64,"internal":False})
        selector = ".bay-tower[aria-label*='SATA 1']"
        frame("/#storage",1280)
        eventually(lambda:evaluate("return doc.querySelector('#bay-detail').textContent.includes('Sincronizzato')"))
        assert evaluate("return doc.querySelector('#storage-technical').hidden")
        assert evaluate("return win.revivalDashboard.knownOtherDisks().disks") == [other]
        evaluate("doc.querySelector('.bay-tower:nth-child(2)').click()")
        assert evaluate("return doc.querySelector('.bay-capacity progress').value") == 25
        assert evaluate("return doc.querySelector('.bay-volumes button').textContent.includes('Lettura e scrittura')")
        assert evaluate("return doc.querySelector('#bay-detail .bay-health').dataset.health") == "good"
        screenshot("sata-1280")
        evaluate("doc.querySelector('.bay-volumes button').click()")
        assert evaluate("return [...doc.querySelectorAll('#bay-detail a')].some(a=>a.hash==='#share-permissions') === (doc.body.dataset.dashboardListener === 'lan')")
        evaluate("doc.querySelector('.bay-tower:nth-child(2)').click()")
        def action(label):
            evaluate(f"[...doc.querySelectorAll('.bay-actions button')].find(b=>b.textContent==={json.dumps(label)}).click()")
        def overview():
            assert evaluate("return !doc.querySelector('.bay-tower').getClientRects().length")
            evaluate("doc.querySelector('.storage-menu a').click()")
            eventually(lambda:evaluate("return !!doc.querySelector('.bay-tower').getClientRects().length"))
        action("SMART")
        eventually(lambda:evaluate("return win.location.hash === '#storage/disks' && !!doc.querySelector('.smart-disk')"))
        eventually(lambda:evaluate("return doc.activeElement.closest('.smart-disk')?.dataset.key") == "2"*64)
        evaluate("win.scrollTo(0,0)")
        screenshot("smart-1280")
        overview()
        assert evaluate("return doc.querySelector('.bay-tower[aria-pressed=true]').firstChild.textContent") == "SATA 2"
        evaluate("doc.querySelector('.bay-tower').click()")
        action("Storico SMART")
        eventually(lambda:evaluate("return doc.activeElement.closest('#smart-trend-list details')?.dataset.disk") == "sdb")
        overview()
        evaluate("doc.querySelector('.bay-tower:nth-child(2)').click()")
        action("Esamina disco")
        eventually(lambda:evaluate("return doc.activeElement.id") == "layout-inspection")
        assert Fixture.management_actions[-1] == ("/api/storage-layout","inspect",{"revision":"c"*64,"disk":"b"*64})
        overview()
        eventually(lambda:evaluate("return !!doc.querySelector('#storage-bays-volumes .bay-actions button')"))
        action("Gestisci volume")
        eventually(lambda:evaluate("return doc.activeElement.id") == "layout-existing-heading")
        assert evaluate("return !doc.querySelector('#layout-form input[name=disk]:checked')")
        evaluate("win.scrollTo(0,0)")
        screenshot("gestione-1280")
        # Match storage-volumes list + storage-protection, without adding a
        # third mount to telemetry.c's two-entry mounted_filesystems().
        saved = Fixture.layout
        vid = "2e2f1e4e-9ef7-4240-aaf3-4fdb2ad359f8"
        path = "/srv/revival/volumes/" + vid
        uuid = ":".join(["0123abcd"]*4)
        volume = dict(id=vid,name="Archivio",level="raid1",mountpoint=path,
                      mounted=True,pending=False,array_uuid=uuid)
        array = dict(device="/dev/md1",level="raid1",state="clean",uuid=uuid,
                     mounted=True,mountpoints=[path],members=[])
        full = dict(saved,arrays=saved["arrays"]+[array],volumes=[volume])
        report = dict(mountpoint=path,device="md1",availability="read-only",
                      used_percent=61,services=["media","private"])
        primary = dict(mountpoint="/srv/revival/data",device="md0",availability="read-write",
                       used_percent=23,services=["smb"])
        entries_plain = [{k:v for k,v in row.items() if k != "sata_port"} for row in entries]
        install_inventory(entries_plain,[a,b])
        Fixture.telemetry_override["storage_protection"]["volumes"] = [primary,report]
        Fixture.layout = full
        selector = ".bay-volumes button:nth-child(2) progress"
        for width in (320,1280):
            frame("/#storage",width)
            evaluate("doc.querySelector('.bay-volumes button:nth-child(2)').click()")
            assert evaluate("return doc.querySelector('#mounts tbody').rows.length") == 2
            assert evaluate("return [...doc.querySelectorAll('.bay-capacity progress')].map(e=>e.value)") == [25,61]
            assert evaluate("return doc.querySelector('#bay-detail').textContent.includes('Revival Media') && !doc.querySelector('#bay-detail a')")
            label = evaluate("return doc.querySelector('.bay-volumes button:nth-child(2)').textContent")
            assert "Sola lettura" in label and "61%" in label and "liberi" not in label
            assert evaluate("return doc.documentElement.scrollWidth <= win.innerWidth")
            evaluate("doc.querySelector('.bay-volumes').scrollIntoView({block:'center'})")
            screenshot("archivio-"+str(width))
        evaluate("doc.querySelector('.bay-volumes button').click()")
        assert evaluate("return doc.querySelector('#bay-detail').textContent.includes('SMB')")
        calls = list(Fixture.calls)
        def accept(layout):
            evaluate("win.revivalDashboard.rememberRecoveryInventory("+json.dumps(layout)+")")
        def port():
            return evaluate("return win.revivalDashboard.knownSataPort('1'.repeat(64),'ata7')")
        assert port() == 1
        for changes in (dict(mounted=False),dict(mounted=None),dict(pending=True),dict(array_uuid="missing")):
            accept(dict(full,volumes=[dict(volume,**changes)]))
            assert evaluate("return !doc.querySelector('.bay-volumes button:nth-child(2) progress')")
        accept(full)
        for changes in (dict(volumes=[dict(report,device="md2")]),dict(volumes=[report,report]),
                        dict(sample_uptime=1),dict(sample_uptime=999999),dict(evaluated_generation=None),
                        dict(volumes=[dict(report,used_percent=101)])):
            sample = dict(Fixture.telemetry_override,uptime_seconds=415040,
                          storage_protection=dict(Fixture.telemetry_override["storage_protection"],**changes))
            evaluate("win.revivalDashboard.showStorageBays("+json.dumps(sample)+")")
            assert evaluate("return !doc.querySelector('.bay-volumes button:nth-child(2) progress')")
        # finish_response() drops BOTH optional attributes on EVERY disk,
        # even at exactly LIMIT. Padding is synthetic and has no semantics.
        payload = dict(full,padding="")
        size = lambda value: len(json.dumps(value,ensure_ascii=True,separators=(",",":")))
        payload["padding"] = "x" * (8192-size(payload))
        assert size(payload) == 8192
        compact = dict(payload,disks=[{k:v for k,v in row.items() if k not in ("smart_identity","sata_port")}
                                     for row in payload["disks"]])
        assert size(compact) < 8192 and compact["revision"] == full["revision"]
        accept(compact)
        assert port() is None
        assert evaluate("return !doc.querySelector('.bay-tower:not([hidden])[aria-label*=SATA],#bay-detail .bay-health')")
        assert evaluate("return doc.querySelector('.bay-volumes button:nth-child(2) progress').value") == 61
        positioned = dict(Fixture.telemetry_override,uptime_seconds=415040,
                          storage_health=dict(Fixture.telemetry_override["storage_health"],
                                              disks=[dict(d,bay=i) for i,d in enumerate(entries_plain,1)]))
        evaluate("win.revivalDashboard.showStorageBays("+json.dumps(positioned)+")")
        evaluate("doc.querySelector('.bay-tower').click()")
        assert evaluate("return !!doc.querySelector('.bay-tower[aria-label*=Baia]') && !doc.querySelector('.bay-band') && !doc.querySelector('#bay-detail').textContent.includes('Esamina disco')")
        accept(full)
        assert port() == 1
        evaluate("doc.dispatchEvent(new win.CustomEvent('revival-view',{detail:{administrator:false}}))")
        assert port() is None and evaluate("return win.revivalDashboard.knownOtherDisks()") is None
        assert Fixture.calls == calls
        print("PASS compact",size(payload),size(compact),"additional MD, authorization, no extra requests")
        Fixture.layout = saved
        # A third disk alongside an existing RAID1 cannot become another
        # registered volume on its own. Check both SMART and the policy.
        third = disk(3)
        install_inventory([{**row,"bay":i} for i,row in enumerate(entries,1)] + [third],[a])
        Fixture.layout = {**Fixture.layout,"revision":"e"*64,
            "disks":Fixture.layout["disks"] + [{**Fixture.storage_disk,"id":"e"*64,"device":"/dev/sdd",
                "smart_identity":third["identity"],"port":third["ata_port"],"model":third["model"],
                "size_bytes":third["capacity_bytes"]}],
            "choices":[{"mode":"single-ext4","available":False,"reason":"existing_data_policy","candidates":[]}]}
        selector = ".bay-tower[aria-label*='Baia 3']"
        frame("/#storage",1280)
        evaluate("doc.querySelector('.bay-tower:nth-child(3)').click()")
        eventually(lambda:evaluate("return doc.querySelector('#bay-detail').textContent.includes('due dischi liberi')"))
        assert evaluate("return !doc.querySelector('#bay-detail').textContent.includes('Configura disco')")
        screenshot("terzo-disco-1280")
        action("SMART")
        eventually(lambda:evaluate("return doc.activeElement.closest('.smart-disk')?.dataset.key") == "3"*64)
        overview()
        action("Esamina disco")
        eventually(lambda:evaluate("return doc.activeElement.id") == "layout-inspection")
        assert Fixture.management_actions[-1] == ("/api/storage-layout","inspect",{"revision":"e"*64,"disk":"e"*64})
        assert evaluate("return doc.querySelector('#layout-options').hidden")
        Fixture.layout = original
        # Layout owns one consistent view of disks and MD partition members.
        # Repeated disk models and kernel-name reordering do not establish bays.
        d1,d2 = "a"*64,"b"*64
        Fixture.layout = {"schema":1,"revision":"c"*64,"controller":"ready","job":None,
            "disks":[{**Fixture.storage_disk,"id":d1,"device":"/dev/sdc","port":"ata5",
                      "partitions":[{"number":1,"start_bytes":1048576,"size_bytes":536870912},
                                    {"number":2,"start_bytes":537919488,"size_bytes":536870912}]},
                     {**Fixture.storage_disk,"id":d2,"device":"/dev/sdb","port":"ata3"}],
            "arrays":[{"uuid":"9"*32,"device":"/dev/md4","level":"raid1","state":"clean","degraded":1,
                       "members":[{"device":"/dev/sdc1","slot":0,"state":"in_sync"}]},
                      {"uuid":"8"*32,"device":"/dev/md5","level":"raid1","state":"clean","degraded":0,
                       "members":[{"device":"/dev/sdc2","slot":0,"state":"in_sync"}]}],
            "arrays_truncated":True,"choices":[],
            "volumes":[{"id":"f"*32,"name":"Archivio separato","level":"single","mounted":False,"choices":[],"members":["6"*32]}]}
        selector = "#storage-bays-volumes .bay-tower[aria-label*=ATA5]"
        install_inventory([],[])
        frame("/#storage",1280)
        evaluate("doc.querySelector('#storage-bays-volumes .bay-tower').click()")
        assert evaluate("return doc.querySelector('#bay-detail .bay-role').textContent.includes('md4') && doc.querySelector('#bay-detail .bay-role').textContent.includes('md5')")
        assert evaluate("return doc.querySelectorAll('#storage-bays-volumes .bay-band').length") == 0
        assert evaluate("return !doc.querySelector('.bay-capacity')")
        count = len(Fixture.management_actions)
        action("Gestisci B · md5")
        eventually(lambda:evaluate("return doc.activeElement.closest('.layout-array')?.dataset.array") == "8"*32)
        overview()
        evaluate("doc.querySelector('#storage-bays-volumes .bay-volumes button:last-child').click()")
        assert evaluate("return doc.querySelector('#bay-detail').textContent.includes('Archivio separato') && doc.querySelector('#bay-detail').textContent.includes('Disco singolo')")
        assert evaluate("return !doc.querySelector('#storage-bays-volumes .bay-associated')")
        assert evaluate("return !doc.querySelector('#layout-form input[name=disk]:checked')")
        assert evaluate("return doc.querySelector('#bay-detail').textContent.includes('Non montato')")
        assert evaluate("return !doc.querySelector('#bay-detail a')")
        action("Gestisci volume")
        eventually(lambda:evaluate("return doc.activeElement.closest('.layout-volume')?.dataset.volumeId") == "f"*32)
        assert evaluate("return doc.activeElement.tagName") == "H3"
        assert len(Fixture.management_actions) == count
        Fixture.layout = {**Fixture.layout,"revision":"d"*64,"arrays":[],"arrays_truncated":False,"volumes":[],
            "disks":[{**row,"partitions":[]} for row in Fixture.layout["disks"]],"choices":[
            {"mode":"create-primary-raid1","disks":2,"target":"disk","available":True,
             "candidates":[d1,d2],"raid":{"level":"raid1","matching":"logical_sector_bytes"}}]}
        frame("/#storage",1280)
        assert evaluate("return !doc.querySelector('#layout-form input[name=disk]:checked')")
        evaluate("doc.querySelector('.bay-tower').click()")
        action("Configura disco")
        eventually(lambda:evaluate("return doc.activeElement.id") == "layout-options-heading")
        assert evaluate("return !doc.querySelector('#layout-form input[name=disk]:checked')")
        evaluate("doc.querySelector('#layout-options').scrollIntoView();win.scrollBy(0,-90)")
        screenshot("prima-configurazione-1280")
        install_inventory([disk(1,"md0"),disk(2,"md1"),disk(3,"md0"),disk(4,"md1")],[a,b])
        selector = ".bay-tower[aria-label*='IronWolf']"
        frame("/#storage",1280)
        evaluate("if (doc.body.dataset.theme === 'dark') doc.querySelector('#theme-toggle').click(); doc.querySelector('#theme-toggle').click()")
        assert evaluate("return doc.body.dataset.theme === 'dark' && win.localStorage.getItem('revival-theme') === 'dark'")
        frame("/#storage",1280)
        assert evaluate("return doc.body.dataset.theme === 'dark'")
        evaluate("doc.querySelector('.bay-tower').click()")
        contrast = evaluate(r"""
          function luminance(color) {
            const [r,g,b] = color.match(/\d+/g).slice(0,3).map(v => {
              const s = Number(v) / 255;
              return s <= .04045 ? s / 12.92 : ((s + .055) / 1.055) ** 2.4;
            });
            return .2126 * r + .7152 * g + .0722 * b;
          }
          const panel = doc.querySelector('.bay-detail');
          const background = luminance(win.getComputedStyle(panel).backgroundColor);
          return ['h3', '.bay-role', 'dt', 'dd'].map(selector => {
            const color = luminance(win.getComputedStyle(panel.querySelector(selector)).color);
            return (Math.max(color, background) + .05) / (Math.min(color, background) + .05);
          });
        """)
        assert min(contrast) >= 4.5, contrast
        screenshot("volumi-scuro-1280")
        evaluate("doc.querySelector('#theme-toggle').click()")
        assert evaluate("return win.localStorage.getItem('revival-theme') === 'light'")
        # Use the browser's own zoom to exercise its viewport and accessibility tree.
        origin = run("return location.origin")
        command("/window/rect",{"width":1280,"height":920})
        command("/url",{"url":origin+"/#storage"})
        eventually(lambda:run("return Boolean(document.querySelector('.bay-tower[aria-label*=IronWolf]'))"))
        dpr = run("return window.devicePixelRatio")
        command("/moz/context",{"context":"chrome"})
        try:
            run("gBrowser.selectedBrowser.fullZoom = 2")
        finally:
            command("/moz/context",{"context":"content"})
        eventually(lambda:run("return window.devicePixelRatio") == dpr*2)
        assert run("return document.documentElement.scrollWidth <= window.innerWidth")
        button = next(iter(command("/element",{"using":"css selector","value":".bay-tower"}).values()))
        assert command(f"/element/{button}/computedrole") == "button"
        assert "Baia 1" in command(f"/element/{button}/computedlabel")
        if out is not None:
            (out/"volumi-zoom-200.png").write_bytes(b64decode(command("/screenshot")))
    if out is not None:
        (out/"resources.json").write_text(json.dumps(observations,indent=2,sort_keys=True)+"\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots",type=Path)
    parser.add_argument("--public",type=Path)
    parser.add_argument("--baseline",action="store_true")
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix="revival-bays-") as directory:
        public = args.public or Path(directory)
        if not args.public:
            dashboard["build_public"](public,packages=True,media=True)
        with browser_session(public) as command:
            exercise(command,args.screenshots,args.baseline)
    print("PASS Firefox storage bays, keyboard, associated members and safe replacement")


if __name__ == "__main__":
    main()
