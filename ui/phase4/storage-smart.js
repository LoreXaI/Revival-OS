for (const name of ["summary", "legend", "bbl"]) {
  const template = document.querySelector("#smart-" + name + "-template");
  template.replaceWith(template.content);
}
const smartLegend = document.querySelector("#smart-legend");
const smartLegendTrigger = document.querySelector("#smart-legend-open");
smartLegendTrigger.addEventListener("click", () => {
  smartLegendTrigger.focus({preventScroll: true});
  smartLegend.showModal();
});

// Included in the storage module by dashboard_assets.py.
function smartCell(value) {
  return typeof value === "number" && Number.isFinite(value) ? format.format(value) : smartLabel(value) || "n.d.";
}

function smartTable(title, columns, rows) {
  const wrap = element("div", undefined, "table-wrap");
  wrap.tabIndex = 0;
  wrap.setAttribute("role", "region");
  wrap.setAttribute("aria-label", title);
  const table = element("table");
  const thead = element("thead");
  const heading = element("tr");
  for (const column of columns) {
    const th = element("th", column);
    th.scope = "col";
    heading.append(th);
  }
  thead.append(heading);
  const tbody = element("tbody");
  for (const row of rows) {
    const line = element("tr");
    for (const value of row) line.append(element("td", smartCell(value)));
    tbody.append(line);
  }
  table.append(thead, tbody);
  wrap.append(table);
  return wrap;
}

function smartDiskName(disk) {
  const label = disk.bay ? "Baia " + disk.bay : disk.sata ? "SATA " + disk.sata : "";
  return label ? label + " · " + disk.name : disk.name;
}

function smartDetails(disk, open) {
  const details = element("details", undefined, "smart-device-details");
  details.open = open;
  const summary = element("summary", "Dettagli SMART");
  summary.setAttribute("aria-label", "Dettagli SMART · " + smartDiskName(disk));
  details.append(summary);
  const body = element("div", undefined, "smart-details-content");
  body.append(element("p", undefined, "field-hint smart-firmware-summary"),
    element("p", undefined, "field-hint smart-energy-summary"),
    element("dl", undefined, "smart-counters smart-disk-counters"));
  if (disk.evidence.length) {
    const evidence = element("ul", undefined, "smart-evidence");
    evidence.append(...disk.evidence.map(message => element("li", message)));
    body.append(evidence);
  }
  const diagnosis = disk.diagnostics;
  const attrs = Array.isArray(diagnosis.attributes) ? diagnosis.attributes.slice(0, 255)
    .filter(attr => Number.isInteger(attr?.id) && attr.id >= 1 && attr.id <= 255) : [];
  const labels = new Map(attrs.map(attr => [attr.id, smartLabel(attr.name) || smartAttributeNames.get(attr.id) || "Attributo " + attr.id]));
  if (attrs.length) {
    body.append(smartTable("Attributi SMART", ["ID", "Attributo", "Valore grezzo", "Normalizzato", "Soglia OEM"],
      attrs.map(attr => [attr.id, labels.get(attr.id), attr.raw, attr.normalized, attr.threshold])));
  } else {
    body.append(element("p", "Attributi dettagliati non disponibili.", "field-hint"));
  }
  const trends = Array.isArray(diagnosis.trends) ? diagnosis.trends.slice(0, 24)
    .filter(trend => Number.isInteger(trend?.id) && trend.id >= 1 && trend.id <= 255) : [];
  if (trends.length) {
    const changes = element("details", undefined, "smart-window-changes");
    changes.append(element("summary", "Tendenze per intervallo"));
    changes.append(smartTable("Tendenze SMART", ["Attributo", "Iniziale", "Ultimo", "Δ dal campione precedente", "24 ore", "7 giorni", "30 giorni", "Incrementi", "Ultima variazione"],
      trends.map(item => [
        smartAttributeNames.get(item.id) ?? labels.get(item.id) ?? "Attributo " + item.id,
        item.initial, item.last, item.delta, item.delta_24h, item.delta_7d, item.delta_30d, item.increments,
        scheduleDate(item.last_change) || null,
      ])));
    if (trends.some(item => item.accelerating === true)) {
      changes.append(element("p", "Incrementi ripetuti in accelerazione.", "field-hint"));
    }
    body.append(changes);
  }
  const test = diagnosis.self_test;
  const result = new Map([["passed", "Superato"], ["failed", "Fallito"], ["in-progress", "In corso"],
    ["interrupted", "Interrotto"], ["aborted", "Interrotto"], ["incomplete", "Non completato per causa incerta"],
    ["unknown", "Non determinato"]]).get(test?.result);
  const lifetime = finite(test?.lifetime_hours) ? " · " + measurement(test.lifetime_hours, "h") + " di funzionamento" : "";
  body.append(element("p", "Ultimo self-test · " + (result || "Non disponibile") + lifetime, "field-hint"));
  if (finite(diagnosis.error_count)) {
    body.append(element("p", "Errori nel registro SMART · " + format.format(diagnosis.error_count), "field-hint"));
  }
  if (finite(disk.kernel_timeouts)) {
    body.append(element("p", "Timeout rilevati dal kernel · " + format.format(disk.kernel_timeouts), "field-hint"));
  }
  body.append(element("p", undefined, "field-hint smart-wake-summary"));
  if (administrator && /^[0-9a-f]{64}$/.test(disk.identity ?? "")) {
    const identity = element("label", undefined, "smart-device-id");
    const input = element("input");
    input.type = "text";
    input.value = disk.identity;
    input.readOnly = true;
    input.addEventListener("focus", () => input.select());
    identity.append("ID disco per le soglie di protezione", input);
    body.append(identity);
  }
  details.append(body);
  return details;
}

function smartDiskMeta(disk) {
  const timer = disk.timer && !diskEnergyModes.has(disk.energy?.mode)
    ? "Timer ATA " + disk.timer.toLocaleLowerCase("it-IT") : "";
  return [
    "Firmware SMART " + smartFirmware.get(disk.firmware).toLocaleLowerCase("it-IT"),
    disk.readFailed && disk.energy?.smart_refresh !== "failed" ? "Lettura non riuscita" : "", timer,
  ].filter(Boolean).join(" · ");
}

function smartEnergySummary(disk) {
  const energy = disk.energy;
  const mode = diskEnergyModes.get(energy?.mode);
  if (!mode) return "";
  const quiet = disk.energyActivityAge ?? energy.quiet_seconds;
  let activity = "";
  if (disk.energyIsFresh && finite(quiet) && quiet >= 0) {
    const elapsed = quiet < 60 ? measurement(quiet, "s") : duration(quiet);
    activity = disk.energyActivityAge === null ? "Quiete osservata da " + elapsed : "Ultima attività dati " + elapsed + " fa";
  }
  const timer = disk.timer_state === "default" ? "" : disk.timer;
  return [mode, timer, activity, disk.energyIsFresh ? smartRefreshStates.get(energy.smart_refresh) : ""]
    .filter(Boolean).join(" · ");
}

function smartCount(value) {
  return Number.isSafeInteger(value) && value >= 0;
}

// These are totals from the existing snapshot, not instantaneous CPU load.
// The residual cache/policy count may be signed due to tick granularity.
function smartCounters(node, values) {
  const valid = values.filter(([label, value, signed]) => signed ? Number.isSafeInteger(value) : smartCount(value));
  const revision = JSON.stringify(valid);
  if (node.dataset.revision === revision) return;
  node.dataset.revision = revision;
  node.hidden = !valid.length;
  node.replaceChildren(...valid.map(([label, value]) => {
    const row = element("div");
    row.append(element("dt",label),element("dd",format.format(value)));
    return row;
  }));
}

const smartCpu = element("details",undefined,"smart-protection smart-cpu");
const smartTicks = element("dl",undefined,"smart-counters");
smartCpu.append(element("summary","Tempo CPU del monitor dischi · tick cumulativi"),smartTicks,
  element("p","Il conteggio per cache e criteri si ottiene per differenza. L’arrotondamento dei tick può dare un valore negativo.","field-hint"));
