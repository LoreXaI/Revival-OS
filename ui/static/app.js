"use strict";

const view = document.querySelector("#view");
const roleInput = document.querySelector("#role");
const freshness = document.querySelector("#freshness");
const dialog = document.querySelector("#action-dialog");
const dialogTitle = document.querySelector("#action-title");
const dialogCopy = document.querySelector("#action-copy");
const dialogInputBox = document.querySelector("#input-box");
const dialogInput = document.querySelector("#action-input");
const form = document.querySelector("#action-form");
const apply = document.querySelector("#apply");
const toast = document.querySelector("#toast");
const pages = {
  panoramica: "Panoramica",
  storage: "Storage e RAID",
  smart: "SMART",
  monitor: "Monitoraggio",
  chassis: "Chassis",
  condivisioni: "Condivisioni",
  utenti: "Utenti",
  rete: "Rete",
  servizi: "Servizi",
  backup: "Backup",
};
let snapshot;
let stateKey;
let chosen;
let toastTimer;
let requestNumber = 0;

function esc(value) {
  return String(value).replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);
}

function page() {
  const id = location.hash.slice(1);
  return Object.hasOwn(pages, id) ? id : "panoramica";
}

function formatTime(value) {
  if (!value) return "—";
  return new Intl.DateTimeFormat("it-IT", {
    dateStyle: "short", timeStyle: "short",
  }).format(new Date(value));
}

function number(value, maximumFractionDigits = 0) {
  return new Intl.NumberFormat("it-IT", { maximumFractionDigits }).format(value);
}

function status(value, kind = "") {
  return `<span class="status ${kind}">${esc(value)}</span>`;
}

function heading(title, context, subtitle = "", action = "") {
  return `<div class="page-title"><div><span class="eyebrow">${esc(context)}</span>
    <h1>${esc(title)}</h1>${subtitle ? `<p>${esc(subtitle)}</p>` : ""}</div>${action}</div>`;
}

function button(label, action, options = {}) {
  const { id = "", value = "", blocked = false, primary = false, prompt = "" } = options;
  const permitted = snapshot.capabilities.includes(action);
  const hint = !permitted ? ' title="Ruolo insufficiente"' : "";
  return `<button type="button" class="button${primary ? " primary" : ""}"
    data-action="${esc(action)}" data-id="${esc(id)}" data-value="${esc(value)}" data-prompt="${esc(prompt)}"
    ${!permitted || blocked ? "disabled" : ""}${hint}>${esc(label)}</button>`;
}

function table(label, fields, rows) {
  return `<div class="table-wrap"><table aria-label="${esc(label)}">
    <thead><tr>${fields.map(field => `<th scope="col">${esc(field)}</th>`).join("")}</tr></thead>
    <tbody>${rows.map(row => `<tr>${row.map(cell => `<td>${cell}</td>`).join("")}</tr>`).join("")}</tbody>
  </table></div>`;
}

function kv(label, data) {
  return `<div class="kv"><span>${esc(label)}</span><strong>${esc(data)}</strong></div>`;
}

function activity(events, limit = 7) {
  return `<ul class="activity">${events.slice(0, limit).map(event => `<li>
    <strong>${esc(event.title)}</strong><small>${esc(event.target)} · ${esc(event.role)} · ${esc(formatTime(event.time))}</small>
  </li>`).join("")}</ul>`;
}

function metric(label, data, secondary, kind = "") {
  return `<div class="metric"><span class="mono-label">${esc(label)}</span>
    <strong class="metric-data ${kind}">${esc(data)}</strong>
    <span class="secondary">${esc(secondary)}</span></div>`;
}

