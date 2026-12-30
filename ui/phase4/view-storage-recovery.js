const diskPowerStates = new Map([
  ["spinning", "In rotazione"], ["standby", "In standby"], ["unknown", "Sconosciuto"],
  ["host-suspended", "Controller in sospensione o transizione"],
]);
const diskTimerStates = new Map([
  ["default", "Impostazione del disco"], ["invalid", "Configurazione non valida"],
  ["pending", "In attesa del RAID"], ["standby", "Attende il risveglio"], ["unknown", "Stato disco incerto"],
  ["applied", "Comando accettato"], ["retry", "Nuovo tentativo previsto"], ["failed", "Applicazione non riuscita"],
]);
const diskEnergyModes = new Map([
  ["ata-native", "Timer ATA nativo"], ["disabled", "Timer ATA disattivato"],
  ["firmware-default", "Standby gestito dal disco"], ["unknown", "Modalità standby non determinata"],
]);
const smartRefreshStates = new Map([
  ["quiet", "Rinnovo SMART rinviato durante la quiete"], ["standby", "Rinnovo SMART rinviato durante lo standby"],
  ["power-unknown", "Rinnovo SMART rinviato per stato energetico incerto"],
  ["maintenance", "Rinnovo SMART rinviato per manutenzione"], ["failed", "Rinnovo SMART non riuscito"],
  ["timer-update", "Rinnovo SMART rinviato durante l’applicazione del timer"],
]);

const smartHealth = new Map([
  ["unknown", "Non determinato"], ["good", "Buono"], ["attention", "Attenzione"],
  ["degrading", "Degradamento"], ["critical", "Critico"],
]);
const smartFirmware = new Map([["passed", "Superato"], ["failed", "Fallito"], ["unknown", "Non determinato"]]);
const smartEvidence = new Map([
  ["firmware-failed", ["SMART fallito", "Il firmware segnala SMART fallito."]],
  ["firmware-failure-retained", ["Guasto SMART precedente", "Guasto SMART rilevato in precedenza. In attesa di due letture valide."]],
  ["oem-threshold", ["Soglia del produttore", "Un attributo ha raggiunto la soglia del produttore."]],
  ["oem-threshold-history", ["Soglia superata in precedenza", "Il disco segnala un precedente superamento della soglia SMART."]],
  ["pending-sectors", ["Settori pendenti", "Sono presenti settori instabili in attesa di verifica."]],
  ["uncorrectable-sectors", ["Settori non correggibili", "Sono presenti settori non correggibili."]],
  ["reallocated-sectors", ["Settori riallocati", "Il disco registra settori già riallocati."]],
  ["reallocation-increasing", ["Riallocazioni in aumento", "I settori riallocati sono aumentati."]],
  ["media-errors", ["Errori di lettura o scrittura", "Il disco riporta errori di lettura o scrittura non correggibili."]],
  ["end-to-end-errors", ["Errori di integrità", "Il disco segnala errori di integrità nel percorso dei dati."]],
  ["spin-retries", ["Tentativi di riavvio del motore", "Il disco registra tentativi di riavvio del motore."]],
  ["command-timeouts", ["Comandi scaduti", "Il disco registra comandi scaduti. Controlla gli eventi del controller."]],
  ["sata-crc", ["Errori SATA/CRC", "Il disco registra errori SATA/CRC. Controlla collegamento e backplane."]],
  ["sata-crc-historical", ["Errori SATA/CRC storici", "Il contatore SATA/CRC conserva errori precedenti del collegamento."]],
  ["scsi-timeouts", ["Timeout di I/O", "Il kernel ha registrato nuovi timeout del dispositivo."]],
  ["self-test-failed", ["Self-test fallito", "L’ultimo self-test registra un errore."]],
  ["self-test-incomplete", ["Self-test incompleto", "L’ultimo self-test è rimasto incompleto per causa incerta."]],
  ["self-test-log-errors", ["Errori nel registro dei self-test", "Il registro segnala errori che non si possono attribuire all’ultima prova."]],
  ["self-test-history", ["Errori precedenti nei self-test", "Una prova precedente ha registrato un errore."]],
  ["smart-log-errors", ["Errori nel registro SMART", "Il registro SMART contiene errori."]],
  ["smart-acquisition-incomplete", ["Campione incompleto", "Il campionamento SMART è incompleto."]],
  ["attributes-unavailable", ["Attributi indisponibili", "Il disco non ha fornito attributi SMART utilizzabili."]],
  ["temperature-high", ["Temperatura elevata", "La temperatura del disco richiede attenzione."]],
]);
const smartAttributeNames = new Map([
  [5, "Settori riallocati"], [9, "Ore di funzionamento"], [10, "Tentativi di avvio motore"],
  [12, "Cicli di accensione"], [184, "Errori end-to-end"], [187, "Errori non correggibili"],
  [188, "Timeout comandi"], [193, "Cicli parcheggio testine"], [194, "Temperatura"],
  [197, "Settori pendenti"], [198, "Non correggibili offline"], [199, "Errori SATA/CRC"],
]);
const bootRecoveryStages = new Map([
  ["waiting", "Verifiche di sicurezza"], ["protections", "In pausa per protezione"],
  ["resync", "Risincronizzazione automatica"], ["journal", "Ripristino del journal ext4"],
  ["mounting", "Verifica del montaggio"], ["services", "Riattivazione dei servizi"],
  ["complete", "Ripristino completato"], ["readonly", "Scrittura bloccata"],
  ["metadata", "Metadati RAID da verificare"], ["topology", "Configurazione RAID cambiata"],
  ["filesystem", "Filesystem da verificare"], ["journal_failed", "Ripristino del journal interrotto"],
  ["mount_failed", "Montaggio da verificare"], ["service_failed", "Servizi da verificare"],
  ["missing", "Membro assente o non identificato"],
]);

function bootRecoveryRows(records) {
  return Array.isArray(records) ? records.slice(0, 12).flatMap(item => {
    const pending = item?.phase === "resync" && item.md_confirmed === false;
    const stage = pending ? "Risincronizzazione da verificare" : bootRecoveryStages.get(item?.phase);
    const name = smartLabel(item?.name);
    if (!stage || !name || typeof item.message !== "string") return [];
    const tone = item.phase === "complete" ? "good" : item.active === true && item.phase !== "protections" && !pending ? "working" : "attention";
    const message = pending ? "Ultima fase registrata. Attendo un riscontro dal RAID." : item.message;
    return [{key: "boot:" + (item.volume ?? name), name, stage, tone, message,
      volume: item.volume, array: item.array_uuid, phase: item.phase, automatic: true, mdConfirmed: item.md_confirmed === true,
      measured: item.phase === "resync" && !pending,
      percent: item.percent, eta: item.eta_seconds}];
  }) : [];
}

function mdRecoveryRows(arrays, boot, measured = true) {
  return Array.isArray(arrays) ? arrays.slice(0, 24).flatMap(array => {
    const device = smartLabel(array?.device ?? array?.name);
    const action = array?.sync_action;
    if (!device || !["recover", "resync"].includes(action)) return [];
    if (action === "resync" && array.uuid && boot.some(row => row.array === array.uuid && row.mdConfirmed)) return [];
    return [{key: "md:" + (array.uuid ?? device), name: device, stage: raidActions.get(action), tone: "working",
      measured, percent: array.sync_progress?.percent, eta: array.sync_progress?.eta_seconds}];
  }) : [];
}