smartCpu.hidden = true;
document.querySelector("#storage-system-device").after(smartCpu);

function renderSmartDiskMeta(node, disk) {
  smartCounters(node.querySelector(".smart-disk-counters"), [
    ["Letture SMART riuscite",disk.energy?.smart_acquisitions],
    ["Tentativi di lettura",disk.energy?.smart_attempts],
    ["Rinvii SMART",disk.energy?.smart_deferred],
    ["Controlli alimentazione",disk.energy?.power_probes],
    ["Errori timer ATA",disk.energy?.timer_failures],
  ]);
  node.querySelector(".smart-sample-summary").textContent = smartAgeText(disk.age, disk.freshness).replace(/^Campione (?=\d)/, "");
  node.querySelector(".smart-firmware-summary").textContent = smartDiskMeta(disk);
  const energy = node.querySelector(".smart-energy-summary");
  energy.textContent = smartEnergySummary(disk);
  energy.hidden = !energy.textContent;
  const wakes = node.querySelector(".smart-wake-summary");
  const count = disk.energy?.observed_wakes;
  const cause = disk.energy?.last_wake_cause === "block-io" ? " · Ultimo risveglio associato a I/O" : "";
  wakes.hidden = !Number.isSafeInteger(count) || count < 0;
  wakes.textContent = wakes.hidden ? "" : "Risvegli osservati · " + format.format(count) + (count > 0 ? cause : "");
}

function smartDiskCard(disk, open) {
  const node = element("article", undefined, "smart-disk");
  node.dataset.key = disk.key;
  if (disk.bay) node.dataset.bay = String(disk.bay);
  node.dataset.health = disk.health;
  const title = element("h3", smartDiskName(disk));
  title.tabIndex = -1;
  const health = element("dd", undefined, "smart-assessment");
  const indicator = element("span", undefined, "smart-assessment-icon");
  indicator.setAttribute("aria-hidden", "true");
  health.append(indicator, smartHealth.get(disk.health));
  const status = element("dl", undefined, "smart-key-metrics smart-disk-status");
  for (const [label, value] of [
    ["Salute", health], ["Causa", element("dd", disk.cause || "—")],
    ["Ultima lettura", element("dd", undefined, "smart-sample-summary")],
    ["Alimentazione", element("dd", disk.power)],
  ]) {
    const fact = element("div");
    fact.append(element("dt", label), value);
    status.append(fact);
  }
  node.append(title);
  const device = [smartLabel(disk.model), finite(disk.capacity_bytes) ? bytes(disk.capacity_bytes) : "",
    smartLabel(disk.ata_port), smartLabel(disk.raid_membership)].filter(Boolean);
  if (device.length) node.append(element("p", device.join(" · "), "field-hint"));
  node.append(status);
  const indicators = element("dl", undefined, "smart-key-metrics");
  for (const [key, label, unit] of smartAttributes) {
    const fact = element("div");
    fact.append(element("dt", label), element("dd", smartValue(disk[key], unit)));
    indicators.append(fact);
  }
  node.append(indicators);
  if (disk.health === "degrading" || disk.health === "critical") {
    node.append(element("p", "Verifica il backup e valuta la sostituzione del disco.", "smart-recommendation"));
  }
  const history = element("button", "Storico SMART", "button smart-history-link");
  history.type = "button";
  history.setAttribute("aria-label", "Storico SMART · " + smartDiskName(disk));
  history.dataset.disk = disk.name;
  history.hidden = !trendList.querySelector(`details[data-disk="${disk.name}"]`);
  node.append(smartDetails(disk, open), history);
  renderSmartDiskMeta(node, disk);
  return node;
}

function smartInventory(data, health) {
  const disks = new Map();
  for (const source of [data.disks, health?.disks]) {
    if (!Array.isArray(source)) continue;
    for (const row of source.slice(0, 16)) {
      if (!/^sd[a-z]{1,3}$/.test(row?.name ?? "")) continue;
      const merged = {...disks.get(row.name), ...row};
      for (const key of ["model", "capacity_bytes"]) {
        if (row[key] == null) merged[key] = disks.get(row.name)?.[key] ?? null;
      }
      disks.set(row.name, merged);
    }
  }
  const root = Array.isArray(data.mounts) && data.mounts.find(mount => mount.name === "/");
  const systemName = /^(?:\/dev\/)?(sd[a-z]{1,3})(?:[0-9]+)?$/.exec(health?.system_device ?? root?.source ?? "")?.[1];
  const system = document.querySelector("#storage-system-device");
  system.hidden = !systemName;
  if (systemName) {
    const disk = disks.get(systemName);
    const label = [systemName, smartLabel(disk?.model), finite(disk?.capacity_bytes) ? bytes(disk.capacity_bytes) : ""];
    system.replaceChildren(element("strong", "Supporto di sistema"), element("span", label.filter(Boolean).join(" · ")));
    disks.delete(systemName);
  }
  const powerIsFresh = storageAge(data) <= storageMaxAge;
  return [...disks.values()].map(disk => {
    const diagnostics = disk.diagnostics ?? {};
    const age = finite(disk.sampled_uptime_seconds) ? data.uptime_seconds - disk.sampled_uptime_seconds : null;
    const lastActivity = disk.energy?.last_activity_uptime_seconds;
    const energyActivityAge = finite(lastActivity) && lastActivity >= 0 && lastActivity <= health?.uptime_seconds
      ? health.uptime_seconds - lastActivity : null;
    const firmwareBefore = disk.last_smart_state ?? disk.state;
    const firmwareFallback = firmwareBefore === "failed" ? "failed" : firmwareBefore === "healthy" ? "passed" : "unknown";
    const healthFallback = new Map([["healthy", "good"], ["warning", "attention"], ["failed", "critical"]]).get(firmwareBefore) ?? "unknown";
    const freshness = !finite(age) || age < 0 ? "unavailable"
      : ["fresh", "stale", "unavailable"].includes(diagnostics.freshness) ? diagnostics.freshness
        : age > storageMaxAge ? "stale" : "fresh";
    const bay = Number.isInteger(disk.bay) && disk.bay >= 1 && disk.bay <= 4 ? disk.bay : null;
    const evidence = Array.isArray(diagnostics.evidence) ? diagnostics.evidence.slice(0, 16)
      .map(code => smartEvidence.get(code)).filter(Boolean) : [];
    const sata = window.revivalDashboard.knownSataPort?.(disk.identity, disk.ata_port);
    return {...disk, diagnostics, bay, sata, age, freshness, key: smartLabel(disk.identity) || disk.name,
      evidence: evidence.map(([, detail]) => detail), cause: evidence[0]?.[0],
      energyActivityAge, energyIsFresh: powerIsFresh,
      firmware: smartFirmware.has(diagnostics.firmware) ? diagnostics.firmware : firmwareFallback,
      health: smartHealth.has(diagnostics.health) ? diagnostics.health : healthFallback,
      readFailed: disk.state === "unavailable" && disk.last_smart_state && disk.last_smart_state !== "unavailable",
      power: powerIsFresh ? diskPowerStates.get(disk.power_state) ?? "Energia non rilevata" : "Energia non rilevata",
      timer: diskTimerStates.get(disk.timer_state),
    };
  }).sort((a, b) => (a.bay ?? 5) - (b.bay ?? 5) || a.name.localeCompare(b.name));
}

