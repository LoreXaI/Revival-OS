const maintenanceSection = document.querySelector("#storage-maintenance");
const maintenanceSettings = document.querySelector("#maintenance-settings");
const maintenanceStatus = document.querySelector("#maintenance-status");
const maintenanceWorkload = document.querySelector("#maintenance-workload");
const maintenanceNext = document.querySelector("#maintenance-next");
const maintenanceDeadline = document.querySelector("#maintenance-deadline");
const maintenanceQueued = document.querySelector("#maintenance-queued");
const maintenanceLast = document.querySelector("#maintenance-last");
const maintenanceMissed = document.querySelector("#maintenance-missed");
const raidAccessNote = document.querySelector("#maintenance-raid-access");
const maintenanceTable = document.querySelector("#maintenance-jobs");
const maintenanceRows = maintenanceTable.querySelector("tbody");
const {formatUTC: scheduleDate, elapsedText, raidAction} = window.revivalDashboard;
const maintenanceStates = new Map([
  ["idle", "In attesa"], ["running", "In corso"], ["deferred", "Rinviata"],
  ["disabled", "Disabilitata"], ["error", "Errore di manutenzione"], ["missed", "Finestra saltata"],
]);
const maintenanceJobs = new Map([
  ["smart-short", "Test SMART breve"], ["smart-long", "Test SMART esteso"], ["raid-check", "Verifica RAID"],
]);
const maintenanceResults = new Map([
  ["passed", "Completato"], ["failed", "Errore"], ["interrupted", "Interrotto"],
  ["unverified", "Esito da verificare"], ["mismatch", "Discrepanze rilevate"],
  ["in_progress", "In corso"], ["intent", "Avvio da confermare"],
]);
const maintenanceReasons = new Map([
  ["standby", "Dischi in standby"], ["busy", "Storage occupato"], ["identity", "Identità dei dischi da verificare"],
  ["storage_lock", "In attesa di accesso allo storage"],
  ["policy_changed", "Pianificazione aggiornata"],
  ["raid_checkpoint", "Verifica completa bloccata dal punto di ripresa RAID"],
  ["raid_unconfirmed", "Verifica Linux MD in corso · Esito da confermare"],
  ["sysfs_access", "Comando di verifica RAID indisponibile"],
  ["sysfs_restore", "Ripristino delle protezioni di sistema da verificare"],
  ["clock", "Orario da verificare"], ["policy", "Pianificazione non valida"], ["state", "Stato storage non disponibile"],
  ["unsupported", "Test non supportato"], ["readonly", "Scrittura sul volume non verificata"], ["stopping", "Spegnimento in corso"],
  ["network", "Traffico di rete elevato o contatori in aggiornamento"],
  ["load", "Carico di sistema elevato"], ["settling", "In attesa del secondo campione stabile"],
  ["disk_stats", "Contatori I/O non verificabili"], ["disk_stalled", "Richieste ai dischi senza avanzamento"],
  ["storage_layout", "Preparazione del volume in corso"],
  ["protection_pending", "In attesa di uno stato aggiornato delle protezioni"],
  ["storage_protection", "Protezione del volume attiva"], ["recovered", "Turno recuperato"],
  ["scheduled", "Turno di calendario"], ["activation", "Pianificazione attivata"], ["migration", "Storico da riconfermare"],
  ["rescheduled", "Pianificazione aggiornata"], ["retry_cooldown", "Intervallo di attesa prima del nuovo tentativo"],
  ["retry_daily", "Riprova giornaliera del turno RAID"], ["retry_exhausted", "Tentativi automatici esauriti"],
  ["failed", "Controllo fallito"], ["mismatch", "Discrepanze rilevate"],
]);
function maintenanceReason(entry) {
  if (entry.reason === "slow_smart") {
    if (entry.job === "smart-long") return "Soglia di sorveglianza raggiunta (48 ore)";
    if (entry.job === "smart-short") return "Soglia di sorveglianza raggiunta (45 minuti)";
  }
  return maintenanceReasons.get(entry.reason);
}
const maintenanceAdmission = new Map([
  ["ordinary", "Avvio possibile con attività ordinaria"],
  ["overdue", "Recupero del turno in ritardo"],
]);
const maintenanceJobStates = new Map([
  ["disabled", "Disabilitato"], ["scheduled", "Pianificato"], ["pending", "In attesa"],
  ["running", "In corso"], ["observing", "In attesa di verifica"], ["paused", "In pausa"],
  ["retry_wait", "In attesa di riprova"], ["attention", "Da verificare"],
]);
const maintenanceNumber = new Intl.NumberFormat("it-IT");
const maintenanceRate = new Intl.NumberFormat("it-IT", {maximumFractionDigits: 1});
const workloadSignals = new Map([
  ["quiet", "Carico contenuto"], ["cpu", "Carico CPU elevato"],
  ["memory", "Memoria disponibile ridotta o sotto pressione"], ["io", "Attività disco elevata"],
  ["mixed", "Carico su più risorse"], ["maintenance", "Attività RAID rilevata"],
]);
let maintenanceRevision = null;
function maintenanceLine(label, value) {
  return value ? `${label} · ${value}` : "";
}