function renderRaidRecovery(container, rows) {
  const known = new Map(Array.from(container.children, node => [node.dataset.recovery, node]));
  const keys = new Set(rows.map(row => row.key));
  for (const [key, node] of known) if (!keys.has(key)) node.remove();
  for (const [index, row] of rows.entries()) {
    let node = known.get(row.key);
    if (!node) {
      node = element("article", undefined, "raid-recovery-row");
      node.dataset.recovery = row.key;
      const state = element("span");
      state.setAttribute("role", "status");
      const heading = element("h3");
      heading.append(state);
      node.append(heading, element("p", undefined, "raid-recovery-message"), element("p", undefined, "field-hint"), element("progress"),
        element("p", undefined, "raid-recovery-timing field-hint"));
    }
    if (container.children[index] !== node) container.insertBefore(node, container.children[index] ?? null);
    const [heading, message, access, progress, timing] = node.children;
    const state = heading.firstElementChild;
    const title = `${row.name} · ${row.stage}`;
    if (state.textContent !== title) state.textContent = title;
    node.dataset.tone = row.tone;
    const note = row.message || "";
    const body = row.automatic && row.tone !== "good" && row.phase !== "resync" ? `Recupero automatico all’avvio. ${note}` : note;
    if (message.textContent !== body) message.textContent = body;
    message.hidden = !body;
    access.hidden = !row.access;
    const accessText = row.access ? "Accesso rilevato · " + row.access : "";
    if (access.textContent !== accessText) access.textContent = accessText;
    const percent = row.measured && finite(row.percent) && row.percent >= 0 && row.percent <= 100;
    const estimate = row.measured && finite(row.eta) && row.eta > 0;
    progress.hidden = !percent;
    if (percent) {
      progress.max = 100;
      if (progress.value !== row.percent || !progress.hasAttribute("value")) progress.value = row.percent;
      progress.setAttribute("aria-label", `Avanzamento RAID · ${row.name}`);
    } else progress.removeAttribute("value");
    timing.hidden = !row.measured;
    const eta = estimate ? "Tempo residuo stimato " + (row.eta < 60 ? measurement(row.eta, "s") : duration(row.eta)) :
      row.percent === 100 ? "" : "Stima in attesa";
    const timingText = row.measured ? [percent ? measurement(row.percent, "%") : "Avanzamento non disponibile", eta].filter(Boolean).join(" · ") : "";
    if (timing.textContent !== timingText) timing.textContent = timingText;
  }
}

const raidRecoverySection = document.querySelector("#raid-recovery");
const raidRecoveryToolbar = element("div", undefined, "view-toolbar");
const raidRecoveryHeading = element("h2", "Recupero RAID");
raidRecoveryHeading.id = "raid-recovery-heading";
raidRecoveryHeading.tabIndex = -1;
raidRecoverySection.setAttribute("aria-labelledby", raidRecoveryHeading.id);
const raidRecoveryLink = element("a", "Apri Preparazione dischi", "button");
raidRecoveryLink.id = "raid-open-recovery";
raidRecoveryLink.href = "#storage/layout";
raidRecoveryLink.hidden = true;
raidRecoveryToolbar.append(raidRecoveryHeading, raidRecoveryLink);
const raidRecoveryFreshness = element("p", undefined, "field-hint");
raidRecoveryFreshness.id = "raid-recovery-freshness";
raidRecoveryFreshness.hidden = true;
const raidRecoveryItems = element("div");
raidRecoveryItems.id = "raid-recovery-list";
raidRecoverySection.append(raidRecoveryToolbar, raidRecoveryFreshness, raidRecoveryItems);

const smartRaidContext = document.querySelector("#smart-raid-recovery");
const smartRaidContextLabel = element("p");
smartRaidContextLabel.id = "smart-raid-recovery-label";
const smartRaidContextLink = element("a", "Volumi e RAID");
smartRaidContextLink.href = "#storage";
smartRaidContext.append(smartRaidContextLabel, smartRaidContextLink);


let recoveryMonitorRead;
let recoveryMonitorEntered = false;
let recoveryMonitorHint;
let recoveryMonitorRetry = 0;
let recoveryMonitorStale = false;
let recoveryMonitorFailures = 0;
let recoveryMonitorForbidden = false;

// Retain the identity map and dated external-disk snapshot, but age out
// mutable topology. Recovery scheduling uses the original receipt time.
function inventorySnapshot(recent = true) {
  const snapshot = storageResources.inventory;
  if (!administrator || !canRead() || !snapshot || snapshot.conflict || recoveryMonitorStale ||
      (recent && performance.now() - snapshot.at >= samplePeriod * 2)) return null;
  return snapshot;
}

function rememberRecoveryInventory(data) {
  // Display fields can disappear at unchanged revision (8192-byte response).
  // Replace the entire snapshot, including absent keys.
  if (!administrator || !canRead()) return;
  const base = observedStorage(latestSample);
  storageResources.inventory = {data, at:performance.now()};
  storageResources.reconcile(base);
  recoveryMonitorStale = false;
  recoveryMonitorFailures = recoveryMonitorRetry = 0;
  if (currentRoute?.view === "storage" && currentRoute.page === "volumes")
    queueMicrotask(() => showStorageBays());
}

function monitoredRecoveryArrays(data) {
  if (Array.isArray(data.storage_protection?.arrays) && data.storage_protection.arrays.length) return data.storage_protection.arrays.filter(Boolean)
    .map(array => ({...array, degraded: array.degraded ?? array.missing}));
  const raid = data.storage_health?.raid;
  const plain = Array.isArray(data.raid) ? data.raid.filter(Boolean) : [];
  return raid && storageAge(data) <= storageMaxAge ? [...plain, {...raid, name: "Volume dati principale"}] : plain;
}

function bootVolumeAccess(data, volume) {
  const primary = volume === "primary";
  if (!primary && (typeof volume !== "string" || !/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(volume))) return "";
  const path = primary ? "/srv/revival/data" : `/srv/revival/volumes/${volume}`;
  const mounts = Array.isArray(data.mounts) ? data.mounts : null;
  const mount = mounts?.find(item => item?.name === path);
  if (typeof mount?.readonly === "boolean") return storageAvailability.get(mount.readonly ? "read-only" : "read-write");
  if (primary && mounts && !mount) return storageAvailability.get("unmounted");
  const volumeRow = uniqueRow(inventorySnapshot()?.data.volumes, row => row?.id === volume);
  if (volumeRow && (volumeRow.pending || volumeRow.mounted !== true || volumeRow.mountpoint !== path))
    return storageAvailability.get(volumeRow.mounted === false ? "unmounted" : "unknown");
  const array = uniqueRow(inventorySnapshot()?.data.arrays, row =>
    volumeRow?.array_uuid && row?.uuid === volumeRow.array_uuid);
  // A boot record can precede assembly. A report for this unique volume
  // path describes access only, never membership, size or permissions.
  const reported = array ? storageResources.protectedMount(data,path,array.device) : protectionAt(data,path);
  return storageAvailability.get(reported?.availability) ?? storageAvailability.get("unknown");
}