function renderStorageProtection(protection, uptime, activeCode) {
  const mode = protectionModes.get(protection?.mode);
  protectionSection.hidden = !mode;
  protectionSettings.hidden = !mode || !administrator;
  if (!mode) return;
  protectionMode.textContent = [
    mode, protection.reason !== activeCode && alertMessages.get(protection.reason), smartLabel(protection.reason_volume),
    smartCount(protection.sample_uptime) ? "Valutazione a " + measurement(protection.sample_uptime,"s") + " dall’avvio" : "",
    smartCount(protection.sample_uptime) && finite(uptime) && uptime >= protection.sample_uptime
      ? elapsedText(uptime - protection.sample_uptime) : "",
    smartCount(protection.evaluated_generation) ? "Generazione " + protection.evaluated_generation : "",
    protection.shutdown_armed === true ? "Arresto protettivo abilitato" : "",
  ].filter(Boolean).join(" · ");
  const arrays = Array.isArray(protection.arrays) ? protection.arrays.slice(0, 12) : [];
  const volumes = Array.isArray(protection.volumes) ? protection.volumes.slice(0, 12) : [];
  const revision = JSON.stringify([arrays, volumes]);
  if (revision === protectionRevision) return;
  protectionRevision = revision;
  protectionDetails.replaceChildren();
  if (arrays.length) {
    const failures = arrays.some(array => smartCount(array.smart_failed_members));
    protectionDetails.append(element("h3", "Array RAID"),
      smartTable("Array RAID", ["Array", "Livello", "Stato", "Membri mancanti", "Guasti ancora tollerati",
        ...(failures ? ["Membri con SMART fallito"] : []), "Disponibilità"],
        arrays.map(array => [
          array.name, smartLabel(array.level).toUpperCase(), raidLabel(arrayHealth.get(array.state) ?? storageStates.get(array.state), bblWarning(array)),
          array.missing, array.tolerance_remaining,
          ...(failures ? [smartCount(array.smart_failed_members) ? array.smart_failed_members : null] : []),
          storageAvailability.get(array.availability),
        ])));
    const observed = arrays.filter(array => array.bbl !== undefined);
    if (observed.length) {
      protectionDetails.append(element("h3", "Segnalazioni RAID1"),
        element("p", "Il ruolo MD identifica una copia, non la baia. I conteggi sono in settori da 512 B. I settori in attesa di conferma non vanno sommati ai segnalati.", "field-hint"),
        smartTable("Segnalazioni RAID1", ["Array", "Ruolo MD", "Segnalati", "In attesa", "Comuni alle copie", "Altre segnalazioni"],
          observed.flatMap(({name, bbl}) => [0, 1].map(role => {
            const unknown = !bblRoleKnown(bbl, role);
            return [name, role, unknown ? null : bblCount(bbl.sectors?.[role]),
              unknown ? null : bblCount(bbl.pending?.[role]), bbl?.unknown === 0 ? bblCount(bbl.overlap) : null,
              unknown && !bbl?.flags?.[role] ? null : bblFlags(bbl?.flags?.[role])];
          }))));
    }
  }
  if (volumes.length) {
    protectionDetails.append(element("h3", "Filesystem"),
      smartTable("Filesystem", ["Mount", "Dispositivo", "Disponibilità", "Spazio occupato", "Servizi dipendenti"],
        volumes.map(volume => [
          volume.mountpoint, volume.device, storageAvailability.get(volume.availability),
          [finite(volume.used_percent) && measurement(volume.used_percent, "%"),
            capacityLabels.get(volume.space)].filter(Boolean).join(" · "),
          Array.isArray(volume.services) ? volume.services.map(service => volumeServices.get(service)).filter(Boolean).join(", ") : null,
        ])));
  }
}

function storageHealth(data) {
  const health = data.storage_health?.schema === 1 ? data.storage_health : null;
  const disks = smartInventory(data, health);
  const empty = Array.isArray(health?.bays) ? health.bays.slice(0, 4)
    .filter(bay => bay?.state === "empty" && Number.isInteger(bay.number) && bay.number >= 1 && bay.number <= 4 &&
      !disks.some(disk => disk.bay === bay.number)) : [];
  const age = storageAge(data);
  const warning = bblWarning(health?.raid);
  const raid = raidLabel(storageStates.get(health?.raid?.state) ?? "Non determinato", warning);
  const mounts = Array.isArray(data.mounts) ? data.mounts.filter(mount =>
    typeof mount.name === "string" && (mount.name === "/srv/revival/data" || /^\/srv\/revival\/volumes\/[^/]+$/.test(mount.name))) : null;
  const reportedVolumes = Array.isArray(data.storage_protection?.volumes) && data.storage_protection.volumes.length
    ? data.storage_protection.volumes : null;
  const confirmed = disks.filter(disk => disk.health === "good" && disk.freshness === "fresh").length;
  const diskRisk = ["critical", "degrading", "attention"].find(level => disks.some(disk => disk.health === level));
  const hasHardwareAlert = activeStorageAlert(data.storage_alert);
  const raidRisk = health?.raid?.bbl?.status === "overlap" ? "critical"
    : health?.raid?.state === "degraded" ? "degrading"
    : warning || health?.raid?.state === "unavailable" ? "attention" : null;
  const fsRisk = mounts?.some(mount => mount.readonly) ? "attention" : null;
  const hardwareRisk = hasHardwareAlert ? data.storage_alert.severity === "error" ? "critical" : "attention" : null;
  const protectRisk = {warning: "attention", limited: "attention", paused: "degrading", shutdown: "critical"}[data.storage_protection?.mode];
  const grade = ["critical", "degrading", "attention"].find(item => [diskRisk, raidRisk, fsRisk, hardwareRisk, protectRisk].includes(item))
    ?? (confirmed > 0 && confirmed === disks.length && health?.raid?.state === "healthy" && mounts?.length ? "good" : "unknown");
  const titles = {good: "Dischi e volumi in ordine", attention: "Controlla dischi e volumi",
    degrading: "Degradamento rilevato", critical: "Anomalia critica", unknown: "Dati incompleti"};
  document.querySelector("#storage-alert").dataset.health = grade;
  document.querySelector("#storage-summary-title").textContent = titles[grade];
  document.querySelector("#storage-summary-age").textContent = smartAgeText(age);
  document.querySelector("#storage-summary-disks").textContent = disks.length ? confirmed + " / " + disks.length + " regolari" : "n.d.";
  document.querySelector("#storage-summary-raid").textContent = raid;
  const volumeStates = reportedVolumes ? reportedVolumes.map(volume => volume.availability)
    : mounts?.map(mount => mount.readonly ? "read-only" : "read-write");
  document.querySelector("#storage-summary-filesystems").textContent = volumeStates
    ? volumeStates.length ? volumeStates.filter(state => state === "read-write").length + " / " + volumeStates.length + " scrivibili"
      : "Nessuno montato"
    : "Non determinato";
  const temperatures = disks.filter(disk => disk.freshness === "fresh" && finite(disk.temperature_c)).map(disk => disk.temperature_c);
  const low = Math.min(...temperatures);
  const high = Math.max(...temperatures);
  document.querySelector("#storage-summary-temperatures").textContent = temperatures.length
    ? (low === high ? measurement(low, "°C") : format.format(low) + "–" + measurement(high, "°C")) : "n.d.";
  document.querySelector("#storage-energy-settings").hidden = !administrator;
  const policyLabel = document.querySelector("#storage-standby-policy");
  const policy = health?.timer_policy;
  const timer = ["30", "60", "90", "120"].includes(policy) ? policy + " minuti richiesti"
    : policy === "off" ? "Disattivazione richiesta"
      : policy === "default" ? "Impostazione del disco, intervallo non leggibile" : diskTimerStates.get(policy);
  policyLabel.hidden = !timer;
  policyLabel.textContent = timer ? "Timer ATA · " + timer : "";
  const cpu = health?.cpu_usage;
  smartCounters(smartTicks, [
    ["Controlli alimentazione",cpu?.power_probe_ticks],
    ["Letture SMART",cpu?.smart_acquisition_ticks],
    ["Cache e criteri",cpu?.cache_and_policy_ticks,true],
    ["Tick al secondo",cpu?.clock_ticks_per_second > 0 ? cpu.clock_ticks_per_second : null],
  ]);
  smartCpu.hidden = smartTicks.hidden;
  renderSmartTests(data);
  renderHardwareAlert(data.storage_alert);
  renderStorageProtection(data.storage_protection, data.uptime_seconds, hasHardwareAlert ? data.storage_alert.code : null);
  window.revivalDashboard.showSmartRaidContext?.(data);

  const revision = JSON.stringify([disks.map(({age, energy, energyActivityAge, energyIsFresh, ...disk}) => disk), empty, administrator]);
  if (revision === smartDiskRevision) {
    const cards = smartDiskList.querySelectorAll(".smart-disk");
    disks.forEach((disk, index) => renderSmartDiskMeta(cards[index], disk));
    showSelectedBay();
    return;
  }
  smartDiskRevision = revision;
  const state = new Map(Array.from(smartDiskList.querySelectorAll(".smart-disk"), node => [
    node.dataset.key, [node.querySelector(".smart-device-details")?.open, node.querySelector(".smart-window-changes")?.open],
  ]));
  const previous = Array.from(smartDiskList.querySelectorAll(".smart-disk"));
  const focusedControl = document.activeElement;
  const focused = focusedControl?.closest(".smart-disk");
  const controls = ".smart-disk h3, summary, input, .table-wrap, .smart-history-link";
  const controlList = focused?.querySelectorAll(controls);
  const controlIndex = controlList ? Array.from(controlList).indexOf(focusedControl) : -1;
  const offsets = focused ? Array.from(focused.querySelectorAll(".table-wrap"), node => [node.getAttribute("aria-label"), node.scrollLeft]) : [];
  const selection = focusedControl?.matches("input") ? [focusedControl.selectionStart, focusedControl.selectionEnd] : null;
  const items = disks.map(disk => smartDiskCard(disk, state.get(disk.key)?.[0] ?? false));
  for (const item of items) {
    const inner = item.querySelector(".smart-window-changes");
    if (inner) inner.open = state.get(item.dataset.key)?.[1] ?? false;
  }
  for (const bay of empty) items.push(element("p", "Baia " + bay.number + " · Libera", "smart-empty-bay"));
  if (!items.length) items.push(element("p", "Nessun disco dati rilevato.", "loading"));
  smartDiskList.replaceChildren(...items);
  if (focused) {
    const current = items.find(item => item.dataset.key === focused.dataset.key)
      ?? items[Math.min(previous.indexOf(focused), disks.length - 1)];
    const sameDisk = current?.dataset.key === focused.dataset.key;
    const candidate = sameDisk ? current.querySelectorAll(controls)[controlIndex] : null;
    const replacement = candidate?.matches(focusedControl.tagName) ? candidate
      : current?.querySelector(".smart-device-details > summary") ?? document.querySelector("#storage-smart-heading");
    replacement.focus({preventScroll: true});
    if (sameDisk) {
      for (const wrap of current.querySelectorAll(".table-wrap"))
        wrap.scrollLeft = offsets.find(([name]) => name === wrap.getAttribute("aria-label"))?.[1] ?? 0;
      if (selection && replacement.matches("input")) replacement.setSelectionRange(...selection);
    }
  }
  showSelectedBay();
}

