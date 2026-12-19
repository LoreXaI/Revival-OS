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

let layoutRecoveryCache;
let recoveryMonitorRead;
let recoveryMonitorEntered = false;
let recoveryMonitorHint;
let recoveryMonitorRetry = 0;
let recoveryMonitorStale = false;
let recoveryMonitorFailures = 0;
let recoveryMonitorForbidden = false;

function rememberRecoveryInventory(data) {
  layoutRecoveryCache = {data, at: performance.now()};
  recoveryMonitorStale = false;
  recoveryMonitorFailures = recoveryMonitorRetry = 0;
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
  const volumes = data.storage_protection?.volumes;
  const reported = Array.isArray(volumes) && volumes.find(item => item?.mountpoint === path);
  return storageAvailability.get(reported?.availability) ?? storageAvailability.get("unknown");
}

function showRaidRecovery(data) {
  const layout = administrator ? layoutRecoveryCache?.data : null;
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
  const cached = layoutRecoveryCache?.data;
  const active = hint.some(array => ["recover", "resync"].includes(array.sync_action)) ||
    cached?.boot_recovery?.some?.(row => row.active === true) || cached?.arrays?.some?.(row => ["recover", "resync"].includes(row.sync_action));
  const now = performance.now();
  const sameHint = signature === recoveryMonitorHint;
  if (now - layoutRecoveryCache?.at < samplePeriod) {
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
      rememberRecoveryInventory(status);
      recoveryMonitorEntered = true;
      showRaidRecovery(latestSample ?? data);
    }).catch(error => {
      if (controller.signal.aborted || currentRoute?.page !== "volumes" || !administrator) return;
      if (error.status === 401 || error.status === 403) {
        layoutRecoveryCache = undefined;
        recoveryMonitorForbidden = true;
        recoveryMonitorStale = false;
        showRaidRecovery(latestSample ?? data);
        return;
      }
      recoveryMonitorStale = true;
      recoveryMonitorFailures++;
      recoveryMonitorRetry = performance.now() + 30_000;
      showRaidRecovery(latestSample ?? data);
    }).finally(() => {
      if (recoveryMonitorRead === controller) recoveryMonitorRead = undefined;
    });
}

document.addEventListener("revival-view", ({detail}) => {
  if (!detail.administrator) layoutRecoveryCache = undefined;
  if (detail.view === "storage" && detail.page === "volumes" && detail.administrator) return;
  recoveryMonitorRead?.abort();
  recoveryMonitorRead = undefined;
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
  const recovering = administrator && performance.now() - layoutRecoveryCache?.at < samplePeriod * 2 &&
    bootRecoveryRows(layoutRecoveryCache.data.boot_recovery).some(row => row.tone !== "good");
  const label = raidActions.get(action) ?? (recovering ? "Recupero RAID" :
    arrays.some(array => array && (array.degraded > 0 || array.state === "degraded")) ? "RAID degradato" : "");
  if (smartRaidContext.contains(document.activeElement) && !label) document.querySelector("#storage-smart-heading").focus({preventScroll: true});
  smartRaidContext.hidden = !label;
  smartRaidContextLabel.textContent = label;
}

Object.assign(window.revivalDashboard, {bootRecoveryRows, mdRecoveryRows, renderRaidRecovery,
  rememberRecoveryInventory, showRaidRecovery, readRaidRecovery, showSmartRaidContext});