function maintenanceOutcome(attempt, running = true) {
  const outcome = attempt?.result === "in_progress" && !running ? "Avviato" : maintenanceResults.get(attempt?.result);
  if (!outcome) return "";
  const mismatches = Number.isSafeInteger(attempt.mismatches) && attempt.mismatches >= 0
    ? `${maintenanceNumber.format(attempt.mismatches)} settori discrepanti` : "";
  return [outcome, scheduleDate(attempt.time), mismatches].filter(Boolean).join(" · ");
}

function maintenanceProgress(job, mode, members) {
  const {completed, total} = job.progress ?? {};
  if (!Number.isSafeInteger(completed) || !Number.isSafeInteger(total) || total < 1 ||
      completed < 0 || completed > total) return "";
  return job.job === "raid-check"
    ? (mode === "running" ? `Avanzamento · ${Math.floor(100 * completed / total)}%` : "")
    : total !== members ? ""
    : ["scheduled", "disabled"].includes(mode) ? `Esito storico · ${completed}/${total} test superati`
    : `Test superati nel turno · ${completed}/${total}`;
}

function maintenanceCoverage(job, members) {
  if (!scheduleDate(job.last_success)) return "";
  const coverage = job.current_coverage;
  if (job.job === "raid-check" && typeof coverage === "boolean") {
    return coverage ? "Ultimo successo sul RAID attuale" : "RAID o membri cambiati dall’ultimo successo";
  }
  if (job.job !== "raid-check" && Array.isArray(coverage) && coverage.length === members &&
      coverage.every(value => typeof value === "boolean")) {
    const count = coverage.filter(Boolean).length;
    const role = count === 1 ? ` · Ruolo RAID ${coverage.indexOf(true)}` : "";
    return `Dischi attuali inclusi nell’ultimo successo · ${count}/${members}${role}`;
  }
  return "Copertura da verificare";
}

function maintenanceCell(tag, lines) {
  const cell = document.createElement(tag);
  for (const [index, line] of lines.filter(Boolean).entries()) {
    const text = document.createElement(index ? "div" : "span");
    if (index) text.className = "field-hint";
    text.textContent = line;
    cell.append(text);
  }
  return cell;
}

function maintenanceJobRows(sample, volumeName) {
  const activeJob = sample?.status === "running" ? sample.job : null;
  const members = Number.isInteger(sample?.member_count) && sample.member_count >= 1 && sample.member_count <= 4
    ? sample.member_count : 2;
  const redundant = !["raid0", "single-ext4"].includes(sample?.level);
  const byJob = new Map();
  for (const job of Array.isArray(sample?.jobs) ? sample.jobs : []) {
    if (!maintenanceJobs.has(job?.job) || (!redundant && job.job === "raid-check")) continue;
    byJob.set(job.job, byJob.has(job.job) ? null : job);
  }
  if (!byJob.size) return [];
  const unavailable = sample.level === null && sample.volume !== "primary";
  const applicable = [...maintenanceJobs].filter(([key]) =>
    (!unavailable || byJob.has(key)) && (redundant || key !== "raid-check"));
  return applicable.map(([key, label]) => {
    const title = [label, volumeName];
    const job = byJob.get(key);
    if (!maintenanceJobStates.has(job?.state)) return [title, ["Stato non disponibile"], ["—"]];
    const mode = job.state === "running" && key !== activeJob ? "observing" : job.state;
    const paused = key !== "raid-check" && job.paused === true;
    const state = paused && ["scheduled","pending","retry_wait"].includes(mode) ? "In pausa" : maintenanceJobStates.get(mode);
    const waiting = !paused && mode === "pending" && activeJob !== key && maintenanceJobs.has(activeJob)
      ? `${maintenanceJobs.get(activeJob)} in corso` : "";
    return [title, [
      job.overdue === true ? state + " · In ritardo" : state,
      paused && state !== "In pausa" ? "Nuovi avvii sospesi" : "",
      waiting, maintenanceReason(job), maintenanceProgress(job, mode, members), !paused && maintenanceAdmission.get(job.admission),
      maintenanceLine("Turno previsto", scheduleDate(job.due)),
      maintenanceLine("Finestra preferita fino a", scheduleDate(job.preferred_until)),
      maintenanceLine("Soglia di ritardo", Number.isSafeInteger(job.overdue_at) ? scheduleDate(job.overdue_at) : ""),
      !paused && maintenanceLine(mode === "pending" ? "Rivalutazione da" : "Riprova da", scheduleDate(job.next_retry)),
      maintenanceLine("Prossimo appuntamento di calendario", scheduleDate(job.next_appointment)),
    ], [
      maintenanceLine("Ultimo tentativo", maintenanceOutcome(job.last_attempt, mode === "running")),
      maintenanceLine("Ultimo esito verificato", maintenanceOutcome(job.last_verified)),
      maintenanceLine("Ultimo successo", scheduleDate(job.last_success)),
      maintenanceCoverage(job, members),
    ]];
  });
}