function showSelectedBay() {
  const bay = currentRoute?.bay;
  let target;
  for (const disk of smartDiskList.querySelectorAll(".smart-disk")) {
    const selected = bay === Number(disk.dataset.bay);
    disk.toggleAttribute("data-selected", selected);
    if (selected) target = disk.querySelector("h3");
  }
  const notice = document.querySelector("#storage-bay-notice");
  notice.hidden = !bay || Boolean(target);
  notice.textContent = notice.hidden ? "" : `Baia ${bay} non presente nei dati disponibili.`;
  if (!bay || pendingBayFocus !== bay) return;
  if ([document.body, document.querySelector("#storage-heading")].includes(document.activeElement))
    (target ?? document.querySelector("#storage-smart-heading")).focus();
  pendingBayFocus = null;
}

const trendSection = document.querySelector("#smart-trends");
const trendList = document.querySelector("#smart-trend-list");
const smartAttributes = [
  ["temperature_c", "Temperatura", "°C"], ["reallocated_sectors", "Riallocati", ""],
  ["pending_sectors", "Pendenti", ""], ["uncorrectable_sectors", "Non correggibili", ""],
];
let trendRevision = "";

function smartValue(value, unit) {
  return finite(value) ? format.format(value) + (unit ? " " + unit : "") : "n.d.";
}

const smartDayFormat = new Intl.DateTimeFormat("it-IT", {dateStyle: "medium", timeZone: "UTC"});

function trendDate(seconds) {
  const date = timestamp(seconds);
  const time = element("time", smartDayFormat.format(date));
  time.dateTime = date.toISOString();
  return time;
}

function trendHistory(disk, open) {
  const details = element("details");
  details.dataset.disk = disk.name;
  details.open = open;
  const caption = element("summary", "Campioni datati");
  caption.setAttribute("aria-label", "Campioni datati · " + (disk.context || disk.name));
  const wrap = element("div", undefined, "table-wrap");
  wrap.tabIndex = 0;
  wrap.setAttribute("role", "region");
  wrap.setAttribute("aria-label", "Campioni SMART di " + disk.name);
  const table = element("table");
  const thead = element("thead");
  const headings = element("tr");
  for (const heading of ["Giorno UTC", ...smartAttributes.map(([, label]) => label)]) {
    const cell = element("th", heading);
    cell.scope = "col";
    headings.append(cell);
  }
  thead.append(headings);
  const tbody = element("tbody");
  for (const point of disk.points) {
    const row = element("tr");
    const when = element("th");
    when.scope = "row";
    when.append(trendDate(point.time));
    row.append(when, ...smartAttributes.map(([key, , unit]) => element("td", smartValue(point[key], unit))));
    tbody.append(row);
  }
  table.append(thead, tbody);
  wrap.append(table);
  const back = element("button", "Torna al disco", "button smart-history-back");
  back.type = "button";
  back.dataset.disk = disk.name;
  back.hidden = !disk.context;
  details.append(caption, wrap, back);
  return details;
}

function trendDisk(disk, open) {
  const section = element("article", undefined, "smart-trend");
  const heading = element("div", undefined, "smart-trend-heading");
  const latest = disk.points[0];
  heading.append(element("h3", disk.name));
  const windowLabel = element("p", undefined, "field-hint");
  windowLabel.append(disk.points.length === 1 ? "1 giorno · " : `${disk.points.length} giorni rilevati · `,
    trendDate(disk.points.at(-1).time));
  if (disk.points.length > 1) windowLabel.append(" – ", trendDate(latest.time));
  windowLabel.append(" UTC");
  const metrics = element("dl", undefined, "smart-trend-metrics");
  for (const [key, label, unit] of smartAttributes) {
    const value = latest[key];
    const baseline = disk.points.slice(1).find(point => finite(point[key]));
    const delta = finite(value) && baseline ? value - baseline[key] : null;
    const item = element("div");
    const measurement = element("dd", smartValue(value, unit));
    if (delta !== null) {
      const difference = element("small", (delta > 0 ? "+" : "") + smartValue(delta, unit));
      difference.className = "field-hint";
      difference.setAttribute("aria-label", "Variazione " + smartValue(delta, unit));
      measurement.append(" ", difference);
    }
    item.append(element("dt", label), measurement);
    metrics.append(item);
  }
  section.append(heading, windowLabel, metrics, trendHistory(disk, open));
  return section;
}

