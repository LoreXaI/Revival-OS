#!/usr/bin/env python3
"""Check optional storage diagnostics on the generated dashboard, without new reads."""
import argparse
from base64 import b64decode
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

helpers = runpy.run_path(str(Path(__file__).with_name("test-storage-bays.py")))
fixture = helpers["Fixture"]
eventually = helpers["eventually"]


def exercise(command, out):
    def js(body):
        return command("/execute/sync", {"script": body, "args": []})

    def screenshot(label):
        if out:
            (out / (label + ".png")).write_bytes(b64decode(command("/screenshot")))

    disk = helpers["disk"](1, "md0")
    disk["energy"] = dict(smart_acquisitions=8, smart_attempts=10, smart_deferred=6,
                          power_probes=48, timer_failures=0)
    helpers["install_inventory"]([disk], [dict(name="md0", level="raid1", state="clean",
                                                missing=0, smart_failed_members=1)])
    sample = fixture.telemetry_override
    sample["storage_health"]["cpu_usage"] = dict(power_probe_ticks=5, smart_acquisition_ticks=34,
                                                 cache_and_policy_ticks=-1, clock_ticks_per_second=100)
    sample["storage_protection"].update(sample_uptime=414000, evaluated_generation=43)
    sample["storage_maintenance"] = dict(schema=1, status="idle", jobs=[
        dict(job="smart-short", state="pending", due=1731731217, overdue_at=1731904017),
        dict(job="raid-check", state="scheduled", overdue_at=None)])
    command("/url", {"url": js("return location.origin") + "/#storage/disks"})
    eventually(lambda: js("return !!document.querySelector('.smart-disk-counters dd')"))
    js("document.querySelector('.smart-device-details > summary').click()")
    assert js("return [...document.querySelectorAll('.smart-disk-counters dd')].map(e=>e.textContent)") == [
        "8", "10", "6", "48", "0"]
    js("document.querySelector('.smart-disk-counters').scrollIntoView({block:'center'})")
    screenshot("smart-disk")
    js("document.querySelector('.smart-device-details > summary').click();"
       "document.querySelector('#storage-protection summary').click();"
       "document.querySelector('.smart-cpu summary').click()")
    assert js("return [...document.querySelectorAll('.smart-cpu dd')].map(e=>e.textContent)") == [
        "5", "34", "-1", "100"]
    assert js("return document.querySelector('#storage-protection-mode').textContent.includes('Generazione 43')")
    assert js("return document.querySelector('#storage-protection-mode').textContent.includes('dall’avvio')")
    assert js("return document.querySelector('#storage-protection-details th:nth-child(6)').textContent.includes('SMART')"
              " && document.querySelector('#storage-protection-details td:nth-child(6)').textContent==='1'")
    js("document.querySelector('#storage-protection').scrollIntoView({block:'center'})")
    screenshot("protection")
    js("document.querySelector('.smart-cpu').scrollIntoView()")
    screenshot("smart-cpu")
    assert js("return !performance.getEntriesByType('resource').some(e=>/storage-layout|workload=/.test(e.name))")
    # Energy metadata is updated without replacing a disk card or losing expanded details.
    js("window.savedDisk=document.querySelector('.smart-disk'); document.querySelector('.smart-device-details summary').click()")
    disk["energy"] = dict(power_probes=49, timer_failures=-1)
    sample["storage_health"].pop("cpu_usage")
    sample["storage_protection"].pop("sample_uptime")
    sample["storage_protection"].pop("evaluated_generation")
    sample["storage_protection"]["arrays"][0].pop("smart_failed_members")
    js("document.querySelector('#telemetry-refresh').click()")
    eventually(lambda: js("return document.querySelector('.smart-cpu').hidden"))
    assert js("return window.savedDisk === document.querySelector('.smart-disk') && "
              "document.querySelector('.smart-device-details').open")
    assert js("return [...document.querySelectorAll('.smart-disk-counters dd')].map(e=>e.textContent)") == ["49"]
    assert js("return !document.querySelector('#storage-protection').textContent.includes('Generazione') && "
              "!document.querySelector('#storage-protection').textContent.includes('SMART fallito')")
    js("location.hash='#storage/maintenance'")
    eventually(lambda: js("return document.querySelector('#maintenance-jobs')?.textContent.includes('Soglia di ritardo')"))
    assert js("return document.querySelector('#maintenance-jobs').textContent.split('Soglia di ritardo').length") == 2
    screenshot("maintenance")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="revival-smart-") as directory:
        public = Path(directory)
        helpers["dashboard"]["build_public"](public, packages=True, media=True)
        with helpers["browser_session"](public) as command:
            exercise(command, args.screenshots)
    print("PASS Firefox storage counters, missing fields, protection and scheduling")


if __name__ == "__main__":
    main()