function additionalMaintenanceVolumes(entries) {
  if (!Array.isArray(entries) || entries.length > 2) return [];
  const byId = new Map();
  for (const entry of entries) {
    if (typeof entry?.volume !== "string" ||
        !/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(entry.volume) ||
        entry.schema !== 1 || !maintenanceStates.has(entry.status)) continue;
    const managed = typeof entry.name === "string" && /^[A-Za-z0-9_-]{1,24}$/.test(entry.name) &&
      ["raid0", "raid1", "raid5", "raid6", "raid10", "single-ext4"].includes(entry.level);
    const unavailable = entry.name === null && entry.level === null && entry.status === "deferred" &&
      entry.reason === "identity";
    if (!managed && !unavailable) continue;
    const volume = unavailable ? {...entry, name: `Volume ${entry.volume.slice(0, 8)}`} : entry;
    byId.set(entry.volume, byId.has(entry.volume) ? null : volume);
  }
  return [...byId.values()].filter(Boolean);
}

function renderMaintenanceJobs(sample, volumes) {
  const rows = maintenanceJobRows(sample, volumes.length ? "Volume primario" : null);
  for (const volume of volumes) {
    const duplicate = volumes.some(other => other !== volume && other.name === volume.name);
    const name = duplicate ? `${volume.name} (${volume.volume.slice(0, 8)})` : volume.name;
    rows.push(...maintenanceJobRows(volume, name));
  }
  maintenanceTable.hidden = rows.length === 0;
  const revision = maintenanceTable.hidden ? null : JSON.stringify(rows);
  if (revision !== maintenanceRevision) {
    maintenanceRevision = revision;
    maintenanceRows.replaceChildren(...(revision ? rows.map(([name, status, results]) => {
      const row = document.createElement("tr");
      const label = maintenanceCell("th", name);
      label.scope = "row";
      row.append(label, maintenanceCell("td", status), maintenanceCell("td", results.some(Boolean) ? results : ["—"]));
      return row;
    }) : []));
  }
  return !maintenanceTable.hidden;
}

function workloadText(workload, uptime, raidRunning, elapsed) {
  const stamp = workload?.uptime_s;
  if (workload?.schema !== 1 || !Number.isSafeInteger(stamp) || stamp < 0 ||
      !Number.isFinite(uptime) || uptime < stamp || uptime > 4294967295) return "Campione di carico non disponibile";
  const age = uptime - stamp + elapsed;
  const updated = `ultimo aggiornamento ${elapsedText(age)}`;
  if (age > 330) return `Campione scaduto · ${updated}`;
  const speed = workload.md_speed_kib_s;
  const rate = raidRunning && workload.md_action === "check" &&
    Number.isSafeInteger(speed) && speed >= 0 && speed <= 1048576
    ? `Velocità RAID · ${speed < 1024
      ? `${maintenanceNumber.format(speed)} KiB/s` : `${maintenanceRate.format(speed / 1024)} MiB/s`}` : "";
  const signal = workloadSignals.get(workload.signal) ?? "Carico non determinato";
  const action = raidAction(workload.md_action);
  return ["Ultimo campione", signal, action, rate, updated].filter(Boolean).join(" · ");
}