function storageTrends(data) {
  const sample = data.smart_trends;
  const disks = [];
  const links = Array.from(smartDiskList.querySelectorAll(".smart-history-link"));
  if (sample?.schema === 1 && Array.isArray(sample.disks)) {
    for (const disk of sample.disks.slice(0, 4)) {
      if (!/^sd[a-z]{1,3}$/.test(disk?.name) || !Array.isArray(disk.points)) continue;
      const points = disk.points.filter(point => timestamp(point?.time))
        .sort((first, second) => second.time - first.time).slice(0, 32).map(point => {
          const values = {time: point.time};
          for (const [key, , unit] of smartAttributes) {
            const value = point[key];
            values[key] = unit ? (finite(value) ? value : null)
              : (Number.isSafeInteger(value) && value >= 0 ? value : null);
          }
          return values;
        });
      if (points.length) {
        const origin = links.find(link => link.dataset.disk === disk.name)?.closest(".smart-disk");
        disks.push({name: disk.name, points, context: origin?.querySelector("h3").textContent});
      }
    }
  }
  const names = new Set(disks.map(disk => disk.name));
  for (const link of links) link.hidden = !names.has(link.dataset.disk);
  const focus = document.activeElement;
  const parent = focus?.closest("#smart-trend-list details");
  const previous = parent ? Array.from(trendList.querySelectorAll("details")) : [];
  trendSection.hidden = !disks.length;
  const revision = JSON.stringify(disks);
  if (revision === trendRevision) return;
  trendRevision = revision;
  const expanded = new Set(Array.from(trendList.querySelectorAll("details[open]"), node => node.dataset.disk));
  trendList.replaceChildren(...disks.map(disk => trendDisk(disk, expanded.has(disk.name))));
  if (parent) {
    const row = trendList.querySelector(`details[data-disk="${parent.dataset.disk}"]`)
      ?? trendList.querySelectorAll("details")[Math.min(previous.indexOf(parent), disks.length - 1)];
    const replacement = row?.querySelector(focus.matches("button") ? ".smart-history-back:not([hidden])" :
      focus.matches(".table-wrap") ? ".table-wrap" : "summary") ?? row?.querySelector("summary")
      ?? document.querySelector("#storage-smart-heading");
    replacement.focus({preventScroll: true});
    if (replacement.matches(".table-wrap")) replacement.scrollLeft = focus.scrollLeft;
  }
}

smartDiskList.addEventListener("click", event => {
  const link = event.target.closest(".smart-history-link");
  if (!link) return;
  const history = Array.from(trendList.querySelectorAll("details")).find(item => item.dataset.disk === link.dataset.disk);
  if (!history) return;
  history.open = true;
  history.querySelector("summary").focus();
});
trendList.addEventListener("click", event => {
  const back = event.target.closest(".smart-history-back");
  if (!back) return;
  const link = Array.from(smartDiskList.querySelectorAll(".smart-history-link"))
    .find(item => item.dataset.disk === back.dataset.disk);
  if (link) {
    back.closest("details").open = false;
    link.focus();
  }
});

Object.assign(window.revivalDashboard, {storageHealth, storageTrends});

// A BBL reservation is independent of SMART health and of the observed MD
// sector lists. Only a fresh server plan may authorize the confirmation UI.
window.revivalDashboard.bblPhases = Object.freeze({
  queued: "In coda", validating: "Verifica del RAID1", saving: "Salvataggio dei metadati",
  stopping: "Sospensione dei servizi", unmounting: "Smontaggio del volume",
  updating: "Aggiornamento dei metadati", verifying: "Controllo dei metadati",
  assembling: "Riassemblaggio del RAID1", restoring: "Ripristino dei servizi",
  prepared: "Abilitazione completata", partial: "Abilitazione incompleta",
});