function showRaidRecovery(data) {
  const layout = inventorySnapshot()?.data;
  const boot = bootRecoveryRows(layout?.boot_recovery).map(row => ({...row, access: bootVolumeAccess(data, row.volume)}));
  const md = layout && Array.isArray(layout.arrays)
    ? mdRecoveryRows(layout.arrays, boot)
    : mdRecoveryRows(monitoredRecoveryArrays(data), boot, false);
  const busy = layout?.job && !["prepared", "partial"].includes(layout.job.phase);
  const manual = (Array.isArray(layout?.recoveries) ? layout.recoveries : []).slice(0, 12).flatMap(item => {
    const name = smartLabel(item?.name);
    if (!name) return [];
    const options = busy ? [] : [item.assemble === true && "Assemblaggio in sola lettura", item.replace === true && "Sostituzione del membro",
      item.reconcile === true && "Verifica della sostituzione"].filter(Boolean);
    if (!options.length && item.replacement_pending !== true) return [];
    return [{key: "manual:" + item.array_uuid, name,
      stage: item.replacement_pending === true ? "Sostituzione registrata" : "Opzioni di recupero disponibili",
      message: options.join(" · "), tone: "attention", actionable: options.length > 0}];
  });
  const rejoins = (Array.isArray(layout?.arrays) ? layout.arrays : []).slice(0, 24).flatMap(array =>
    !busy && array?.rejoin === true && smartLabel(array.device) ? [{key: "rejoin:" + array.uuid, name: array.device,
      stage: "Reintegro del membro originale disponibile", tone: "attention", actionable: true}] : []);
  const rows = [...boot, ...md, ...manual, ...rejoins];
  const showLink = administrator && !recoveryMonitorStale && (boot.some(row => row.tone !== "good") || rows.some(row => row.actionable));
  const focused = document.activeElement === raidRecoveryLink;
  const stale = administrator && recoveryMonitorStale;
  raidRecoverySection.hidden = !rows.length && !stale;
  raidRecoveryLink.hidden = !showLink;
  if (focused && !showLink) (raidRecoverySection.hidden ? document.querySelector("#raid-heading") : raidRecoveryHeading).focus({preventScroll: true});
  raidRecoveryFreshness.hidden = !stale;
  raidRecoveryFreshness.textContent = !stale ? "" : layout ? "Stato del recupero non aggiornato · Ultima lettura disponibile" :
    "Stato del recupero non disponibile";
  renderRaidRecovery(raidRecoveryItems, rows);
}

function readRaidRecovery(data) {
  if (!administrator || !canRead() || recoveryMonitorRead || recoveryMonitorForbidden || performance.now() < recoveryMonitorRetry) return;
  const hint = monitoredRecoveryArrays(data).filter(array => array && (array.degraded > 0 ||
    ["degraded", "absent", "unavailable"].includes(array.state) || ["recover", "resync"].includes(array.sync_action)));
  const signature = JSON.stringify(hint.map(array => [array.name, array.degraded, array.state, array.sync_action]));
  const cached = storageResources.inventory?.data;
  const active = hint.some(array => ["recover", "resync"].includes(array.sync_action)) ||
    cached?.boot_recovery?.some?.(row => row.active === true) || cached?.arrays?.some?.(row => ["recover", "resync"].includes(row.sync_action));
  const now = performance.now();
  const sameHint = signature === recoveryMonitorHint;
  if (now - storageResources.inventory?.at < samplePeriod) {
    recoveryMonitorEntered = true;
    recoveryMonitorHint = signature;
    return;
  }
  if (sameHint && ((recoveryMonitorEntered && !active && !recoveryMonitorStale) || (!active && recoveryMonitorFailures >= 2))) return;
  if (!sameHint) recoveryMonitorFailures = 0;
  recoveryMonitorHint = signature;
  const controller = new AbortController();
  recoveryMonitorRead = controller;
  panelRequest("/api/storage-layout", undefined, AbortSignal.any([controller.signal, AbortSignal.timeout(7000)]))
    .then(status => {
      if (status?.schema !== 1 || typeof status.revision !== "string") throw new Error("Inventario non disponibile");
      if (controller.signal.aborted || recoveryMonitorRead !== controller) return;
      rememberRecoveryInventory(status);
      recoveryMonitorEntered = true;
      showRaidRecovery(latestSample ?? data);
    }).catch(error => {
      if (controller.signal.aborted || currentRoute?.page !== "volumes" || !administrator) return;
      if (error.status === 401 || error.status === 403) {
        forgetBayInventory();
        recoveryMonitorForbidden = true;
        recoveryMonitorStale = false;
        showRaidRecovery(latestSample ?? data);
        return;
      }
      recoveryMonitorStale = true;
      forgetBayInventory();
      recoveryMonitorFailures++;
      recoveryMonitorRetry = performance.now() + 30_000;
      showRaidRecovery(latestSample ?? data);
    }).finally(() => {
      if (recoveryMonitorRead === controller) recoveryMonitorRead = undefined;
    });
}

document.addEventListener("revival-view", ({detail}) => {
  if (!detail.administrator) {
    storageResources.inventory = currentBays = bayVersion = undefined;
    bayDestination = baySmartFocus = baySelection = undefined;
  }
  if (detail.view === "storage" && detail.page === "volumes" && detail.administrator) return;
  stopRecoveryMonitorRead();
  recoveryMonitorEntered = recoveryMonitorStale = recoveryMonitorForbidden = false;
  recoveryMonitorRetry = recoveryMonitorFailures = 0;
});

function stopRecoveryMonitorRead() {
  recoveryMonitorRead?.abort();
  recoveryMonitorRead = undefined;
}

document.addEventListener("revival-session-paused", stopRecoveryMonitorRead);
document.addEventListener("visibilitychange", () => { if (document.hidden) stopRecoveryMonitorRead(); });

function showSmartRaidContext(data) {
  const arrays = monitoredRecoveryArrays(data);
  const action = arrays.map(array => array?.sync_action).find(action => ["resync", "recover"].includes(action));
  const recovering = bootRecoveryRows(inventorySnapshot()?.data.boot_recovery).some(row => row.tone !== "good");
  const label = raidActions.get(action) ?? (recovering ? "Recupero RAID" :
    arrays.some(array => array && (array.degraded > 0 || array.state === "degraded")) ? "RAID degradato" : "");
  if (smartRaidContext.contains(document.activeElement) && !label) document.querySelector("#storage-smart-heading").focus({preventScroll: true});
  smartRaidContext.hidden = !label;
  smartRaidContextLabel.textContent = label;
}

Object.assign(window.revivalDashboard, {bootRecoveryRows, mdRecoveryRows, renderRaidRecovery,
  rememberRecoveryInventory, showRaidRecovery, readRaidRecovery, showSmartRaidContext});

// The chassis follows existing telemetry and inventory. Selections never serve
// as operands to the provisioning form or as evidence of a physical location.
const bayWords = new Map([
  ["empty", "Vuota"], ["unknown", "Sconosciuta"], ["unseen", "Nessun disco rilevato"], ["error", "Rilevamento non riuscito"],
  ["missing", "Membro mancante"], ["disk", "Disco rilevato"],
]);
let baySelection;
let baySmartFocus;
let bayDestination;
let bayVersion;