function driveBays(state) {
  const bays = Array.from({ length: 4 }, (_, index) => {
    const bay = index + 1;
    const disk = state.disks.find(entry => entry.bay === bay);
    if (!disk) return `<div class="bay empty"><span class="bay-label">BAY ${bay}</span><strong>Libero</strong>
      <small>Slot vuoto</small><span class="bay-slot"></span></div>`;
    return `<a class="bay" href="#smart" aria-label="Bay ${bay}, ${esc(disk.model)}. Apri SMART.">
      <span class="bay-label">BAY ${bay}<span class="indicator" aria-hidden="true"></span></span>
      <strong>${esc(disk.size)}</strong><small>${esc(disk.model)} · ${number(disk.temp)}°</small>
      <span class="bay-slot"></span>
    </a>`;
  });
  return `<div class="hardware" aria-label="Quattro alloggiamenti TS-419P+">
    <div class="hardware-top"><span class="mono-label">QNAP · ${esc(state.device)}</span>
      <span class="lcd" aria-label="Display LCD">${esc(state.chassis.lcd)}</span></div>
    <div class="hardware-track">${bays.join("")}</div>
  </div>`;
}

function volumeBar(volume) {
  const percent = Math.round(100 * volume.used / volume.total);
  return `<div class="volume"><div class="volume-head"><div><h3>${esc(volume.name)}</h3>
    <small class="muted">${esc(volume.raid)} · ${esc(volume.filesystem)}</small></div>
    ${status(volume.health, volume.health === "In linea" ? "good" : "pending")}</div>
    <div class="usage-label"><span>${number(volume.used / 1000, 2)} di ${number(volume.total / 1000, 2)} TiB</span><span>${percent}%</span></div>
    <progress aria-label="Utilizzo volume ${esc(volume.name)}" value="${volume.used}" max="${volume.total}"></progress>
  </div>`;
}

function chart(big = false) {
  return `<canvas class="chart${big ? " big" : ""}" data-chart role="img"
    aria-label="Storico CPU simulato, venti campioni, picco del 28 per cento"></canvas>
    <div class="chart-label"><span>20 campioni</span><span>Adesso</span></div>`;
}