function renderStorageMaintenance(sample, canConfigure, workload, uptime, elapsed = 0) {
  maintenanceSection.hidden = false;
  maintenanceSettings.hidden = !canConfigure;
  const available = sample?.schema === 1 && maintenanceStates.has(sample.status);
  const activeJob = available && sample.status === "running" ? sample.job : null;
  const volumes = available ? additionalMaintenanceVolumes(sample.volumes) : [];
  const jobs = renderMaintenanceJobs(available ? sample : null, volumes);
  const primaryRaidRunning = activeJob === "raid-check";
  const volumeRaidRunning = volumes.some(volume => volume.status === "running" && volume.job === "raid-check" &&
    volume.level !== "raid0" && volume.level !== "single-ext4");
  const detail = workloadText(workload, uptime, primaryRaidRunning, elapsed);
  maintenanceWorkload.hidden = false;
  if (maintenanceWorkload.textContent !== detail) maintenanceWorkload.textContent = detail;
  raidAccessNote.hidden = !(primaryRaidRunning || volumeRaidRunning);
  raidAccessNote.querySelector("a").hidden = !canConfigure;
  maintenanceLast.hidden = !available || jobs;
  const activeVolumes = volumes.filter(volume => volume.status === "running" && maintenanceJobs.has(volume.job));
  const statusLine = available
    ? [maintenanceJobs.get(sample.job), maintenanceStates.get(sample.status), maintenanceReason(sample),
      primaryRaidRunning && "Gestione automatica Linux"].filter(Boolean).join(" · ")
    : "Stato della manutenzione non disponibile";
  const message = [statusLine, ...activeVolumes.map(volume =>
    `${volume.name} · ${maintenanceJobs.get(volume.job)} in corso`)].join(" · ");
  if (maintenanceStatus.textContent !== message) maintenanceStatus.textContent = message;
  maintenanceStatus.dataset.level = !available || ["deferred", "missed"].includes(sample.status)
    ? "warning" : sample.status === "error" ? "error" : "info";
  if (!available || jobs) {
    for (const field of [maintenanceNext, maintenanceDeadline, maintenanceQueued, maintenanceMissed]) field.hidden = true;
    return;
  }
  const next = scheduleDate(sample.next);
  maintenanceNext.hidden = !next;
  maintenanceNext.textContent = next
    ? ["Prossima finestra", maintenanceJobs.get(sample.next_job), next].filter(Boolean).join(" · ") : "";
  const deadline = scheduleDate(sample.deadline);
  maintenanceDeadline.hidden = !deadline;
  maintenanceDeadline.textContent = deadline ? "Scadenza finestra · " + deadline : "";
  const queued = Array.isArray(sample.queued) ? sample.queued.slice(0, 3).filter(item => item?.job !== sample.job)
    .map(item => [maintenanceJobs.get(item?.job), scheduleDate(item?.deadline)].filter(Boolean).join(" fino alle "))
    .filter(Boolean) : [];
  maintenanceQueued.hidden = queued.length === 0;
  maintenanceQueued.textContent = queued.length ? "In coda · " + queued.join(" · ") : "";
  const result = sample.last;
  if (result) {
    const job = maintenanceJobs.get(result.job) ?? "Manutenzione";
    const outcome = maintenanceResults.get(result.result) ?? "Esito non disponibile";
    const checked = scheduleDate(result.time);
    const mismatches = result.job === "raid-check" && Number.isSafeInteger(result.mismatches) && result.mismatches >= 0
      ? `Discrepanze rilevate: ${maintenanceNumber.format(result.mismatches)}` : "";
    maintenanceLast.textContent = ["Ultimo esito", job, outcome, mismatches, checked].filter(Boolean).join(" · ");
  } else {
    maintenanceLast.textContent = "Nessun esito registrato.";
  }
  const missedJob = maintenanceJobs.get(sample.missed?.job);
  const missedDeadline = scheduleDate(sample.missed?.deadline);
  maintenanceMissed.hidden = !missedJob || !missedDeadline;
  maintenanceMissed.textContent = maintenanceMissed.hidden ? ""
    : ["Ultima finestra saltata", missedJob, missedDeadline].join(" · ");
}

window.revivalAssets.renderStorageMaintenance = renderStorageMaintenance;