(() => {
  const panel = document.querySelector("#smart-bbl");
  const field = name => panel.querySelector("#bbl-" + name);
  const state = field("state"), feedback = field("feedback");
  const refresh = field("refresh"), inspect = field("plan"), download = field("export");
  const help = field("help"), dialog = field("confirm"), form = field("form");
  const commit = field("commit"), backup = field("backup"), code = field("code");
  const phases = window.revivalDashboard.bblPhases;
  const labels = new Map([
    ["legacy", "Registro assente sul RAID1 esistente"],
    ["ready", "Registro disponibile su entrambe le copie"],
    ["mixed", "Configurazione diversa tra le copie. Chiedi assistenza."],
    ["risk", "RAID a rischio. Controlla le copie e il backup."],
    ["unsupported", "Configurazione non supportata"],
    ["unknown", "Disponibilità del registro da verificare"],
  ]);
  window.revivalDashboard.bblLabel = value => labels.get(value) ?? labels.get("unknown");
  const path = "/api/storage-layout";
  const marker = "revival.bbl-pending";
  let visible = false, watching, running = false;
  let request, timer, expiry, plan;
  const allowed = () => visible && administrator && canRead();
  const validId = id => typeof id === "string" && /^[0-9a-f]{32}$/.test(id);

  // Retain only the public job ID to resume the right job, never the confirmation.
  function watch(value) {
    watching = value;
    try {
      if (value) sessionStorage.setItem(marker, value);
      else sessionStorage.removeItem(marker);
    } catch { /* Still watch this tab if browser storage is unavailable. */ }
  }

  function controls() {
    refresh.disabled = !!request;
    download.disabled = inspect.disabled = !!request || running;
    commit.disabled = !plan || !backup.checked || code.value !== plan.confirmation;
  }

  function discard() {
    clearTimeout(expiry);
    plan = undefined;
    form.reset();
    field("code-label").textContent = field("target").textContent = "";
    if (dialog.open) {
      dialog.close();
      if (allowed()) inspect.focus({preventScroll: true});
    }
    controls();
  }

  function render(layout) {
    const {managed, job} = layout ?? {};
    state.dataset.status = labels.has(managed?.bbl) ? managed.bbl : "unknown";
    state.textContent = window.revivalDashboard.bblLabel(state.dataset.status);
    feedback.dataset.phase = "";
    download.hidden = managed?.bbl_export !== true;
    running = !!job && !["prepared", "partial"].includes(job.phase);
    const ours = job?.mode === "enable-bbl" && validId(job.id) && (!watching || job.id === watching);
    if (ours && Object.hasOwn(phases, job.phase)) {
      feedback.dataset.phase = job.phase;
      if (running) state.textContent = "Abilitazione in corso · Non spegnere il NAS";
      const problem = job.phase === "partial" ? "Conserva i metadati disponibili e chiedi assistenza." : "";
      const message = [phases[job.phase], job.message, problem].filter(Boolean).join(" · ");
      if (message !== feedback.textContent) feedback.textContent = message;
      watch(running ? job.id : null);
      if (running) timer = setTimeout(() => perform("status"), 4000);
    } else {
      feedback.textContent = watching ? "Esito non disponibile. Controlla il volume in Gestione RAID." :
        running ? "È in corso un’altra operazione di archiviazione." : "";
      watch(false);
    }
    controls();
  }

  function offer(result, snapshot, started) {
    if (result?.schema !== 1 || !labels.has(result.bbl))
      throw new Error("Risposta non valida. Aggiorna lo stato.");
    const managed = snapshot?.data.managed;
    const uuid = managed?.array_uuid;
    if (!snapshot || snapshot !== inventorySnapshot(false) || typeof uuid !== "string" ||
        !/^[0-9a-f]{8}(:[0-9a-f]{8}){3}$/.test(uuid) || result.array_uuid !== uuid)
      throw new Error("Piano non verificabile. Aggiorna lo stato.");
    state.dataset.status = result.bbl;
    state.textContent = labels.get(result.bbl);
    feedback.textContent = "";
    if (result.bbl !== "legacy" || !result.plan_id) {
      managed.bbl = result.bbl;
      feedback.textContent = result.message || (result.bbl === "legacy" ? "Abilitazione non disponibile." : "Verifica completata.");
      return;
    }
    const members = managed.members;
    if (result.mode !== "enable-bbl" || managed.state !== "mounted" || managed.integrity_pending ||
        result.partition_table !== "unchanged" || result.filesystem !== null ||
        !managed.filesystem_uuid || result.filesystem_uuid !== managed.filesystem_uuid ||
        !Array.isArray(members) || members.length !== 2 || members[0] === members[1] ||
        !Array.isArray(result.layout) || result.layout.length !== 2 ||
        !members.every(id => typeof id === "string" && /^[0-9a-f]{64}$/.test(id) &&
          result.layout.some(item => item?.disk === id && item.partition === 3 && item.role === "raid1-member")) ||
        !validId(result.plan_id) || typeof result.confirmation !== "string" || !/^[0-9a-f]{12}$/.test(result.confirmation) ||
        !Number.isInteger(result.expires_in) || result.expires_in < 1 || result.expires_in > 120)
      throw new Error("Piano non verificabile. Aggiorna lo stato.");
    managed.bbl = result.bbl;
    const deadline = started + result.expires_in * 1000;
    const remaining = Math.floor((deadline - performance.now()) / 1000);
    if (remaining < 1) throw new Error("Piano scaduto. Verifica di nuovo la compatibilità.");
    plan = {id: result.plan_id, confirmation: result.confirmation, deadline, snapshot};
    field("target").textContent = "Volume dati principale · UUID RAID " + uuid;
    field("code-label").textContent = "Per confermare entro " + remaining + " secondi digita " + result.confirmation;
    expiry = setTimeout(() => {
      discard();
      feedback.textContent = "Piano scaduto. Verifica di nuovo la compatibilità.";
    }, deadline - performance.now());
    dialog.showModal();
  }

  async function exportBackup(post) {
    const base64 = [];
    let id, parts;
    do {
      const part = base64.length;
      const reply = await post("inspect", {bbl_export: true, part});
      if (reply?.schema !== 1 || reply.part !== part || !validId(reply.id) ||
          !Number.isInteger(reply.parts) || reply.parts < 1 || reply.parts > 16 ||
          (part && (reply.id !== id || reply.parts !== parts)) ||
          typeof reply.data !== "string" || !reply.data.length || reply.data.length > 5464 ||
          !/^[A-Za-z0-9+/]+={0,2}$/.test(reply.data) || reply.data.length % 4)
        throw new Error("Backup incompleto o modificato. Nessun file scaricato.");
      const bytes = atob(reply.data);
      if (btoa(bytes) !== reply.data || bytes.length > 4096 || bytes.length % 512 ||
          (part + 1 < reply.parts && bytes.length !== 4096))
        throw new Error("Blocco del backup non valido. Nessun file scaricato.");
      ({id, parts} = reply);
      base64.push(reply.data);
      feedback.textContent = "Download metadati · " + base64.length + " di " + parts;
    } while (base64.length < parts);
    const file = new Blob([JSON.stringify({schema: 1, id, base64})], {type: "application/json"});
    const link = element("a");
    const url = URL.createObjectURL(file);
    link.href = url;
    link.download = "revival-bbl-" + id + ".json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    feedback.textContent = "Download avviato. Conserva il backup dei metadati in un luogo sicuro.";
  }

  async function perform(action, body) {
    if (!allowed() || request) return;
    clearTimeout(timer);
    const controller = new AbortController();
    request = controller;
    controls();
    const check = () => {
      if (!allowed() || controller !== request) throw new DOMException("Vista chiusa", "AbortError");
    };
    const post = async (name, data) => {
      check();
      const reply = await panelRequest(path + "?action=" + name, data, controller.signal);
      check();
      return reply;
    };
    try {
      if (action === "export") {
        feedback.dataset.phase = "";
        return await exportBackup(post);
      }
      if (action === "commit") {
        watch(body.plan_id);
        running = true;
        forgetBayInventory();
        feedback.textContent = "Invio della richiesta…";
        const result = await post("commit", body);
        if (result?.schema !== 1 || result.job?.mode !== "enable-bbl" || result.job.id !== body.plan_id || !Object.hasOwn(phases, result.job.phase))
          throw new Error("Risposta non verificabile.");
        if (!["prepared", "partial"].includes(result.job.phase)) return render(result);
      }
      if (!watching) feedback.textContent = "Lettura dell’inventario…";
      const data = await panelRequest(path, undefined, AbortSignal.any([controller.signal, AbortSignal.timeout(7000)]));
      check();
      if (data?.schema !== 1 || typeof data.revision !== "string" || !/^[0-9a-f]{64}$/.test(data.revision))
        throw new Error("Inventario non disponibile.");
      rememberRecoveryInventory(data);
      render(data);
      if (action === "plan" && !running) {
        feedback.dataset.phase = "";
        const snapshot = inventorySnapshot(false);
        feedback.textContent = "Verifica dei metadati in corso…";
        const started = performance.now();
        const result = await post("plan", {revision: data.revision, mode: "enable-bbl", disks: []});
        offer(result, snapshot, started);
      }
    } catch (error) {
      if (request !== controller || !allowed()) return;
      feedback.dataset.phase = "";
      if (action !== "export") {
        state.dataset.status = "unknown";
        state.textContent = labels.get("unknown");
        download.hidden = true;
        forgetBayInventory();
      }
      feedback.textContent = action === "commit" || watching ?
        "Esito da verificare. Aggiorna lo stato prima di intervenire." :
        error.status === 403 ? "Accesso amministrativo richiesto." :
        error.name === "TimeoutError" ? "Lettura scaduta. Aggiorna lo stato." :
        error.code === "managed_not_mounted" ? "Serve il volume dati principale montato con entrambi i dischi." :
        error.code === "managed_recovery_required" ? "Completa il recupero del volume prima di procedere." :
        error.code === "managed_tools_unavailable" ? "Strumenti di gestione del volume non disponibili." :
        error.message;
    } finally {
      if (request === controller) {
        request = undefined;
        controls();
      }
    }
  }

  function suspend() {
    clearTimeout(timer);
    request?.abort();
    request = undefined;
    discard();
    if (help.open) help.close();
  }

  function enter() {
    if (!allowed() || request || dialog.open) return;
    clearTimeout(timer);
    try {
      const id = sessionStorage.getItem(marker);
      if (validId(id)) watching = id;
    } catch { /* Optional hint. */ }
    if (watching) perform("status");
    else render(inventorySnapshot()?.data);
  }

  document.addEventListener("revival-view", ({detail}) => {
    suspend();
    visible = detail.view === "storage" && detail.page === "disks" && detail.administrator;
    panel.hidden = !visible;
    if (!detail.administrator) watch(false);
    if (visible) enter();
  });
  document.addEventListener("visibilitychange", () => { if (document.hidden) suspend(); });
  document.addEventListener("revival-session-paused", suspend);
  document.addEventListener("revival-session-ready", enter);
  field("help-open").addEventListener("click", event => {
    event.currentTarget.focus({preventScroll: true});
    help.showModal();
  });
  refresh.addEventListener("click", () => perform("status"));
  inspect.addEventListener("click", () => perform("plan"));
  download.addEventListener("click", () => perform("export"));
  field("cancel").addEventListener("click", discard);
  dialog.addEventListener("cancel", discard);
  form.addEventListener("input", controls);
  form.addEventListener("submit", event => {
    event.preventDefault();
    if (!allowed() || !dialog.open || !plan || !backup.checked || code.value !== plan.confirmation) return;
    if (plan.deadline <= performance.now() || plan.snapshot !== inventorySnapshot(false)) {
      discard();
      feedback.textContent = "Piano scaduto o inventario cambiato. Verifica di nuovo la compatibilità.";
      return;
    }
    const body = {plan_id: plan.id, confirmation: code.value, backup: true};
    discard();
    perform("commit", body);
  });
})();