const renderers = {
  panoramica(state) {
    const { monitor, volumes, chassis } = state;
    const volume = volumes[0];
    return heading("Panoramica", "Sistema", "Stato della piattaforma e attività del NAS.",
        button("Identifica chassis", "chassis.identify", { blocked: chassis.led === "Lampeggia" })) +
      `<section class="summary" aria-label="Indicatori del sistema">
        ${metric("RAID", volume.health === "In linea" ? "In linea" : "In verifica", volume.raid, volume.health === "In linea" ? "good" : "")}
        ${metric("CPU", monitor.cpu + "%", "Feroceon")}
        ${metric("Memoria", monitor.ram + " MiB", "su " + monitor.total_ram + " MiB")}
        ${metric("Temperatura", monitor.temperature + " °C", "Chassis")}
      </section>
      <div class="columns">
        <div>
          <section aria-labelledby="storage-overview">
            <div class="section-head"><h2 id="storage-overview">Storage</h2><a class="link" href="#storage">Gestisci storage →</a></div>
            ${driveBays(state)}
            ${volumes.map(volumeBar).join("")}
          </section>
          <section class="panel" aria-labelledby="chassis-overview">
            <div class="section-head"><h2 id="chassis-overview">Chassis</h2><a class="link" href="#chassis">Apri controlli →</a></div>
            ${kv("Ventola", number(chassis.speed) + " RPM")}
            ${kv("LED", chassis.led)}
          </section>
        </div>
        <div>
          <section aria-labelledby="overview-monitor">
            <div class="section-head"><h2 id="overview-monitor">Carico CPU</h2><a class="link" href="#monitor">Dettagli →</a></div>
            ${chart()}
          </section>
          <section class="panel" aria-labelledby="overview-activity">
            <div class="section-head"><h2 id="overview-activity">Attività recente</h2></div>
            ${activity(state.events, 4)}
            <div class="actions"><a class="button" href="#backup">Gestisci backup</a></div>
          </section>
        </div>
      </div>`;
  },
  storage(state) {
    return heading("Storage e RAID", "Sistema", "Capacità dei volumi, membri del RAID e verifica di consistenza.") +
      driveBays(state) + state.volumes.map(volumeBar).join("") +
      table("Volumi RAID", ["Volume", "Membri", "File system", "Mount", "Stato", "Azioni"], state.volumes.map(volume => [
        esc(volume.name), esc(state.disks.map(disk => disk.id).join(", ")),
        esc(volume.filesystem), `<code>${esc(volume.mount)}</code>`,
        status(volume.health, volume.health === "In linea" ? "good" : "pending"),
        button("Verifica RAID", "raid.scrub", { id: volume.id, blocked: volume.health !== "In linea",
          prompt: "La verifica simulata controlla il volume e aggiorna il registro attività." }),
      ]));
  },
  smart(state) {
    return heading("SMART", "Sistema", "Temperature, ore di attività e diagnostica dei dischi.") +
      table("Diagnostica dischi", ["Bay", "Disco", "Temperatura", "Settori riallocati", "Ore", "Esito", "Test SMART", "Azioni"],
      state.disks.map(disk => [
        number(disk.bay), `${esc(disk.model)} <code>${esc(disk.id)}</code>`, number(disk.temp) + " °C",
        number(disk.sectors), number(disk.hours), status(disk.smart, "good"), esc(disk.test),
        button("Test breve", "disk.test", { id: disk.id, blocked: disk.test.endsWith("in corso") }),
      ]));
  },
  monitor(state) {
    const data = state.monitor;
    return heading("Monitoraggio", "Sistema", "Telemetria di prova e registro operazioni.") +
      `<section class="summary" aria-label="Risorse">
        ${metric("CPU", data.cpu + "%", "Ultimo campione")}
        ${metric("Memoria", data.ram + " MiB", "su " + data.total_ram + " MiB")}
        ${metric("Temperatura", data.temperature + " °C", "Chassis")}
        ${metric("Ventola", number(state.chassis.speed), "RPM")}
      </section>
      <div class="columns"><section aria-labelledby="cpu-chart">
        <div class="section-head"><h2 id="cpu-chart">CPU nel tempo</h2></div>${chart(true)}
      </section><section class="panel" aria-labelledby="audit">
        <div class="section-head"><h2 id="audit">Registro operazioni</h2></div>${activity(state.events)}
      </section></div>`;
  },
  chassis(state) {
    const chassis = state.chassis;
    return heading("Chassis", "Sistema", "Controlli Qcontrol simulati per il profilo TS-41x.",
        button("Identifica chassis", "chassis.identify", { blocked: chassis.led === "Lampeggia" })) +
      `<div class="columns"><div>${driveBays(state)}
        <section class="panel" aria-labelledby="lcd-heading"><h2 id="lcd-heading">Display LCD</h2>
          ${kv("Testo", chassis.lcd)}
          <div class="actions">${button("Aggiorna testo", "chassis.lcd", { value: chassis.lcd })}</div>
        </section>
      </div><section class="panel" aria-labelledby="controls-heading"><h2 id="controls-heading">Ventola e LED</h2>
        ${kv("Ventola", number(chassis.speed) + " RPM")}
        ${kv("Modalità", chassis.fan)}
        ${kv("LED", chassis.led)}
        ${kv("Tasti", chassis.buttons)}
        <div class="actions">
          ${button("Massimo temporaneo", "chassis.fan", { value: "Massimo temporaneo", blocked: chassis.fan !== "Automatico",
            prompt: "La ventola simulata ritorna al controllo automatico dopo 12 secondi." })}
          ${button("Ripristina automatico", "chassis.fan", { value: "Automatico", blocked: chassis.fan === "Automatico" })}
        </div>
      </section></div>`;
  },
  condivisioni(state) {
    return heading("Condivisioni", "Amministrazione", "Stato dei servizi SMB e NFS per percorso.") +
      table("Condivisioni", ["Nome", "Protocollo", "Percorso", "Stato", "Azioni"], state.shares.map(share => [
        esc(share.name), esc(share.protocol), `<code>${esc(share.path)}</code>`,
        status(share.enabled ? "Attiva" : "Disattiva", share.enabled ? "good" : ""),
        button(share.enabled ? "Disattiva" : "Attiva", "share.toggle", { id: share.id, value: !share.enabled,
          prompt: `Cambiare lo stato della condivisione ${share.name}?` }),
      ]));
  },
  utenti(state) {
    return heading("Utenti", "Amministrazione", "Account locali e appartenenza ai gruppi.") +
      table("Utenti", ["Account", "Gruppo", "Stato", "Azioni"], state.users.map(user => [
        esc(user.name), esc(user.group), status(user.enabled ? "Attivo" : "Disattivo", user.enabled ? "good" : ""),
        user.id === "admin" ? '<span class="muted">Account di recupero</span>' :
          button(user.enabled ? "Disabilita" : "Abilita", "user.toggle", { id: user.id, value: !user.enabled,
            prompt: `Cambiare lo stato dell’account ${user.name}?` }),
      ]));
  },
  rete(state) {
    const network = state.network;
    return heading("Rete", "Amministrazione", "Interfacce Ethernet e profilo di configurazione simulato.") +
      table("Interfacce", ["Interfaccia", "IPv4", "Collegamento"], network.interfaces.map(link => [
        esc(link.name), `<code>${esc(link.address)}</code>`, esc(link.status),
      ])) +
      `<section class="panel" aria-labelledby="profile"><h2 id="profile">Profilo IPv4</h2>
        ${kv("Profilo attivo", network.profile)}
        <div class="actions">
          ${button("Usa DHCP", "network.profile", { value: "DHCP", blocked: network.profile === "DHCP" })}
          ${button("Usa profilo statico", "network.profile", { value: "Statico", blocked: network.profile === "Statico" })}
        </div>
      </section>`;
  },
  servizi(state) {
    return heading("Servizi", "Amministrazione", "Disponibilità e riavvio simulato dei demoni.") +
      table("Servizi", ["Servizio", "Endpoint", "Stato", "Azioni"], state.services.map(service => [
        esc(service.name), esc(service.endpoint), status(service.status, service.status === "Attivo" ? "good" :
          service.status === "Riavvio in corso" ? "pending" : ""),
        button("Riavvia", "service.restart", { id: service.id, blocked: service.status === "Riavvio in corso",
          prompt: `Riavviare ${service.name} nel simulatore?` }),
      ]));
  },
  backup(state) {
    const backup = state.backup;
    return heading("Backup", "Amministrazione", "Esecuzione di prova e ultimo risultato.",
        button("Avvia backup", "backup.run", { id: backup.id, primary: true, blocked: backup.status === "In corso" })) +
      `<section class="panel" aria-labelledby="backup-job"><div class="section-head">
        <h2 id="backup-job">Archivio</h2>${status(backup.status, backup.status === "Completato" ? "good" : "pending")}
      </div>
      ${kv("Origine", backup.scope)}${kv("Destinazione", backup.target)}${kv("Ultimo completamento", formatTime(backup.last))}
      </section><section class="panel" aria-labelledby="backup-log"><h2 id="backup-log">Attività backup</h2>
      ${activity(state.events.filter(event => event.title.startsWith("Backup")))}</section>`;
  },
};