// A changed attachment invalidates the association even if the old disk
// subsequently returns. Never transfer an identity by sdX or by ATA alone.
storageResources.reconcile = ({observed}) => {
  const snapshot = storageResources.inventory;
  const rows = snapshot?.data?.disks;
  if (!Array.isArray(rows)) return;
  if (observed.some(d => d.ata_port && bayIdentity.test(d.identity) && rows.some(r =>
    r?.internal && r.smart_identity && r.port &&
    ((r.port === d.ata_port) !== (r.smart_identity === d.identity))))) {
    snapshot.conflict = true;
  }
};

function knownSataPort(identity, ata) {
  if (!ata || !bayIdentity.test(identity ?? "")) return null;
  const snapshot = inventorySnapshot(false);
  const rows = snapshot?.data?.disks?.filter?.(d =>
    d?.internal && (d.smart_identity === identity || d.port === ata));
  return rows?.length === 1 && rows[0].smart_identity === identity && rows[0].port === ata
    ? bayNumber(rows[0].sata_port) : null;
}

function uniqueRow(rows, test) {
  const hits = Array.isArray(rows) ? rows.filter(test) : [];
  return hits.length === 1 ? hits[0] : null;
}

// Protection uses kernel names (md1), mounts use /dev/md1. The host's
// evaluation time and generation are independent of inventory.revision.
function protectionAt(sample, path) {
  const {protection,at,evaluated,generation} = observedStorage(sample);
  const held = at === undefined ? 0 : (performance.now()-at)/1000;
  const age = sample?.uptime_seconds - evaluated;
  if (protection?.schema !== 1 || !counter(generation) || !counter(evaluated) ||
      !(age >= 0 && age + held <= storageMaxAge) || held > maxAge) return null;
  const row = uniqueRow(protection.volumes, v => v?.mountpoint === path);
  return typeof row?.device === "string" && row.device && ["read-only","read-write"].includes(row.availability) ? row : null;
}