// This module loads with storage. Earlier maintenance snapshots have no
// telemetry field and require neither an API call nor an administrative UI.
const renderSmartTests = (() => {
  const tests = document.querySelector("#smart-tests");
  const database = document.querySelector("#smart-db");
  const dialog = document.querySelector("#smart-admin-confirm");
  if (!tests || !database || !dialog) return () => {};
  const help = database.querySelector("dialog");
  const submit = dialog.querySelector(".primary");
  const update = database.querySelector("#smart-db-update");
  const restore = database.querySelector("#smart-db-restore");
  const version = database.querySelector("#smart-db-version");
  const status = database.querySelector("#smart-db-message");
  const message = tests.querySelector("#smart-test-message");
  const labels = new Map([["smart-long", "Test SMART esteso"], ["smart-short", "Test SMART breve"]]);
  const actions = new Map();
  const rows = new Map();
  const states = new Map([
    ["disabled", "Disabilitato"], ["scheduled", "Pianificato"], ["pending", "In attesa"],
    ["running", "In corso"], ["observing", "In attesa di verifica"], ["retry_wait", "In attesa di riprova"],
    ["attention", "Da verificare"], ["paused", "In pausa"],
  ]);
  const outcomes = new Map([["passed","Superato"], ["failed","Fallito"], ["interrupted","Interrotto"],
    ["unverified","Esito da verificare"]]);
  const reasons = new Map([
    ["standby","Disco in standby"], ["busy","Volume occupato"], ["load","Carico elevato"],
    ["network","Traffico di rete elevato"], ["identity","Identità da verificare"],
    ["storage_lock","Accesso allo storage in attesa"], ["storage_layout","Volume in preparazione"],
    ["storage_protection","Protezione del volume attiva"], ["protection_pending","Verifica protezioni in corso"],
    ["settling","In attesa di carico stabile"], ["clock","Orario da verificare"],
    ["unsupported","Test non supportato"], ["readonly","Scrittura sul volume da verificare"],
    ["disk_stats","Contatori dei dischi non disponibili"], ["disk_stalled","Operazioni sui dischi in attesa"],
    ["retry_cooldown","Attesa prima di riprovare"], ["retry_exhausted","Tentativi automatici esauriti"],
  ]);
  const api = "/api/storage-layout?action=";
  let active = false, queried = false, supported = false, pending = false, generation = 0, choice;
  const allowed = () => active && administrator && canRead() && !tests.hidden;
  const valid = value => Number.isSafeInteger(value) && value >= 0;
  const roleLabel = role => valid(role) && role < 4 ? "HDD " + (role + 1) : "";
  const time = seconds => valid(seconds) ? (seconds < 60 ? seconds + " s" : duration(seconds)) : "n.d.";
  const recommended = entry => valid(entry.recommended_minutes) && entry.recommended_minutes > 0
    ? time(60 * entry.recommended_minutes) : "n.d.";
  const interval = row => valid(row.duration_min_seconds) && valid(row.duration_max_seconds) &&
    row.duration_min_seconds <= row.duration_max_seconds && row.duration_max_seconds > 0;
  const measured = row => interval(row)
    ? [...new Set([time(row.duration_min_seconds), time(row.duration_max_seconds)])].join(" – ") : "n.d.";

  // History is already restricted to the same drive identity and test type
  // by the scheduler. Never combine roles or currently running observations.
  function estimate(t, history, now, done) {
    if (!timestamp(t.started) || now < t.started) return "";
    const prior = history.filter(row => row.role === t.role && row.result === "passed" &&
      row.started < t.started && interval(row));
    let lower, upper, source;
    if (prior.length) {
      lower = Math.min(...prior.map(row => row.duration_min_seconds));
      upper = Math.max(...prior.map(row => row.duration_max_seconds));
      source = "storico HDD";
    } else if (done >= 10 && done < 100 && t.observed > t.started) {
      // ATA reports in tenths. A constant pace within the adjacent tenths
      // is only an indicative range, never a successful completion.
      lower = 100 * (t.observed - t.started) / Math.min(100, done + 10);
      upper = 100 * (t.observed - t.started) / done;
      source = "ritmo indicativo";
    } else return "";
    const end = t.started + upper;
    if (!timestamp(end) || end <= now) return "In attesa di conferma";
    const start = Math.max(now, t.started + lower);
    const from = scheduleDate(start).replace(" UTC","");
    const to = scheduleDate(end);
    return from + " – " + (from.split(" ")[0] === to.split(" ")[0] ? to.slice(to.indexOf(" ") + 1) : to) +
      " · " + source;
  }

  function detail(row, sample, job, data, history) {
    const t = job.telemetry;
    const running = job.state === "running" && sample.status === "running" && sample.job === job.job;
    const phase = running ? "running" : job.paused === true ? "paused" : job.state === "running" ? "observing" : job.state;
    const info = row.querySelector(".smart-test-info");
    const {completed, total} = job.progress ?? {};
    const counted = valid(completed) && valid(total) && total > 0 && total <= 4 && total === sample.member_count &&
      completed <= total;
    const historic = ["disabled","scheduled"].includes(job.state);
    row.querySelector("h3").textContent = labels.get(job.job) + " · " + (states.get(phase) ?? "Stato non disponibile");
    row.querySelector(".smart-test-title span").textContent = counted
      ? (historic ? "Ultimo turno " : "Turno ") + completed + "/" + total + " superati" : "";
    const parts = [];
    if (running) {
      const now = timestamp(t.now) && valid(t.uptime_seconds) && finite(data.uptime_seconds) &&
        data.uptime_seconds >= t.uptime_seconds ? t.now + Math.floor(data.uptime_seconds - t.uptime_seconds) : null;
      const age = timestamp(t.observed) && t.observed <= now ? now - t.observed : null;
      const identified = valid(sample.member_count) && valid(t.role) && t.role < sample.member_count && roleLabel(t.role);
      const fresh = valid(age) && age <= 300 && identified;
      const disk = identified || "Disco da confermare";
      const done = fresh && valid(t.remaining_percent) && t.remaining_percent <= 100
        ? 100 - t.remaining_percent : null;
      const meter = element("div", undefined, "smart-test-meter");
      meter.append(element("strong", disk));
      if (done !== null && done < 100) {
        const bar = element("progress");
        bar.max = 100;
        bar.value = done;
        bar.setAttribute("aria-label", labels.get(job.job) + " su " + disk);
        meter.append(bar, element("strong", done + "%"));
      } else meter.append(element("span", done === 100 ? "Esito da confermare" : "Avanzamento non disponibile", "field-hint"));
      const metrics = element("dl", undefined, "smart-key-metrics");
      const finish = fresh ? estimate(t, history, now, done) : "";
      for (const [name,value] of [
        ["Trascorso", timestamp(t.started) && now >= t.started ? time(now - t.started) : "n.d."],
        ["Durata raccomandata", recommended(t)], ["Fine stimata", finish || "Dati insufficienti"],
        ["Temperatura", fresh && finite(t.temperature) ? measurement(t.temperature,"°C") :
          valid(age) && age > 300 ? "Campione scaduto" : "n.d."],
      ]) {
        const pair = element("div");
        pair.append(element("dt",name), element("dd",value));
        metrics.append(pair);
      }
      const fan = Array.isArray(data.sensors) && data.sensors.find(sensor => valid(sensor?.fan_rpm));
      const note = element("p", [valid(age) ? "Aggiornamento " + elapsedText(age) : "Campione assente",
        "Test interno al disco anche in assenza di I/O del NAS",
        data.storage_cooling_request === "full" ? "Raffreddamento massimo richiesto dalla protezione" :
          !fresh || !finite(t.temperature) ? "Raffreddamento cautelativo da verificare" : "",
        fan ? "Ventola misurata " + measurement(fan.fan_rpm,"RPM") : ""].filter(Boolean).join(" · "), "field-hint");
      if (!fresh) note.dataset.stale = "";
      parts.push(meter, metrics, note);
    }
    const notes = [];
    if (running && counted && valid(t.role) && t.role + 1 < total)
      notes.push(roleLabel(t.role + 1) + " in attesa dell’esito di " + roleLabel(t.role));
    if (job.paused === true && running) notes.push("Nuovi avvii sospesi. Il test continua nel disco.");
    if (!historic && counted && completed > 0 && completed < total && Array.isArray(job.members)) {
      job.members.slice(0,total).forEach((value,i) => {
        if (value !== "passed") return;
        const entry = timestamp(job.due) && history.find(item => item.role === i && item.result === "passed" &&
          item.started >= job.due && interval(item));
        notes.push(roleLabel(i) + " superato" + (entry ? " in " + measured(entry) : ""));
      });
      const next = job.members.findIndex(value => value === null || value === "pending");
      if (!running && next >= 0 && next < total) notes.push(roleLabel(next) + " in attesa");
      if (!running && phase === "paused") notes.push("Ripresa su richiesta, dopo verifica del turno e dei dischi");
      else if (!running && phase === "pending") notes.push("Ripresa dopo la verifica di identità e disponibilità del disco");
    }
    if (running && (job.reason === "slow_smart" || sample.reason === "slow_smart"))
      notes.push("Soglia di sorveglianza raggiunta (" + (job.job === "smart-long" ? "48 ore" : "45 minuti") + ")");
    else if (!historic && reasons.has(job.reason)) notes.push(reasons.get(job.reason));
    if (phase === "scheduled" && scheduleDate(job.next_appointment)) notes.push(scheduleDate(job.next_appointment));
    if (notes.length) parts.push(element("p", notes.join(" · "), "field-hint"));
    info.replaceChildren(...parts);
    const details = row.querySelector("details");
    details.hidden = history.length === 0;
    const revision = JSON.stringify(history);
    if (revision !== details.dataset.revision) {
      details.dataset.revision = revision;
      details.querySelector("summary").textContent = "Storico " + labels.get(job.job).replace("Test", "test");
      details.querySelector("div").replaceChildren(smartTable("Storico " + labels.get(job.job),
        ["Disco", "Avvio", "Esito", "Durata raccomandata", "Durata rilevata"],
        history.map(entry => [roleLabel(entry.role),scheduleDate(entry.started),
          outcomes.get(entry.result) ?? "Da verificare", recommended(entry), measured(entry)])));
    }
  }

  function controls() {
    for (const [button,action] of actions) {
      button.disabled = !action || pending || !supported || !allowed();
      button.hidden = !action || !administrator || !supported;
    }
  }

  function showDatabase(value) {
    const source = value?.source;
    // Only a positive reply from SMART-ADMIN enables any mutation, including
    // scheduler controls. SMART-CORE can be staged alone on a legacy broker.
    supported = value?.ok === true && ["builtin","updated"].includes(source) &&
      typeof value.available === "boolean" && typeof value.rollback === "boolean" && valid(value.revision);
    database.hidden = !supported || !administrator;
    if (!supported) {
      version.textContent = "Informazioni non disponibili";
      actions.delete(update);
      actions.delete(restore);
      update.hidden = restore.hidden = true;
      controls();
      return;
    }
    version.textContent = [source === "builtin" ? "Incorporato" : "Aggiornato",
      valid(value.revision) ? "Versione " + value.revision : "Versione non disponibile",
      scheduleDate(value.updated_at),
      valid(value.recognized) && valid(value.total) && value.recognized <= value.total && value.total > 0
        ? "Dischi riconosciuti " + value.recognized + "/" + value.total : "Riconoscimento dischi non disponibile",
      value.available === false ? "Aggiornamento non disponibile" : "",
    ].filter(Boolean).join(" · ");
    actions.set(update, value.available === true ? "smart-update" : null);
    actions.set(restore, value.rollback === true ? "smart-rollback" : null);
    controls();
  }

  async function loadDatabase() {
    if (!allowed() || queried || pending) return;
    queried = true;
    const token = generation;
    try {
      const result = await panelRequest(api + "smart-db");
      if (token === generation && allowed()) showDatabase(result);
    } catch {
      if (token === generation && allowed()) showDatabase(null);
    }
  }

  function confirmAction(button) {
    const action = actions.get(button);
    if (!allowed() || !supported || pending || !action || dialog.open || button.closest("[hidden]")) return;
    choice = {button, action};
    const pause = action.endsWith("-pause");
    const db = button === update || button === restore;
    dialog.querySelector("h3").textContent = db ? button.textContent + "?" :
      labels.get(action.slice(0, action.lastIndexOf("-"))) + " · " + (pause ? "Sospendere gli avvii?" : "Riprendere gli avvii?");
    dialog.querySelector("p").textContent = db
      ? (button === update ? "Il NAS userà Internet per scaricare il database. " : "") +
        "Il firmware dei dischi resta invariato. Non è necessario riavviare il NAS."
      : pause ? "La pausa riguarda i prossimi avvii. Un test già avviato continua nel disco."
        : "Il pianificatore controllerà disponibilità e identità dei dischi prima di avviare il prossimo test.";
    submit.textContent = button.textContent;
    button.focus({preventScroll:true});
    dialog.showModal();
  }

  submit.addEventListener("click", async () => {
    if (!dialog.open || !choice) return;
    const {button, action} = choice;
    dialog.close();
    if (!allowed() || !supported || pending || actions.get(button) !== action || button.closest("[hidden]")) return;
    pending = true;
    controls();
    const token = generation;
    const db = button === update || button === restore;
    const feedback = db ? status : message;
    if (!db) button.closest(".smart-test").querySelector(".smart-test-info").before(message);
    delete feedback.dataset.error;
    feedback.textContent = db ? "Operazione sul database in corso…" : "Salvataggio in corso…";
    try {
      const result = await panelRequest(api + action, {});
      if (result?.ok !== true) throw new Error();
      if (token !== generation || !allowed()) return;
      if (db) showDatabase(result);
      feedback.textContent = db ? "Operazione sul database completata." :
        "Richiesta registrata. Lo stato sarà confermato dal pianificatore.";
    } catch (error) {
      if (token !== generation || !allowed()) return;
      const operation = db ? "Operazione" : action.endsWith("-pause") ? "Pausa" : "Ripresa";
      const reason = error.status === 403 ? "Autorizzazione amministrativa richiesta." :
        error.code === "busy" ? "Servizio occupato. Riprova più tardi." :
        error.code === "schedule_unavailable" ? "Verifica il turno e l’identità dei dischi prima di riprovare." :
        "Verifica lo stato prima di riprovare.";
      feedback.dataset.error = "";
      feedback.textContent = operation + " non confermata. " + reason;
      feedback.scrollIntoView({block:"nearest"});
    } finally {
      pending = false;
      controls();
      loadDatabase();
    }
  });

  for (const button of [update, restore]) button.addEventListener("click", () => confirmAction(button));
  database.querySelector(".smart-help").addEventListener("click", event => {
    event.currentTarget.focus({preventScroll:true});
    help.showModal();
  });
  function reset() {
    generation++;
    active = queried = false;
    choice = null;
    dialog.close();
    help.close();
    status.textContent = message.textContent = "";
    tests.hidden = database.hidden = true;
    showDatabase(null);
  }
  document.addEventListener("revival-view", ({detail}) => {
    if (detail.view !== "storage" || detail.page !== "disks") reset();
  });
  document.addEventListener("revival-session-paused", reset);

  return data => {
    const sample = data.storage_maintenance;
    const jobs = sample?.schema === 1 && sample.volume === "primary" && Array.isArray(sample.jobs)
      ? sample.jobs.filter(job => labels.has(job?.job) && job.telemetry && typeof job.telemetry === "object") : [];
    if (!jobs.length) {
      if (active) reset();
      return;
    }
    active = true;
    tests.hidden = false;
    for (const [key,label] of labels) {
      const matches = jobs.filter(job => job.job === key);
      let row = rows.get(key);
      if (matches.length !== 1) {
        if (row) {
          row.hidden = true;
          actions.delete(row.querySelector("button"));
        }
        continue;
      }
      if (!row) {
        row = tests.querySelector("template").content.firstElementChild.cloneNode(true);
        const button = row.querySelector("button");
        button.addEventListener("click", () => confirmAction(button));
        rows.set(key,row);
        tests.append(row);
      }
      row.hidden = false;
      const job = matches[0];
      const button = row.querySelector("button");
      const history = job.telemetry.history;
      detail(row,sample,job,data,Array.isArray(history) ? history.filter(item => roleLabel(item?.role)) : []);
      // Mirror smart_admin's smart_primary guard. A published report
      // alone does not make another RAID level eligible for these actions.
      actions.set(button, sample.level === "raid1" && sample.member_count === 2 &&
        typeof job.paused === "boolean" && (job.enabled === true || job.paused)
        ? key + (job.paused ? "-resume" : "-pause") : null);
      button.textContent = job.paused ? "Riprendi avvii" : "Pausa avvii";
      button.setAttribute("aria-label",button.textContent + " · " + label);
    }
    if (choice && (choice.button.closest("[hidden]") || actions.get(choice.button) !== choice.action)) dialog.close();
    database.hidden = !administrator || !supported;
    controls();
    loadDatabase();
  };
})();