function drawCharts() {
  for (const canvas of view.querySelectorAll("[data-chart]")) {
    const history = snapshot.state.monitor.history;
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    const dpr = Math.min(devicePixelRatio || 1, 2);
    canvas.width = width * dpr;
    canvas.height = height * dpr;
    const ctx = canvas.getContext("2d");
    ctx.scale(dpr, dpr);
    ctx.strokeStyle = "#33463a";
    ctx.lineWidth = 1;
    for (const fraction of [0.25, 0.5, 0.75]) {
      ctx.beginPath();
      ctx.moveTo(0, Math.round(height * fraction) + .5);
      ctx.lineTo(width, Math.round(height * fraction) + .5);
      ctx.stroke();
    }
    const points = history.map((value, index) => [
      2 + index * (width - 4) / (history.length - 1), height * (1 - value / 34),
    ]);
    ctx.beginPath();
    ctx.moveTo(0, height);
    for (const point of points) ctx.lineTo(...point);
    ctx.lineTo(width, height);
    ctx.closePath();
    ctx.fillStyle = "#b8f67d18";
    ctx.fill();
    ctx.beginPath();
    ctx.moveTo(...points[0]);
    for (const point of points.slice(1)) ctx.lineTo(...point);
    ctx.lineJoin = "round";
    ctx.strokeStyle = "#b8f67d";
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(...points.at(-1), 3, 0, 2 * Math.PI);
    ctx.fillStyle = "#b8f67d";
    ctx.fill();
  }
}