storageResources.protectedMount = (sample, path, source) => {
  const row = protectionAt(sample,path);
  if (!row) return null;
  return source === "/dev/" + row.device.replace(/^\/dev\//,"") ? row : null;
};

// Mount statistics are already present in telemetry. Never manufacture usable
// space from disk sizes or associate a remounted device by its path alone.
function bayVolumeFacts(group, registry, managed, sample) {
  const volume = group.volumeId && uniqueRow(registry,row => row?.id === group.volumeId);
  const primary = group.primary && managed?.array_uuid && managed.array_uuid === group.uuid ? managed : null;
  const path = group.primary ? "/srv/revival/data" : volume?.mountpoint;
  if (volume?.pending) return {access:"Intervento incompleto"};
  if (volume?.mounted === false || primary?.state === "unmounted") return {access:"Non montato"};
  const facts = {access:storageAvailability.get(primary?.access) || (volume?.mounted ? "Montato" : "")};
  if (!path || !group.arrayName) return facts;
  const source = "/dev/" + group.arrayName;
  const mounts = (Array.isArray(sample?.mounts) ? sample.mounts : []).filter(row => row?.name === path);
  if (mounts.length && (mounts.length !== 1 || mounts[0].source !== source))
    return {access:"Accesso da verificare"};
  const mount = mounts[0];
  const report = storageResources.protectedMount(sample,path,source);
  if (!group.primary) {
    if (volume?.mounted !== true || path !== "/srv/revival/volumes/" + volume.id ||
        !group.mountedHere || !report) return facts;
    facts.access = storageAvailability.get(report.availability);
    facts.evaluated = sample.storage_protection.sample_uptime;
    if (Number.isInteger(report.used_percent) && report.used_percent >= 0 && report.used_percent <= 100)
      facts.space = {percent:report.used_percent};
  } else if (!mount) return facts;
  if (report && typeof mount?.readonly === "boolean" && mount.readonly !== (report.availability === "read-only"))
    return {access:"Accesso da verificare"};
  if (Array.isArray(report?.services))
    facts.dependencies = [...new Set(report.services.filter(id => volumeServices.has(id)))];
  if (!mount) return facts;
  if (typeof mount.readonly === "boolean") {
    const access = mount.readonly ? "read-only" : "read-write";
    if (primary?.access && primary.access !== access) return {access:"Accesso da verificare"};
    facts.access = storageAvailability.get(access);
    facts.manageShares = primary?.access === "read-write" && access === "read-write";
  }
  const {available_bytes: free, total_bytes: total} = mount;
  if (finite(total) && total > 0 && finite(free) && free >= 0 && free <= total) {
    facts.space = {free:bytes(free), total:bytes(total), percent:Math.round((1-free/total)*100)};
  }
  return facts;
}

function bayModel(sample, layout) {
  const {fresh,health,observed} = observedStorage(sample);
  const internal = Array.isArray(layout?.disks) ? layout.disks.filter(row => row?.internal === true) : [];
  // A compact response still attests the registry. Keep explicit telemetry
  // bays, but don't project layout membership or commands onto those disks.
  const positioned = observed.some(row => bayNumber(row.bay));
  const linked = positioned && observed.length === internal.length && observed.every(row =>
    bayIdentity.test(row.identity) && uniqueRow(observed,d => d.identity === row.identity) &&
    uniqueRow(internal,d => d.smart_identity === row.identity && (!bayNumber(d.bay) || d.bay === row.bay)));
  const fromLayout = internal.length && (!positioned || linked);
  const disks = (fromLayout ? internal : observed)
    .flatMap(row => {
      const match = bayDevice.exec(row?.device ?? row?.name ?? "");
      if (!match || match[2]) return [];
      const id = fromLayout ? row.id : row.identity;
      const stable = bayIdentity.test(id ?? "");
      const smartId = fromLayout ? row.smart_identity : id;
      const matches = bayIdentity.test(smartId ?? "") ? observed.filter(d => d.identity === smartId) : [];
      const sampleDisk = matches.length === 1 ? matches[0] : null;
      const readingAge = sample?.uptime_seconds - sampleDisk?.sampled_uptime_seconds;
      const recentReading = finite(sampleDisk?.sampled_uptime_seconds) && readingAge >= 0 &&
        readingAge <= storageMaxAge && !["stale","unavailable"].includes(sampleDisk?.diagnostics?.freshness);
      const smartKey = bayIdentity.test(smartId ?? "") && matches.length <= 1 ? smartId : null;
      const key = stable ? "disk:" + (smartKey ?? id) : "seen:" + match[1];
      return [{key, stable, id: stable ? id : null, smartId: smartKey,
        device: match[1], sata: bayNumber(row.sata_port) ?? (!layout ? knownSataPort(smartKey, row.ata_port) : null), bay: stable ? bayNumber(row.bay) ?? bayNumber(sampleDisk?.bay) : null, model: smartLabel(row.model),
        size: row.size_bytes ?? row.capacity_bytes, port: smartLabel(row.port ?? row.ata_port),
        health: recentReading ? sampleDisk?.diagnostics?.health : undefined, power: diskPowerStates.get(sampleDisk?.power_state),
        temp: recentReading ? sampleDisk?.temperature_c : null, history: Boolean(sampleDisk && sample?.smart_trends?.disks?.some?.(d => d.name === sampleDisk.name && d.points?.length)), protection: smartLabel(row.protection), raw: row, groups: [], roles: []}];
    });
  const duplicateIds = new Set(disks.filter((disk, i) => disks.findIndex(row => row.key === disk.key) !== i).map(disk => disk.key));
  for (const disk of disks) {
    if (duplicateIds.has(disk.key)) {
      disk.key = "seen:" + disk.device;
      disk.stable = false;
      disk.smartId = disk.id = disk.bay = null;
    }
  }

  const registry = Array.isArray(layout?.volumes) ? layout.volumes : [];
  const sources = layout ? layout.arrays : (sample?.storage_protection?.arrays ?? sample?.raid);
  const primary = Array.isArray(sample?.mounts) && sample.mounts.find(row => row?.name === "/srv/revival/data");
  const groups = (Array.isArray(sources) ? sources : []).slice(0, 24).flatMap(array => {
    const name = smartLabel(array?.device ?? array?.name).replace(/^\/dev\//, "");
    if (!/^md[0-9]+$/.test(name)) return [];
    const volume = uniqueRow(registry,row => row?.array_uuid && row.array_uuid === array.uuid);
    const mountedHere = volume && !layout.arrays_truncated && array.mounted === true && !array.mountpoints_truncated &&
      Array.isArray(array.mountpoints) && array.mountpoints.includes(volume.mountpoint) &&
      uniqueRow(sources,row => row?.uuid === array.uuid || row?.device === array.device) === array &&
      uniqueRow(registry,row => row?.id === volume.id || row?.mountpoint === volume.mountpoint) === volume;
    const isPrimary = layout ? (layout.managed?.array_uuid && layout.managed.array_uuid === array.uuid) ||
      array.mountpoints?.includes?.("/srv/revival/data") : primary?.source === "/dev/" + name;
    return [{key: "array:" + (smartLabel(array.uuid) || name), arrayName: name, uuid: array.uuid, primary: Boolean(isPrimary),
      state: arrayHealth.get(array.state), warning: bblWarning(array),
      name: isPrimary ? "Dati" : smartLabel(volume?.name) || name,
      mountedHere, volumeId: volume?.id, level: smartLabel(array.level).toUpperCase(), members: new Set(),
      missing: Number.isInteger(array.degraded) ? array.degraded : array.missing,
      partial: layout ? array.members_truncated === true || !Array.isArray(array.members) : true,
      recovery: array.rejoin === true || layout?.recoveries?.some?.(row => row.array_uuid === array.uuid),
      partitions: layout && Array.isArray(array.members) ? array.members.flatMap(row => {
        const part = bayDevice.exec(row?.device ?? "");
        const states = smartLabel(row?.state).split(",");
        const role = states.includes("faulty") ? "Guasto" : states.includes("spare") ? "Riserva" :
          states.includes("in_sync") ? "Sincronizzato" : states.includes("replacement") ? "Ricambio" : "Membro";
        return part ? [{disk:part[1], part:Number(part[2]) || null, role:raidLabel(role,bblWarning(row))}] : [];
      }) : []}];
  });
  // Registered volumes without an attested member device remain discoverable as
  // volumes. The registry's PARTUUID alone cannot be matched to a live disk here.
  for (const row of registry) {
    if (!row?.id || groups.some(group => group.volumeId === row.id)) continue;
    groups.push({key: "volume:" + row.id, name: smartLabel(row.name) || "Volume registrato",
      level: row.level === "single" ? "Disco singolo" : smartLabel(row.level).toUpperCase(),
      volumeId: row.id, members: new Set(), partial: true, partitions: []});
  }
  for (const [index, group] of groups.entries()) {
    group.mark = index < 26 ? String.fromCharCode(65 + index) : "V" + (index + 1);
    group.tone = String(index % 6);
    Object.assign(group, bayVolumeFacts(group, registry, layout?.managed, sample));
    for (const disk of disks) {
      // Only a partition from this inventory may join an MD member. Never
      // resolve a path from another snapshot, nor translate an MD slot to bay.
      const parts = group.partitions.filter(row => row.disk === disk.device &&
        (row.part === null || disk.raw.partitions?.some?.(part => part.number === row.part)));
      if (layout ? fromLayout && parts.length : disk.raw.raid_membership === group.arrayName) {
        disk.groups.push(group);
        group.members.add(disk.key);
        if (parts.length) disk.roles.push(...parts.map(row => ({mark:group.mark,part:row.part,role:row.role})));
      }
    }
  }
  const {slots, byPort} = resourceSlots(disks, Array.isArray(layout?.bays) ? layout.bays : health?.bays);
  return {slots, groups, disks, layout, fresh, byPort,
    unknown: disks.filter(disk => !slots.some(slot => slot.disk === disk)),
    external: layout?.disks?.some?.(disk => disk.internal === false) === true};
}

function bayLink(label, href) {
  const link = element("a", label, "button");
  link.href = href;
  return link;
}

function bayButton(label, handler, className = "button") {
  const button = element("button", label, className);
  button.type = "button";
  button.addEventListener("click", handler);
  return button;
}

const bayWorkspace = element("section", undefined, "bay-workspace");
const bayHeading = element("h2", "Dischi");
bayHeading.id = "bay-workspace-heading";
bayHeading.tabIndex = -1;
bayWorkspace.setAttribute("aria-labelledby", bayHeading.id);
const baySummary = element("p", undefined, "field-hint");
const bayTop = element("div", undefined, "bay-workspace-header");
const bayFirstVolume = bayLink("Crea il primo volume", "#storage/layout");
bayFirstVolume.classList.add("primary");
bayFirstVolume.hidden = true;
function focusBaySetup(event) {
  event.preventDefault();
  if (currentRoute?.view !== "layout") return openLayout({setup:true});
  const heading = document.querySelector("#layout-options-heading");
  if (heading && !heading.closest("[hidden]")) {heading.tabIndex = -1; heading.focus();}
}
bayFirstVolume.addEventListener("click", focusBaySetup);
bayTop.append(bayHeading, baySummary, bayFirstVolume);
const bayFigure = element("div", undefined, "bay-figure");
const bayChassis = element("div", undefined, "bay-chassis");
const bayConsole = element("div", undefined, "bay-console");
bayConsole.setAttribute("aria-hidden", "true");
bayConsole.append(element("span", "QNAP"), element("i"), element("b"));
const bayRail = element("div", undefined, "bay-rail");
bayRail.setAttribute("aria-hidden", "true");
const bayButtons = element("div", undefined, "bay-buttons");
const bayBandRows = element("div", undefined, "bay-band-rows");
const bayMapNote = element("p", undefined, "field-hint bay-map-note");
const bayTextRows = element("div", undefined, "bay-text-rows");
bayChassis.append(bayConsole, bayRail, bayButtons);
const baySwitch = bayButton("Vista elenco", () => {
  const list = bayTextRows.hidden;
  bayTextRows.hidden = !list;
  bayChassis.hidden = bayBandRows.hidden = list;
  baySwitch.textContent = list ? "Vista frontale" : "Vista elenco";
});
bayTextRows.hidden = true;
bayTop.append(baySwitch);
bayFigure.append(bayChassis,bayBandRows,bayTextRows,bayMapNote);
const bayDetails = element("section", undefined, "bay-detail");
bayDetails.id = "bay-detail";
bayDetails.setAttribute("aria-label", "Dettaglio selezione");
const bayGrid = element("div", undefined, "bay-grid");
bayGrid.append(bayFigure,bayDetails);
const bayVolumes = element("div", undefined, "bay-volumes");
const bayVolumeHeading = element("h3", "Volumi");
const bayVolumeRows = element("div");
bayVolumes.append(bayVolumeHeading,bayVolumeRows);
const bayLive = element("p", undefined, "visually-hidden");
bayLive.setAttribute("role", "status");
bayWorkspace.append(bayTop,bayGrid,bayVolumes,bayLive);
let currentBays;

function bayName(row) {
  return row.name || (row.number ? "Baia " + row.number : row.disk.port.toUpperCase() || "ID " + (row.disk.id?.slice(-6) ?? row.disk.device));
}

function bayRow(disk) {
  return [disk.model || "Disco", disk.id ? "ID " + (disk.smartId ?? disk.id).slice(-8) : "Identità stabile non disponibile",
    disk.size ? bytes(disk.size) : ""].filter(Boolean).join(" · ");
}

function bayPick(key) {
  baySelection = key;
  updateBaySelection();
}

for (const n of [1,2,3,4]) {
  const number = element("span", String(n), "bay-number");
  const detail = element("span", undefined, "bay-size");
  const grill = element("span", undefined, "bay-grill");
  const handle = element("span", undefined, "bay-handle");
  grill.setAttribute("aria-hidden","true");
  handle.setAttribute("aria-hidden","true");
  const button = bayButton(undefined, () => bayPick(currentBays.display[n-1].key), "bay-tower");
  button.setAttribute("aria-controls","bay-detail");
  button.setAttribute("aria-pressed","false");
  button.append(number,grill,handle,detail);
  bayButtons.append(button);
}

function showBaySmart(disk, history) {
  baySmartFocus = {id: disk.smartId, history};
  if (currentRoute.page === "disks") focusBaySmart();
  else location.hash = "#storage/disks";
}

function focusBaySmart() {
  if (!baySmartFocus || currentRoute?.page !== "disks") return;
  const {id,history} = baySmartFocus;
  baySmartFocus = undefined;
  const card = [...smartDiskList.querySelectorAll(".smart-disk")].find(node => node.dataset.key === id);
  const link = card?.querySelector(".smart-history-link:not([hidden])");
  if (history && link) link.click();
  else if (card) {
    card.querySelector("h3").focus();
  } else document.querySelector("#storage-smart-heading").focus();
}

// Resolve only after the layout renderer has accepted its own inventory.
function openLayout(target) {
  bayDestination = target;
  if (currentRoute.view !== "layout") location.hash = "#storage/layout";
  else focusLayout();
}

function focusLayout() {
  const snapshot = inventorySnapshot();
  if (!bayDestination || currentRoute.view !== "layout" || !snapshot) return;
  const target = bayDestination;
  bayDestination = undefined;
  const {disks,groups,layout} = bayModel(latestSample, snapshot.data);
  const disk = disks.find(d => d.raw.internal === true && d.key === target.disk);
  const group = groups.find(g => target.uuid ? g.uuid === target.uuid :
    target.volumeId ? g.volumeId === target.volumeId : target.arrayName && g.arrayName === target.arrayName);
  let node;
  if (target.setup) node = document.querySelector("#layout-options-heading");
  else if (disk) {
    if (target.inspect) {
      if (window.revivalDashboard.inspectStorageDisk?.(disk.id)) return;
    } else if (canConfigure(disk, layout)) node = document.querySelector("#layout-options-heading");
    node ??= [...document.querySelectorAll("[data-inspect-disk]")].find(b => b.dataset.inspectDisk === disk.id);
  } else if (group) {
    if (group.recovery) node = [...document.querySelectorAll(".layout-recovery-action")].find(n => n.dataset.recoveryArray === group.uuid)
      ?? document.querySelector("#layout-recovery:not([hidden]) #layout-recovery-heading");
    else if (group.volumeId) node = [...document.querySelectorAll("#layout-registered-volumes [data-volume-id]")]
      .find(row => row.dataset.volumeId === group.volumeId)?.querySelector("h3");
    else if (group.primary) node = document.querySelector("#layout-existing:not([hidden]) #layout-existing-heading");
    node ??= [...document.querySelectorAll(".layout-array")].find(n => n.dataset.array === group.uuid)?.querySelector("summary");
  }
  if (!node || node.closest("[hidden]") || node.disabled) {
    node = document.querySelector("#layout-message");
    node.textContent = "Controlla l’inventario aggiornato prima di continuare.";
  }
  if (node.tabIndex < 0) node.tabIndex = -1;
  node.focus();
  node.scrollIntoView({block:"center"});
}

function canConfigure(disk, layout = currentBays.layout) {
  return disk.raw.internal === true && !disk.groups.length && layout?.choices?.some(c => c.available &&
    (c.candidates ?? layout.candidate_sets?.[c.candidate_set])?.includes(disk.id));
}

function manageButton(group) {
  return bayButton(group.recovery ? "Recupero RAID" : "Gestisci volume", () => openLayout(group), "button primary");
}

function bayActionsForDisk(disk) {
  const actions = element("div", undefined, "bay-actions");
  if (identifyTarget(disk))
    actions.append(bayButton("Identifica disco", () => openIdentification(disk)));
  if (disk.smartId && disk.stable) {
    actions.append(bayButton("SMART", () => showBaySmart(disk,false)));
    if (disk.history) actions.append(bayButton("Storico SMART", () => showBaySmart(disk,true)));
  }
  if (administrator && routeAvailable(routes.get("storage/layout")) && disk.stable && (!currentBays.layout || disk.raw.internal === true)) {
    if (disk.groups.length === 1) actions.prepend(manageButton(disk.groups[0]));
    else if (disk.groups.length > 1) {
      for (const group of disk.groups) {
        const button = bayButton("Gestisci " + group.mark + " · " + group.name, () => openLayout(group));
        actions.append(button);
      }
    } else if (!currentBays.layout) actions.prepend(bayLink("Gestione RAID","#storage/layout"));
    else if (canConfigure(disk))
      actions.prepend(bayButton("Configura disco", () => openLayout({disk:disk.key}), "button primary"));
    actions.append(bayButton("Esamina disco", () => openLayout({disk:disk.key, inspect:true})));
  }
  return actions;
}

function updateBaySelection() {
  const {slots, disks, groups} = currentBays;
  const disk = disks.find(row => row.key === baySelection);
  const volume = groups.find(row => row.key === baySelection);
  const slot = slots.find(row => row.key === baySelection);
  const associations = new Set(disk?.groups.flatMap(group => [...group.members]) ?? volume?.members);
  for (const [index, row] of currentBays.display.entries()) {
    const button = bayButtons.children[index];
    const name = bayName(row);
    button.firstChild.textContent = row.name || row.number || name;
    button.dataset.tone = row.disk?.groups[0]?.tone ?? (row.disk ? "2" : "");
    const label = row.disk ? [...row.disk.groups.map(group => group.mark + " " + group.name), row.disk.size ? bytes(row.disk.size) : ""]
      .filter(Boolean).join(" · ") : bayWords.get(row.state);
    button.dataset.state = row.state;
    button.setAttribute("aria-pressed", String(baySelection === row.key));
    button.classList.toggle("bay-associated", baySelection !== row.key && associations.has(row.key));
    button.lastElementChild.textContent = row.disk && !row.disk.size ? "Disco" : row.disk ? bytes(row.disk.size) : row.state === "unseen" ? "—" : bayWords.get(row.state);
    button.setAttribute("aria-label", [name, row.disk?.model, label || bayWords.get(row.state),
      baySelection !== row.key && associations.has(row.key) ? "Membro associato" : ""].filter(Boolean).join(", "));
  }
  for (const button of bayWorkspace.querySelectorAll("[data-bay-key]")) {
    button.setAttribute("aria-pressed", String(button.dataset.bayKey === baySelection));
    button.classList.toggle("bay-associated", button.dataset.bayKey !== baySelection && associations.has(button.dataset.bayKey));
  }

  const title = element("h3", disk?.model || volume?.name || (slot ? bayName(slot) : "Seleziona un disco"));
  const label = disk ? (slot ? bayName(slot) : disk.port.toUpperCase() || "Disco") : volume ? "Volume" : slot ? "Porta" : "Archiviazione";
  const kicker = element("p",label,"bay-kicker");
  if (smartHealth.has(disk?.health)) {
    const badge = element("span","SMART · " + smartHealth.get(disk.health),"bay-health");
    badge.dataset.health = disk.health;
    kicker.append(badge);
  }
  const parts = [kicker,title];
  if (disk) {
    parts.push(element("p", disk.groups.length ? disk.groups.map(g => [g.mark, g.name, g.level].filter(Boolean).join(" · ")).join(" / ") :
      canConfigure(disk) ? "Disponibile" : "Nessun RAID rilevato", "bay-role"));
    const facts = [["Identità",disk.id ? "…"+(disk.smartId ?? disk.id).slice(-8) : "Non disponibile"],["Capacità",disk.size ? bytes(disk.size) : noData],
      ["Temperatura",finite(disk.temp) ? measurement(disk.temp,"°C") : noData],["Alimentazione",disk.power || noData]];
    if (disk.roles.length) facts.push(["RAID",disk.roles.map(row =>
      [row.mark,row.part ? "Part. " + row.part : "",row.role].filter(Boolean).join(" · ")).join(" / ")]);
    const dl = element("dl");
    for (const [name,value] of facts) {
      const row = element("div");
      row.append(element("dt",name),element("dd",value));
      dl.append(row);
    }
    parts.push(dl);
    if (!disk.groups.length && disk.protection) parts.push(element("p","Disco protetto. Controlla le partizioni in Gestione RAID.","field-hint"));
    else if (!disk.groups.length && !canConfigure(disk) && currentBays.layout?.choices?.some(choice =>
      choice.mode === "single-ext4" && choice.available === false && choice.reason === "existing_data_policy")) {
      parts.push(element("p","Con il volume dati già configurato, un disco singolo non può diventare un volume indipendente. Per un altro RAID servono almeno due dischi liberi.","field-hint"));
    }
    parts.push(bayActionsForDisk(disk));
  } else if (volume) {
    parts.push(element("p",[volume.level,volume.access,volume.warning,volume.missing > 0 ? volume.missing + " mancanti" : "",
      volume.partial ? "Elenco dischi parziale" : ""].filter(Boolean).join(" · "),"bay-role"));
    if (volume.evaluated !== undefined) {
      const age = latestSample.uptime_seconds - volume.evaluated;
      parts.push(element("p","Verifica delle protezioni · " + elapsedText(age),"field-hint bay-evaluation"));
    }
    if (volume.dependencies?.length)
      parts.push(element("p","Servizi associati · " + volume.dependencies.map(id => volumeServices.get(id)).join(", "),"field-hint"));
    for (const row of currentBays.display.filter(row => volume.members.has(row.key))) {
      parts.push(bayButton(bayName(row) + " · " + bayRow(row.disk), () => bayPick(row.key), "bay-list-button"));
    }
    const actions = element("div",undefined,"bay-actions");
    if (administrator && routeAvailable(routes.get("storage/layout"))) {
      actions.append(manageButton(volume));
      if (volume.primary && volume.space && routeAvailable(routes.get("files")))
        actions.append(bayLink("Esplora file","#files"));
      if (volume.manageShares && routeAvailable(routes.get("share-permissions")))
        actions.append(bayLink("Permessi per cartella","#share-permissions"));
    }
    parts.push(actions);
  } else if (slot) {
    parts.push(element("p",bayWords.get(slot.state),"bay-role"));
    const notes = {unseen:"Il NAS non rileva un disco su questa porta.", empty:"Inserisci un disco compatibile e rileggi l’inventario.", error:"Rileggi l’inventario e verifica il collegamento.",
      missing:"Verifica il collegamento prima di scegliere un ricambio.", unknown:"Il NAS non riconosce la posizione del disco."};
    parts.push(element("p",notes[slot.state],"field-hint"));
    if (slot.state === "missing" && administrator) parts.push(bayLink("Opzioni di recupero","#storage/layout"));
  }
  bayDetails.hidden = !currentBays.display.length && !volume;
  const live = [label,title.textContent,disk?.groups.map(group => group.name).join(", ")].filter(Boolean).join(" · ");
  if (bayLive.textContent !== live) bayLive.textContent = live;
  const actionFocus = bayDetails.contains(document.activeElement) ? document.activeElement.textContent : null;
  bayDetails.replaceChildren(...parts);
  if (actionFocus) {
    const replacement = [...bayDetails.querySelectorAll("button,a")].find(node => node.textContent === actionFocus);
    (replacement ?? bayHeading).focus({preventScroll:true});
  }
}

function showStorageBays(sample = latestSample) {
  if (currentRoute?.view !== "storage" || currentRoute.page !== "volumes") return;
  identifyGuide.hidden = !administrator;
  checkIdentification();
  const host = document.querySelector("#storage-bays-volumes");
  if (bayWorkspace.parentElement !== host) host.append(bayWorkspace);
  observedStorage(sample);
  const data = inventorySnapshot()?.data;
  const layout = data?.disks?.some?.(row => row?.internal) || data?.volumes?.length || data?.arrays?.length ? data : null;
  const state = bayModel(sample,layout);
  const firstVolume = administrator && layout?.choices?.some?.(row =>
    row.mode === "create-primary-raid1" && row.available === true);
  bayFirstVolume.hidden = !firstVolume;
  // Preserve focus and scrolling across telemetry when the visible facts agree.
  const signature = JSON.stringify([layout?.revision,inventorySnapshot(false)?.data.identify_ports,state.slots.map(({number,state,key}) => [number,state,key]),
    state.disks.map(({raw,groups,...rest}) => [rest,groups.map(group => group.key)]),
    state.groups.map(({members,partitions,...rest}) => [rest,[...members]]),state.external,Boolean(layout),state.fresh,layout?.job?.phase,
    state.disks.map(disk => Boolean(canConfigure(disk,layout))),layout?.choices?.find(row => row.mode === "single-ext4")?.reason]);
  if (signature === bayVersion) {
    const label = bayDetails.querySelector(".bay-evaluation");
    const selected = state.groups.find(group => group.key === baySelection);
    if (label && selected?.evaluated !== undefined)
      label.textContent = "Verifica delle protezioni · " + elapsedText(sample.uptime_seconds - selected.evaluated);
    return;
  }
  const focus = document.activeElement;
  const focusedKey = focus?.dataset?.bayKey;
  bayVersion = signature;
  currentBays = state;
  if (baySelection && !state.slots.some(row => row.key === baySelection) &&
      !state.disks.some(row => row.key === baySelection) && !state.groups.some(row => row.key === baySelection))
    baySelection = undefined;
  if (baySelection?.startsWith("seen:")) baySelection = undefined;
  baySummary.textContent = state.disks.length || state.fresh || layout ?
    state.disks.length + (state.disks.length === 1 ? " disco rilevato" : " dischi rilevati") : "Inventario in attesa";
  const logical = state.slots.every(row => row.state === "unknown");
  state.display = logical ? [] : [...state.slots];
  state.display.push(...state.unknown.map(disk => ({key:disk.key,state:"disk",disk})));
  while (bayButtons.children.length < state.display.length) {
    const index = bayButtons.children.length;
    const button = bayButtons.firstChild.cloneNode(true);
    button.addEventListener("click", () => bayPick(currentBays.display[index].key));
    bayButtons.append(button);
  }
  [...bayButtons.children].forEach((button,i) => button.hidden = i >= state.display.length);
  bayButtons.classList.toggle("logical",logical);
  bayHeading.textContent = state.byPort ? "Porte SATA" : logical ? "Dischi" : "Baie";
  bayButtons.classList.toggle("by-port",state.byPort);
  baySwitch.hidden = !state.display.length;
  bayChassis.hidden = bayBandRows.hidden = !state.display.length || !bayTextRows.hidden;
  bayMapNote.textContent = !state.display.length ? state.fresh || layout ? "Nessun disco interno rilevato." : "Lettura dischi…" :
    state.unknown.length ? "Posizione nei vassoi sconosciuta." : "";
  bayMapNote.hidden = !bayMapNote.textContent;
  bayConsole.querySelector("i").textContent = "REVIVAL OS\n" +
    (state.groups.some(g => g.missing > 0) ? "RAID DEGRADATO" : state.groups.map(g => g.level).join(" + ") || "SATA");
  if (!baySelection && !bayWorkspace.contains(focus))
    baySelection = state.display.find(row => row.disk?.stable)?.key ?? state.groups[0]?.key;
  const bands = [];
  for (const group of state.groups) {
    const positions = state.slots.filter(slot => slot.disk && group.members.has(slot.disk.key)).map(slot => slot.number);
    if (!positions.length) continue;
    const line = element("div",undefined,"bay-band-line");
    // Run-length grouping. A and A in bays 1 and 3 never span bay 2.
    for (const start of positions.filter(number => !positions.includes(number-1))) {
      let span = 1;
      while (positions.includes(start+span)) span++;
      const band = element("span",[group.mark,group.name,group.level].filter(Boolean).join(" · "),"bay-band");
      band.dataset.start = String(start);
      band.dataset.span = String(span);
      band.dataset.tone = group.tone;
      line.append(band);
    }
    bands.push(line);
  }
  if (!logical) {
    const line = element("div",undefined,"bay-band-line");
    for (const slot of state.slots) {
      if (slot.disk?.groups.length) continue;
      const band = element("span",slot.disk ? canConfigure(slot.disk) ? "Disponibile" : "Disco" :
        slot.state === "unseen" ? "—" : bayWords.get(slot.state),"bay-label");
      band.dataset.start = String(slot.number);
      if (slot.disk) band.dataset.tone = "2";
      line.append(band);
    }
    if (line.childElementCount) bands.push(line);
  }
  bayBandRows.classList.toggle("multiple",state.disks.some(d => d.groups.length > 1));
  bayBandRows.replaceChildren(...bands);
  function selector(label,key,tone) {
    const button = bayButton(label,() => bayPick(key),"bay-list-button");
    button.dataset.bayKey = key;
    if (tone !== undefined) button.dataset.tone = tone;
    button.setAttribute("aria-controls","bay-detail");
    return button;
  }
  const rows = state.display.map(slot => selector([bayName(slot),
    slot.disk ? bayRow(slot.disk) : bayWords.get(slot.state),slot.disk?.groups.map(g => g.name).join(", ")].filter(Boolean).join(" · "),slot.key));
  bayTextRows.replaceChildren(...rows);
  bayVolumeRows.replaceChildren(...state.groups.map(group => {
    const members = state.display.filter(row => group.members.has(row.key)).map(bayName);
    const button = selector(undefined,group.key,group.tone);
    const summary = element("span",[group.mark,group.name,group.level].filter(Boolean).join(" · "));
    summary.append(element("small",[members.join(" · ") || "Membri non disponibili",group.access].filter(Boolean).join(" · ")));
    button.append(summary);
    if (group.space) {
      const meter = element("progress");
      meter.max = 100;
      meter.value = group.space.percent;
      meter.setAttribute("aria-hidden","true");
      const capacity = element("span",group.space.total ? group.space.free + " liberi su " + group.space.total : group.space.percent + "% occupato","bay-capacity");
      capacity.append(meter);
      button.append(capacity);
    }
    const status = element("strong",raidLabel(group.missing > 0 ? "Degradato" : group.state || "",group.warning));
    status.classList.toggle("bay-warning", group.missing > 0 || Boolean(group.warning));
    if (status.textContent) button.append(status);
    return button;
  }));
  bayVolumes.hidden = !state.groups.length;
  updateBaySelection();
  if (focusedKey) ([...bayWorkspace.querySelectorAll("[data-bay-key]")].find(button => button.dataset.bayKey === focusedKey) ?? bayHeading)
    .focus({preventScroll:true});
}

document.addEventListener("revival-view", () => {
  if (!currentRoute && administrator) return; // Lazy view loading emits an intermediate null route.
  if (currentRoute?.view !== "layout") bayDestination = undefined;
  if (currentRoute?.page !== "disks") baySmartFocus = undefined;
  if (currentRoute?.view !== "storage" && currentRoute?.view !== "layout") {
    if (!administrator) {baySelection = undefined; bayVersion = undefined; currentBays = undefined;}
    return;
  }
  showStorageBays();
});

function forgetBayInventory() {
  stopRecoveryMonitorRead();
  storageResources.inventory = undefined;
  showStorageBays();
}

// Files can reuse this snapshot if present. Internal=false alone does not
// attest transport, mount point or file access.
function knownOtherDisks() {
  const snapshot = inventorySnapshot(false);
  const disks = snapshot?.data.disks;
  if (!Array.isArray(disks)) return null;
  return {at:snapshot.at, disks:disks.filter(row => row?.internal === false)
    .map(({device, model, size_bytes}) => ({device, model, size_bytes}))};
}

Object.assign(window.revivalDashboard,{knownOtherDisks,showStorageBays,forgetBayInventory,focusBaySmart,focusLayout,knownSataPort});