function render(animate = false) {
  if (!snapshot) return;
  const current = page();
  const active = view.contains(document.activeElement) ? document.activeElement : null;
  const focused = active?.dataset.action ? [active.dataset.action, active.dataset.id] : null;
  view.innerHTML = renderers[current](snapshot.state);
  view.setAttribute("aria-busy", "false");
  roleInput.value = snapshot.role;
  document.title = `${pages[current]} · QNAP Revival`;
  document.querySelectorAll("#navigation a").forEach(link => {
    if (link.hash === "#" + current) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  if (animate) {
    view.classList.remove("reveal");
    requestAnimationFrame(() => view.classList.add("reveal"));
  }
  if (focused) {
    const replacement = Array.from(view.querySelectorAll("[data-action]")).find(element =>
      element.dataset.action === focused[0] && element.dataset.id === focused[1]);
    if (replacement && !replacement.disabled) replacement.focus({ preventScroll: true });
  }
  drawCharts();
}

function notice(message) {
  clearTimeout(toastTimer);
  toast.textContent = message;
  toastTimer = setTimeout(() => { toast.textContent = ""; }, 4300);
}

async function request(path, data) {
  const current = ++requestNumber;
  const response = await fetch(path, data ? {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Revival-CSRF": snapshot.csrf },
    body: JSON.stringify(data),
  } : {});
  const next = await response.json();
  if (!response.ok) throw new Error(next.error || "Operazione non riuscita.");
  if (current !== requestNumber) return;
  snapshot = next;
  freshness.textContent = "Ultimo aggiornamento " + formatTime(next.updated);
  const nextKey = JSON.stringify([next.role, next.state]);
  if (stateKey !== nextKey) {
    stateKey = nextKey;
    render();
  }
  if (next.message) notice(next.message);
}

view.addEventListener("click", event => {
  const control = event.target.closest("button[data-action]");
  if (!control) return;
  const { action, id, value, prompt } = control.dataset;
  chosen = { action };
  if (id) chosen.id = id;
  if (value) chosen.value = value === "true" ? true : value === "false" ? false : value;
  dialogTitle.textContent = control.textContent.trim();
  dialogCopy.textContent = prompt || "L’operazione modifica i dati di prova della console.";
  dialogInputBox.hidden = action !== "chassis.lcd";
  dialogInput.required = action === "chassis.lcd";
  dialogInput.value = action === "chassis.lcd" ? value : "";
  dialog.showModal();
  if (!dialogInputBox.hidden) dialogInput.focus();
});

document.querySelector("#cancel").addEventListener("click", () => dialog.close());
form.addEventListener("submit", async event => {
  event.preventDefault();
  if (dialogInput.required) chosen.value = dialogInput.value.trim();
  apply.disabled = true;
  try {
    await request("/api/action", chosen);
    dialog.close();
  } catch (error) {
    notice(error.message);
  } finally {
    apply.disabled = false;
  }
});
roleInput.addEventListener("change", async () => {
  roleInput.disabled = true;
  try {
    await request("/api/role", { role: roleInput.value });
  } catch (error) {
    notice(error.message);
  } finally {
    roleInput.disabled = false;
  }
});
document.querySelector(".skip").addEventListener("click", event => {
  event.preventDefault();
  view.focus();
});
addEventListener("hashchange", () => {
  render(true);
  view.focus({ preventScroll: true });
});
addEventListener("resize", () => { if (snapshot) drawCharts(); });

request("/api/state").catch(error => {
  view.setAttribute("aria-busy", "false");
  view.textContent = "Impossibile caricare la console locale. " + error.message;
});
setInterval(() => {
  if (!dialog.open && !roleInput.disabled) request("/api/state").catch(error => notice(error.message));
}, 3000);
