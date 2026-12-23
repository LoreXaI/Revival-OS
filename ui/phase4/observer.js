"use strict";
const summary = document.querySelector("#summary");
const status = document.querySelector("#availability");
const viewer = document.querySelector("#observer");
const dashboardContent = document.querySelector("#dashboard-content");
const sessionCheck = document.querySelector("#session-check");
sessionCheck.addEventListener("cancel", event => event.preventDefault());
const format = new Intl.NumberFormat("it-IT", {maximumFractionDigits: 1});
const noData = "Dato non disponibile";
const waiting = "In attesa di un secondo campione";
const samplePeriod = 15_000;
let sampleTimer;
let sampleRequest;
let last = null;
let latestSample;
let legacyTelemetry = false;
let sampleReceivedAt;
let currentRoute;
let nextSample = -Infinity;
let consecutiveFailures = 0;

const navigationPanel = document.querySelector("#view-nav");
const groups = Array.from(navigationPanel.querySelectorAll(".nav-section"), item => ({
  item,
  toggle: item.querySelector("button"),
  links: item.querySelector(".subnav"),
}));
const navigationToggle = document.querySelector("#navigation-toggle");
const navigationShade = document.querySelector("#navigation-shade");
const mobileNavigation = window.matchMedia("(max-width: 760px)");
const consoleMenu = document.querySelector("#console-menu");
const telemetryMeta = document.querySelector("#telemetry-meta");
const routeNotice = document.querySelector("#route-notice");
const brand = document.querySelector(".brand");
let viewTransition = 0;
let nativeFileAccess = false;
let administrator = false;
let filesOnly = false;
let sessionMode;
let sessionChecking = true;
let sessionValidation;
let finishSessionValidation;
let focusAfterSessionCheck = false;
const sessionReads = new AbortController();
let viewReads = new AbortController();
let packageEnabled = false;
let configurationCatalog;
const contextByEntry = new Map();
let displayedEntry;
let displayedURL;
let nextHistoryEntry = 0;
let trackingContext;

const routes = new Map([
  ["overview", {view: "overview", title: "Panoramica", telemetry: true}],
  ["storage", {view: "storage", group: "storage", page: "volumes", title: "Volumi e RAID", telemetry: true}],
  ["storage/disks", {view: "storage", group: "storage", page: "disks", title: "Dischi e SMART", telemetry: true}],
  ["storage/maintenance", {view: "storage", group: "storage", page: "maintenance", title: "Manutenzione", telemetry: true}],
  ["storage/events", {view: "storage", group: "storage", page: "events", title: "Eventi", telemetry: true}],
  ["storage/layout", {view: "layout", group: "storage", title: "Preparazione dischi", owner: true}],
  ["files", {view: "files", group: "access", title: "Esplora file", capability: "files"}],
  ["share-permissions", {view: "share-permissions", group: "access", title: "Permessi per cartella", owner: true, capability: "share-permissions"}],
  ["accounts", {view: "accounts", group: "access", title: "Utenti e gruppi Linux", owner: true}],
  ["access", {view: "access", group: "access", title: "Utenti Samba", owner: true}],
  ["settings/samba", {group: "access", title: "Samba (SMB)", menu: true}],
  ["settings/nfs", {group: "access", title: "NFS", menu: true}],
  ["services/sftp", {view: "sftp", group: "access", title: "SFTP dati", owner: true}],
  ["network-view", {view: "network-view", group: "network", page: "interfaces", title: "Interfacce e traffico", telemetry: true}],
  ["network-view/address", {view: "network-view", group: "network", page: "address", title: "Indirizzamento IPv4", owner: true}],
  ["network-view/https", {view: "network-view", group: "network", page: "https", title: "Accesso HTTPS", owner: true, native: true}],
  ["services/remote", {view: "remote", group: "network", title: "Accesso remoto", owner: true}],
  ["services/torrents", {view: "torrents", group: "applications", title: "Download Station", owner: true}],
  ["services/media", {view: "media", group: "applications", title: "Revival Media", owner: true, native: true, capability: "media"}],
  ["services", {view: "services", group: "system", title: "Stato dei servizi", owner: true}],
  ["settings/system", {group: "system", title: "Identità e orario", menu: true}],
  ["hardware", {view: "hardware", group: "system", title: "Hardware e ventola", telemetry: true}],
  ["settings/energy", {group: "system", title: "Energia e standby", menu: true, returnTo: "storage/disks"}],
  ["logs", {view: "logs", group: "system", title: "Log e diagnostica", owner: true}],
  ["apps", {view: "apps", group: "system", title: "Aggiornamenti e pacchetti", owner: true, capability: "packages"}],
  ["settings", {view: "configurations", group: "system", title: "Configurazioni", owner: true}],
  ["settings/maintenance", {group: "storage", title: "Pianificazione della manutenzione", returnTo: "storage/maintenance"}],
  ["settings/storage-protection", {group: "storage", title: "Protezione storage", returnTo: "storage/disks"}],
  ["settings/remote", {group: "network", title: "Impostazioni accesso remoto", returnTo: "services/remote"}],
  ["settings/rtorrent", {group: "applications", title: "Impostazioni rTorrent", returnTo: "services/torrents"}],
  ["settings/amule", {group: "applications", title: "Impostazioni aMule", returnTo: "services/torrents"}],
  ["settings/media", {group: "applications", title: "Impostazioni Revival Media", returnTo: "services/media"}],
]);
for (const [hash, route] of routes) {
  if (!hash.startsWith("settings/")) continue;
  Object.assign(route, {view: "settings", domain: hash.slice("settings/".length), owner: true});
}
const storageSections = new Map([
  ["storage", "Panoramica"], ["storage/disks", "SMART"], ["storage/layout", "Gestione RAID"],
]);
const storageMenu = element("nav", undefined, "storage-menu");
storageMenu.setAttribute("aria-label", "Dischi e volumi");
for (const [hash, label] of storageSections) {
  const link = element("a", label);
  link.href = "#" + hash;
  storageMenu.append(link);
}
for (const [hash, route] of routes) {
  if (storageSections.has(hash) && hash !== "storage") continue;
  if (!route.group || (route.domain && !route.menu)) continue;
  const branch = groups.find(item => item.item.dataset.group === route.group);
  const link = element("a", hash === "storage" ? "Dischi e volumi" : route.title);
  link.href = "#" + hash;
  if (route.domain) link.dataset.domain = route.domain;
  if (hash === "settings") link.className = "settings-nav";
  if (route.capability === "files") link.id = "files-nav";
  if (route.capability === "share-permissions") link.id = "share-permissions-nav";
  branch.links.append(link);
}
const navigation = Array.from(navigationPanel.querySelectorAll("a"));

function routeAvailable(route) {
  if (!route) return false;
  if (filesOnly) return route.view === "files";
  if (route.owner && !administrator) return false;
  if (route.native && !hasNativeSession()) return false;
  if (route.domain && configurationCatalog && !configurationCatalog.has(route.domain)) return false;
  if (route.capability === "packages") return packageEnabled;
  if (route.capability === "media") return document.body.dataset.mediaRuntime === "yes";
  if (route.capability === "files") return nativeFileAccess;
  if (route.capability === "share-permissions")
    return document.body.dataset.dashboardListener === "lan";
  return true;
}

function routeTitle(route) {
  return route.view === "sftp" && !hasNativeSession() ? "SFTP amministrativo" : route.title;
}

function routeFor(requested) {
  let hash = requested || (filesOnly ? "files" : "overview");
  if (hash === "system") hash = administrator ? "settings/system" : "hardware";
  const bay = /^storage\/disks\/bay\/([1-4])$/.exec(hash)?.[1];
  if (bay) hash = "storage/disks";
  const domain = /^settings\/([a-z][a-z0-9-]{0,31})$/.exec(hash)?.[1];
  const route = routes.get(hash) ?? (domain && {
    view: "settings", group: "system", domain, owner: true,
    title: configurationCatalog?.get(domain) || "Impostazioni",
  });
  const denied = route ? !routeAvailable(route) : false;
  if (route && !denied) return {hash, bay: bay ? Number(bay) : null, ...route, title: routeTitle(route)};
  const fallback = filesOnly ? "files" : "overview";
  return {
    hash: fallback, ...routes.get(fallback),
    notice: denied ? "Accesso non disponibile per questa destinazione." : "Destinazione sconosciuta.",
  };
}

function enablePackageManager() {
  packageEnabled = document.body.dataset.packageManager === "yes";
}

function setConfigurationCatalog(domains) {
  configurationCatalog = new Map(domains.map(item => [item.domain, item.title]));
  showView();
}

function setConfigurationTitle(domain, title) {
  if (currentRoute?.view !== "settings" || currentRoute.domain !== domain) return;
  const label = routes.get("settings/" + domain)?.title || title || "Impostazioni";
  document.querySelector("#settings-heading").textContent = label;
  document.title = label + " · Revival OS";
}

function historyEntry() {
  if (Number.isSafeInteger(history.state?.revivalEntry)) return history.state.revivalEntry;
  const entry = ++nextHistoryEntry;
  history.replaceState({...history.state, revivalEntry: entry}, "");
  return entry;
}

function viewContext() {
  return {
    y: window.scrollY,
    focus: viewer.contains(document.activeElement) ? document.activeElement : null,
  };
}

function showView(moveFocus = false) {
  if (!canRead()) {
    focusAfterSessionCheck ||= moveFocus;
    return;
  }
  const request = location.hash.slice(1);
  const route = routeFor(request === "observer" ? "" : request);
  const transition = ++viewTransition;
  const loading = window.revivalAssets.loadView(route);
  if (!loading) {
    showLoadedView(route, moveFocus);
    return;
  }
  suspendViewReads();
  currentRoute = undefined;
  scheduleRefresh();
  const state = document.querySelector("#view-loading");
  state.querySelector("h1").textContent = route.title;
  state.querySelector("p").textContent = "Apertura della vista…";
  state.querySelector("button").hidden = true;
  for (const view of document.querySelectorAll("main > .view")) view.hidden = view !== state;
  document.dispatchEvent(new CustomEvent("revival-view", {detail: {view: null, administrator}}));
  if (moveFocus) {
    showNavigation(false);
    consoleMenu.open = false;
    state.querySelector("h1").focus();
  }
  loading.then(() => {
    if (transition === viewTransition && canRead()) showLoadedView(route, moveFocus);
  }, () => {
    if (transition !== viewTransition || !canRead()) return;
    state.querySelector("p").textContent = "Impossibile aprire la vista.";
    state.querySelector("button").hidden = false;
  });
}

document.querySelector("#view-loading button").addEventListener("click", () => showView(true));

function suspendViewReads() {
  viewReads.abort();
  viewReads = new AbortController();
  stopTelemetry();
}

function showLoadedView(route, moveFocus) {
  const routeChanged = currentRoute?.hash !== route.hash || currentRoute?.bay !== route.bay;
  if (routeChanged) suspendViewReads();
  const entry = historyEntry();
  const entryChanged = entry !== displayedEntry;
  if (entryChanged && displayedEntry !== undefined) contextByEntry.set(displayedEntry, trackingContext ?? viewContext());
  const previousContext = entryChanged && contextByEntry.get(entry);
  currentRoute = route;
  displayedEntry = entry;
  displayedURL = location.href;
  const {view: next, group, page, domain, title, telemetry} = route;
  const inStorage = storageSections.has(route.hash);
  let currentLink;
  for (const link of navigation) {
    const linkHash = link.getAttribute("href").slice(1);
    const target = routes.get(linkHash);
    link.hidden = !routeAvailable(target);
    if (target?.view === "sftp") link.textContent = routeTitle(target);
    if (linkHash === (inStorage ? "storage" : route.hash) && !link.hidden) {
      link.setAttribute("aria-current", "page");
      currentLink = link;
    } else link.removeAttribute("aria-current");
  }
  for (const branch of groups) {
    const active = branch.item.dataset.group === group;
    branch.item.hidden = !Array.from(branch.links.children).some(link => !link.hidden);
    if (active && !currentLink) branch.toggle.setAttribute("aria-current", "location");
    else branch.toggle.removeAttribute("aria-current");
    if (routeChanged) toggleBranch(branch, active);
  }
  brand.href = filesOnly ? "#files" : "#overview";
  brand.setAttribute("aria-label", "Revival OS, " + (filesOnly ? "Esplora file" : "Panoramica"));
  routeNotice.hidden = !route.notice;
  if (route.notice) {
    routeNotice.querySelector("span").textContent = route.notice;
    const link = routeNotice.querySelector("a");
    link.href = "#" + route.hash;
    link.textContent = route.title;
  }
  for (const view of viewer.querySelectorAll(":scope > .view")) {
    view.hidden = view.id !== next;
    for (const pane of view.querySelectorAll("[data-page]")) pane.hidden = pane.dataset.page !== page;
  }
  const heading = document.querySelector(`#${next} h1`);
  if (!heading) return;
  heading.textContent = inStorage ? "Dischi e volumi" : title;
  storageMenu.hidden = !inStorage;
  if (inStorage) {
    for (const link of storageMenu.children) {
      const hash = link.hash.slice(1);
      link.hidden = !routeAvailable(routes.get(hash));
      if (hash === route.hash) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    }
    const header = heading.closest(".view-heading");
    if (header.nextElementSibling !== storageMenu) header.after(storageMenu);
  }
  document.title = title + " · Revival OS";
  if (next === "settings") {
    const link = document.querySelector("#settings-return");
    const target = routes.get(route.returnTo);
    link.hidden = !routeAvailable(target);
    if (!link.hidden) {
      link.href = "#" + route.returnTo;
      link.textContent = `Torna a ${routeTitle(target)}`;
    }
  }
  if (telemetry) {
    heading.closest(".view-heading")?.append(telemetryMeta);
    telemetryMeta.hidden = false;
  } else {
    telemetryMeta.hidden = true;
    viewer.prepend(telemetryMeta);
  }
  if (routeChanged && route.bay) pendingBayFocus = route.bay;
  if (!route.bay) pendingBayFocus = null;
  if (moveFocus) {
    showNavigation(false);
    consoleMenu.open = false;
    heading.focus({preventScroll: true});
    if (previousContext?.focus?.isConnected && !previousContext.focus.closest("[hidden]"))
      previousContext.focus.focus({preventScroll: true});
    window.scrollTo(0, previousContext?.y ?? 0);
  }
  document.dispatchEvent(new CustomEvent("revival-view", {detail: {view: next, page, domain, administrator}}));
  if (route.telemetry) {
    if (latestSample) renderView(latestSample, route);
    else if (consecutiveFailures) renderUnavailableStorage(route);
  }
  scheduleRefresh();
  trackingContext = viewContext();
}

function toggleBranch({toggle, links}, open) {
  toggle.setAttribute("aria-expanded", String(open));
  links.hidden = !open;
}

for (const branch of groups) {
  branch.toggle.addEventListener("click", () => {
    const open = branch.links.hidden;
    for (const other of groups) toggleBranch(other, open && other === branch);
  });
}

function showNavigation(open, restoreFocus = false) {
  navigationToggle.setAttribute("aria-expanded", String(open));
  navigationShade.hidden = !open;
  if (open) consoleMenu.open = false;
  if (restoreFocus) navigationToggle.focus();
}

function navigationOpen() {
  return navigationToggle.getAttribute("aria-expanded") === "true";
}

navigationToggle.addEventListener("click", () => {
  const opening = !navigationOpen();
  showNavigation(opening);
  if (opening) {
    const current = navigationPanel.querySelector("[aria-current=page]");
    const activeGroup = groups.find(branch => branch.item.dataset.group === currentRoute?.group && !branch.item.hidden);
    (current && !current.closest("[hidden]") ? current : activeGroup?.toggle ?? navigation[0]).focus();
  }
});
navigationShade.addEventListener("click", () => showNavigation(false, true));
consoleMenu.addEventListener("toggle", () => {
  if (consoleMenu.open) showNavigation(false);
});
mobileNavigation.addEventListener("change", () => showNavigation(false));
document.addEventListener("keydown", event => {
  if (event.key !== "Escape" || event.defaultPrevented || document.querySelector("dialog[open]")) return;
  if (navigationOpen()) {
    event.preventDefault();
    showNavigation(false, true);
  } else if (consoleMenu.open) {
    event.preventDefault();
    consoleMenu.open = false;
    consoleMenu.querySelector("summary").focus();
  }
});
document.addEventListener("focusin", event => {
  if (navigationOpen() && !navigationPanel.contains(event.target) && event.target !== navigationToggle)
    showNavigation(false);
  if (displayedURL === location.href && viewer.contains(event.target)) trackingContext = viewContext();
});
window.addEventListener("scroll", () => {
  if (displayedURL === location.href && trackingContext) trackingContext.y = window.scrollY;
}, {passive: true});

document.addEventListener("click", event => {
  if (event.defaultPrevented || event.button !== 0 || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  const link = event.target.closest("a[href^='#']");
  if (!link || link.target || link.hasAttribute("download")) return;
  const {hash} = link;
  if (hash === "#observer") {
    event.preventDefault();
    viewer.querySelector(":scope > .view:not([hidden]) h1")?.focus();
    return;
  }
  if (!routes.has(hash.slice(1)) && !hash.startsWith("#settings/") && !hash.startsWith("#storage/disks/bay/")) return;
  event.preventDefault();
  if (link.id === "settings-return" && history.state?.revivalFrom === hash) {
    history.back();
    return;
  }
  trackingContext = viewContext();
  if (hash !== location.hash) {
    const entry = {revivalEntry: ++nextHistoryEntry};
    const target = routes.get(hash.slice(1))?.returnTo;
    if (target && target === currentRoute?.hash) entry.revivalFrom = "#" + target;
    history.pushState(entry, "", hash);
  }
  showView(true);
});

if ("scrollRestoration" in history) history.scrollRestoration = "manual";
function canRead() {
  return Boolean(sessionMode) && !sessionChecking && !document.hidden;
}

function hasNativeSession() {
  return sessionMode === "native" || sessionMode === "files";
}

function pauseSession({cover = true} = {}) {
  sessionChecking = true;
  if (cover && !sessionCheck.open) sessionCheck.showModal();
  sessionValidation ??= new Promise(resolve => { finishSessionValidation = resolve; });
  stopTelemetry();
  scheduleRefresh();
  document.dispatchEvent(new Event("revival-session-paused"));
}

function endSession() {
  pauseSession();
  dashboardContent.hidden = true;
  sessionMode = undefined;
  sessionReads.abort();
  completeSessionValidation();
  latestSample = previousTraffic = cpuUsage = undefined;
  trafficSamples.length = 0;
  sampleReceivedAt = undefined;
  for (const view of viewer.querySelectorAll(":scope > .view")) view.hidden = true;
  document.dispatchEvent(new CustomEvent("revival-view", {detail: {}}));
}

function completeSessionValidation() {
  finishSessionValidation?.();
  finishSessionValidation = undefined;
  sessionValidation = undefined;
}

function resumeView() {
  if (!canRead()) return;
  if (!currentRoute || focusAfterSessionCheck) {
    const moveFocus = focusAfterSessionCheck;
    focusAfterSessionCheck = false;
    showView(moveFocus);
  } else {
    scheduleRefresh();
    document.dispatchEvent(new Event("revival-session-ready"));
  }
}

async function setSession(mode, signal) {
  signal?.throwIfAborted();
  if (sessionReads.signal.aborted) return;
  if (!sessionMode) {
    filesOnly = mode === "files";
    if (mode === "native" || filesOnly) {
      nativeFileAccess = true;
      document.body.classList.toggle("files-only", filesOnly);
    }
    if (mode === "native") enablePackageManager();
    if (mode === "native" || mode === "certificate") await administration(signal);
    signal?.throwIfAborted();
    if (sessionReads.signal.aborted) return;
    sessionMode = mode;
  }
  sessionChecking = false;
  completeSessionValidation();
  dashboardContent.hidden = false;
  sessionCheck.close();
  resumeView();
}

window.revivalDashboard = {showView, request: panelRequest, setSession, pauseSession, endSession, canRead, hasNativeSession,
  formatUTC: scheduleDate, elapsedText, raidAction: action => raidActions.get(action),
  setConfigurationCatalog, setConfigurationTitle, recentTelemetry};
function restoreRoute() {
  if (displayedURL !== location.href || history.state?.revivalEntry !== displayedEntry) showView(true);
}
window.addEventListener("popstate", restoreRoute);
window.addEventListener("hashchange", restoreRoute);

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text ?? "n.d.";
  if (className) node.className = className;
  return node;
}

function measurement(value, unit, factor = 1) {
  if (!finite(value)) return noData;
  return format.format(value / factor) + " " + unit;
}

function metric(name, value) {
  const node = element("div");
  node.append(element("dt", name), element("dd", value));
  return node;
}

function table(id, labels, values, row, empty, sort = true) {
  const section = document.getElementById(id);
  const oldWrap = section.querySelector(".table-wrap");
  if (!Array.isArray(values) || values.length === 0) {
    if (oldWrap?.contains(document.activeElement))
      document.getElementById(id + "-heading")?.focus({preventScroll: true});
    section.replaceChildren(element("p", Array.isArray(values) ? empty : noData, "loading"));
    return;
  }
  const records = sort ? [...values].sort((a, b) => String(a.name).localeCompare(String(b.name))) : values;
  const rows = records.map(row);
  const revision = JSON.stringify(rows);
  if (oldWrap?.dataset.revision === revision) return;
  const wrap = oldWrap ?? element("div", undefined, "table-wrap");
  wrap.tabIndex = 0;
  wrap.setAttribute("role", "region");
  wrap.setAttribute("aria-labelledby", id + "-heading");
  wrap.dataset.revision = revision;
  const table = element("table");
  table.setAttribute("aria-labelledby", id + "-heading");
  const thead = element("thead");
  const header = element("tr");
  for (const label of labels) {
    const th = element("th", label);
    th.scope = "col";
    header.append(th);
  }
  thead.append(header);
  const tbody = element("tbody");
  for (const fields of rows) {
    const tr = element("tr");
    fields.forEach((value, index) => {
      const field = element(index ? "td" : "th", value);
      if (!index) field.scope = "row";
      tr.append(field);
    });
    tbody.append(tr);
  }
  table.append(thead, tbody);
  wrap.replaceChildren(table);
  if (!oldWrap) section.replaceChildren(wrap);
}

const storageStates = new Map([
  ["healthy", "Regolare"], ["degraded", "Degradato"], ["busy", "Operazione in corso"],
  ["absent", "Array assente"], ["unmanaged", "Array non gestito"],
  ["unavailable", "Non disponibile"], ["warning", "Attenzione"], ["failed", "Errore SMART"],
  ["standby", "In standby"], ["power-unknown", "Stato energetico sconosciuto"],
  ["deferred", "Controllo rinviato"],
]);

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
const alertMessages = new Map([
  ["smart-warning", "Anomalia SMART"], ["smart-failure", "SMART fallito"], ["disk-degrading", "Deterioramento del disco"],
  ["raid-degraded", "RAID degradato"], ["raid-rebuild", "Ricostruzione RAID in corso"],
  ["space-low", "Spazio in esaurimento"], ["volume-full", "Spazio critico"],
  ["filesystem-unavailable", "Filesystem non disponibile"],
  ["heat", "Temperatura elevata"], ["fan-fault", "Guasto ventola"], ["protective-shutdown", "Arresto protettivo"],
  ["sata-errors", "Errori SATA"], ["scsi-timeouts", "Timeout di I/O"], ["ext4-errors", "Errori ext4"],
]);
const smartLegend = document.querySelector("#smart-legend");
const smartLegendTrigger = document.querySelector("#smart-legend-open");
smartLegendTrigger.addEventListener("click", () => {
  smartLegendTrigger.focus({preventScroll: true});
  smartLegend.showModal();
});

const storageTechnical = document.querySelector("#storage-technical");
document.querySelector("#storage-technical-toggle").addEventListener("click", event => {
  storageTechnical.hidden = !storageTechnical.hidden;
  event.currentTarget.setAttribute("aria-expanded", String(!storageTechnical.hidden));
});

const smartDiskList = document.querySelector("#storage-smart");
let smartDiskRevision = "";
let pendingBayFocus;
const hardwareAlert = document.querySelector("#storage-hardware-alert");
const hardwareMessage = document.querySelector("#storage-hardware-message");
const hardwareAck = document.querySelector("#storage-hardware-ack");
const hardwareFeedback = document.querySelector("#storage-hardware-feedback");
let hardwareAlertId = "";
let lastAcknowledgedAlert = "";

function activeStorageAlert(alert) {
  return /^[0-9a-f]{32}$/.test(alert?.id ?? "") && ["warning", "error"].includes(alert?.severity);
}

function alertBay(alert) {
  return Number.isInteger(alert?.bay) && alert.bay >= 1 && alert.bay <= 4 ? alert.bay : null;
}

function renderHardwareAlert(alert) {
  const valid = activeStorageAlert(alert);
  hardwareAlert.hidden = !valid;
  const id = valid ? alert.id : "";
  if (hardwareAlertId !== id) {
    hardwareAlertId = id;
    hardwareFeedback.textContent = "";
    hardwareAck.removeAttribute("aria-disabled");
  }
  if (!valid) return;
  const acknowledged = alert.acknowledged === true || lastAcknowledgedAlert === id;
  const bay = alertBay(alert);
  hardwareAlert.dataset.health = alert.severity === "error" ? "critical" : "attention";
  const message = [alert.severity === "error" ? "Errore attivo" : "Avviso attivo",
    bay && "Baia " + bay, alertMessages.get(alert.code) ?? "Anomalia hardware"].filter(Boolean).join(" · ");
  if (hardwareMessage.textContent !== message) hardwareMessage.textContent = message;
  hardwareAck.hidden = !administrator || !hasNativeSession() || acknowledged;
  if (acknowledged) hardwareFeedback.textContent = "Presa visione registrata";
}

hardwareAck.addEventListener("click", async () => {
  const id = hardwareAlertId;
  if (!administrator || !id || hardwareAck.getAttribute("aria-disabled") === "true") return;
  hardwareAck.setAttribute("aria-disabled", "true");
  try {
    const reply = await panelRequest("/api/storage-alert", {id});
    if (reply.schema !== 1 || reply.acknowledged !== true) throw new Error("Conferma non disponibile.");
    lastAcknowledgedAlert = id;
    if (hardwareAlertId === id) {
      hardwareFeedback.textContent = "Presa visione registrata";
      const restoreFocus = document.activeElement === hardwareAck;
      hardwareAck.hidden = true;
      if (restoreFocus) hardwareMessage.focus({preventScroll: true});
    }
  } catch (error) {
    if (hardwareAlertId === id) hardwareFeedback.textContent = error.message;
  } finally {
    if (hardwareAlertId === id) hardwareAck.removeAttribute("aria-disabled");
  }
});

// storage-health runs every five minutes. Allow another two polling intervals.
const storageMaxAge = 330;

function storageAge({uptime_seconds: now, storage_health: health}) {
  const then = health?.uptime_seconds;
  if (health?.schema === 1 && finite(then) && then >= 0 && finite(now) && now >= then) return now - then;
}

function elapsedText(age) {
  return (age < 60 ? measurement(age, "s") : duration(age)) + " fa";
}

function smartAgeText(age, freshness) {
  if (!finite(age) || age < 0) return "Campione non disponibile";
  const elapsed = elapsedText(age);
  if (freshness === "unavailable") return "Campione non disponibile · Ultimo " + elapsed;
  return (freshness === "stale" ? "Campione scaduto · " : "Campione ") + elapsed;
}

function smartLabel(value) {
  if (typeof value !== "string" || !value.trim()) return "";
  return value.trim().slice(0, 100);
}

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
    element("p", undefined, "field-hint smart-energy-summary"));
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

function renderSmartDiskMeta(node, disk) {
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

const protectionSection = document.querySelector("#storage-protection");
const protectionMode = document.querySelector("#storage-protection-mode");
const protectionDetails = document.querySelector("#storage-protection-details");
const protectionSettings = document.querySelector("#storage-protection-settings");
const protectionModes = new Map([
  ["normal", "Attività regolare"], ["warning", "Avviso attivo"], ["limited", "Attività limitate"],
  ["paused", "Attività sospese"], ["shutdown", "Arresto protettivo"],
]);
const storageAvailability = new Map([
  ["read-write", "Lettura e scrittura"], ["read-only", "Sola lettura"],
  ["unmounted", "Non montato"], ["unknown", "Non determinato"],
]);
const raidActions = new Map([
  ["recover", "Ricostruzione"], ["repair", "Riparazione"], ["frozen", "Sincronizzazione sospesa"],
  ["resync", "Risincronizzazione"], ["check", "Verifica"], ["reshape", "Riconfigurazione"],
]);
const arrayHealth = new Map([
  ["clean", "Regolare"], ["active", "Attivo"], ["active-idle", "Attivo"],
  ["readonly", "Sola lettura"], ["read-auto", "Sola lettura automatica"],
  ["inactive", "Inattivo"], ["degraded", "Degradato"], ...raidActions,
]);
const volumeServices = new Map([["smb", "SMB"], ["nfs", "NFS"], ["rtorrent", "rTorrent"], ["amule", "aMule"], ["media", "Revival Media"]]);
const capacityLabels = new Map([["warning", alertMessages.get("space-low")], ["critical", alertMessages.get("volume-full")]]);
let protectionRevision = "";

function renderStorageProtection(protection) {
  const mode = protectionModes.get(protection?.mode);
  protectionSection.hidden = !mode;
  protectionSettings.hidden = !mode || !administrator;
  if (!mode) return;
  protectionMode.textContent = [
    mode, alertMessages.get(protection.reason), smartLabel(protection.reason_volume),
    protection.shutdown_armed === true ? "Arresto protettivo abilitato" : "",
  ].filter(Boolean).join(" · ");
  const arrays = Array.isArray(protection.arrays) ? protection.arrays.slice(0, 12) : [];
  const volumes = Array.isArray(protection.volumes) ? protection.volumes.slice(0, 12) : [];
  const revision = JSON.stringify([arrays, volumes]);
  if (revision === protectionRevision) return;
  protectionRevision = revision;
  protectionDetails.replaceChildren();
  if (arrays.length) {
    protectionDetails.append(element("h3", "Array RAID"),
      smartTable("Array RAID", ["Array", "Livello", "Stato", "Membri mancanti", "Guasti ancora tollerati", "Disponibilità"],
        arrays.map(array => [
          array.name, smartLabel(array.level).toUpperCase(), arrayHealth.get(array.state) ?? storageStates.get(array.state) ?? null,
          array.missing, array.tolerance_remaining, storageAvailability.get(array.availability),
        ])));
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
  const raid = storageStates.get(health?.raid?.state) ?? "Non determinato";
  const mounts = Array.isArray(data.mounts) ? data.mounts.filter(mount =>
    typeof mount.name === "string" && (mount.name === "/srv/revival/data" || /^\/srv\/revival\/volumes\/[^/]+$/.test(mount.name))) : null;
  const reportedVolumes = Array.isArray(data.storage_protection?.volumes) && data.storage_protection.volumes.length
    ? data.storage_protection.volumes : null;
  const confirmed = disks.filter(disk => disk.health === "good" && disk.freshness === "fresh").length;
  const diskRisk = ["critical", "degrading", "attention"].find(level => disks.some(disk => disk.health === level));
  const hasHardwareAlert = activeStorageAlert(data.storage_alert);
  const raidRisk = health?.raid?.state === "degraded" ? "degrading"
    : health?.raid?.state === "unavailable" ? "attention" : null;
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
  renderHardwareAlert(data.storage_alert);
  renderStorageProtection(data.storage_protection);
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

const eventSection = document.querySelector("#storage-notifications");
const eventList = document.querySelector("#storage-event-list");
const eventLevel = document.querySelector("#storage-event-level");
const eventFilter = document.querySelector("#storage-event-filter");
const eventEmpty = document.querySelector("#storage-event-empty");
const eventClear = document.querySelector("#storage-event-clear");
const eventFeedback = document.querySelector("#storage-event-feedback");
const eventSummary = document.querySelector("#latest-storage-alert");
const eventSummaryLabel = document.querySelector("#latest-storage-alert-label");
const eventSummaryLink = eventSummary.querySelector("a");
const eventReset = document.querySelector("#storage-event-reset");
const eventWindow = document.querySelector("#storage-event-window");
const eventLevels = new Map([["error", "Errore"], ["warning", "Avviso"], ["info", "Informazione"]]);
const dateFormat = new Intl.DateTimeFormat("it-IT", {dateStyle: "short", timeStyle: "medium"});
const utcDateFormat = new Intl.DateTimeFormat("it-IT", {dateStyle: "short", timeStyle: "short", timeZone: "UTC"});
let recentEvents = [];
let eventRevision = "";
let eventHistoryAvailable = false;
let eventHistoryRevision = "";
let eventClearPending = false;

function timestamp(seconds) {
  return finite(seconds) && seconds > 0 && seconds <= 8.64e12 ? new Date(seconds * 1000) : null;
}

function scheduleDate(seconds) {
  const date = timestamp(seconds);
  return date ? utcDateFormat.format(date) + " UTC" : "";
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

function storageMaintenance(data) {
  window.revivalAssets.renderStorageMaintenance(data.storage_maintenance,
    routeAvailable(routes.get("settings/maintenance")), data.storage_workload, data.uptime_seconds,
    data === latestSample ? Math.floor((performance.now() - sampleReceivedAt) / 1000) : 0);
}

function renderEvents() {
  const search = eventFilter.value.trim().toLocaleLowerCase("it-IT");
  const matches = recentEvents.filter(event => (!eventLevel.value || event.severity === eventLevel.value) &&
    (!search || (event.message + " " + event.code).toLocaleLowerCase("it-IT").includes(search)));
  eventEmpty.textContent = recentEvents.length ? "Nessun evento corrisponde ai filtri" : "Nessun evento registrato";
  eventReset.hidden = !search && !eventLevel.value;
  eventEmpty.hidden = !eventHistoryAvailable || matches.length !== 0;
  eventList.replaceChildren(...matches.map(event => {
    const row = element("li");
    const level = element("span", eventLevels.get(event.severity), "status");
    const date = timestamp(event.time);
    level.dataset.level = event.severity;
    const time = element("time", date ? dateFormat.format(date) : "Orario non disponibile");
    if (date) time.dateTime = date.toISOString();
    row.append(level, element("p", event.message), time);
    return row;
  }));
}

function showOverviewAlert(alert) {
  const valid = activeStorageAlert(alert);
  eventSummary.hidden = !valid;
  if (!valid) return;
  const bay = alertBay(alert);
  const acknowledged = alert.acknowledged === true || lastAcknowledgedAlert === alert.id;
  eventSummary.dataset.level = alert.severity;
  const label = [alert.severity === "error" ? "Errore attivo" : "Avviso attivo", bay && "Baia " + bay,
    alertMessages.get(alert.code) ?? "Anomalia hardware", acknowledged && "Presa visione registrata"]
    .filter(Boolean).join(" · ");
  if (eventSummaryLabel.textContent !== label) eventSummaryLabel.textContent = label;
  const capacityAlert = alert.code === "space-low" || alert.code === "volume-full";
  eventSummaryLink.href = bay ? "#storage/disks/bay/" + bay : capacityAlert ? "#storage" : "#storage/disks";
  eventSummaryLink.dataset.route = capacityAlert ? "storage" : "storage/disks";
  const destination = capacityAlert ? "Volumi e RAID" : "Dischi e SMART";
  if (eventSummaryLink.textContent !== destination) eventSummaryLink.textContent = destination;
}

function storageEvents(data) {
  const sample = data.storage_events;
  eventHistoryAvailable = sample?.schema === 1 && Array.isArray(sample.events);
  const next = eventHistoryAvailable ? sample.events.filter(event => event && eventLevels.has(event.severity) &&
    typeof event.code === "string" && typeof event.message === "string").slice(-32) : [];
  next.sort((first, second) => (timestamp(second.time) ?? 0) - (timestamp(first.time) ?? 0));
  eventSection.hidden = false;
  eventHistoryRevision = eventHistoryAvailable && /^[0-9a-f]{64}$/.test(sample.revision ?? "") ? sample.revision : "";
  eventClear.hidden = !administrator || !eventHistoryRevision;
  eventClear.disabled = eventClearPending || !next.length;
  const dated = next.map(event => timestamp(event.time)).filter(Boolean);
  const windowText = !eventHistoryAvailable ? "Registro non disponibile"
    : dated.length ? `Eventi registrati dal ${dateFormat.format(dated.at(-1))} al ${dateFormat.format(dated[0])}` : "";
  if (eventWindow.textContent !== windowText) eventWindow.textContent = windowText;
  const revision = JSON.stringify([eventHistoryAvailable, next]);
  if (revision !== eventRevision) {
    eventRevision = revision;
    recentEvents = next;
    renderEvents();
  }
}

eventLevel.addEventListener("change", renderEvents);
eventFilter.addEventListener("input", renderEvents);
eventReset.addEventListener("click", () => {
  eventLevel.value = "";
  eventFilter.value = "";
  eventFilter.focus();
  renderEvents();
});
eventClear.addEventListener("click", async () => {
  const revision = eventHistoryRevision;
  if (!administrator || !revision || eventClear.disabled ||
      !window.confirm("Svuotare lo storico degli eventi storage? Gli avvisi attivi e lo storico SMART resteranno disponibili.")) return;
  eventClearPending = true;
  eventClear.disabled = true;
  eventFeedback.textContent = "Svuotamento dello storico…";
  try {
    const reply = await panelRequest("/api/storage-events?action=clear-history", {revision});
    if (reply.schema !== 1 || reply.cleared !== true) throw new Error("Conferma non disponibile.");
    if (latestSample?.storage_events?.revision === revision) {
      latestSample.storage_events = {...latestSample.storage_events, events: []};
      if (currentRoute?.view === "storage" && currentRoute.page === "events") renderView(latestSample, currentRoute);
    }
    eventFeedback.textContent = "Storico storage svuotato.";
    stopTelemetry();
    nextSample = -Infinity;
    scheduleRefresh();
  } catch (error) {
    eventFeedback.textContent = error.message;
    if (error.status === 409) refresh();
  } finally {
    eventClearPending = false;
    eventClear.disabled = !recentEvents.length;
  }
});

function finite(value) {
  return typeof value === "number" && Number.isFinite(value);
}

function bytes(value) {
  if (!finite(value) || value < 0) return noData;
  if (value >= 1e12) return measurement(value, "TB", 1e12);
  return measurement(value, "GB", 1e9);
}

function duration(seconds) {
  if (!finite(seconds) || seconds < 0) return noData;
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor(seconds / 60) % 60;
  return hours >= 24 ? `${Math.floor(hours / 24)} g ${hours % 24} h`
    : hours > 0 ? `${hours} h ${minutes} min` : `${minutes} min`;
}

function raidSummary(data) {
  const health = data.storage_health;
  const raid = health?.schema === 1 ? health.raid : null;
  const state = raid?.state;
  let label = storageStates.get(state) ?? noData;
  if (["healthy", "busy", "degraded"].includes(state)) {
    const action = raidActions.get(raid.sync_action);
    if (state === "degraded" || raid.degraded === 1 || raid.degraded === 2)
      label = action ? "Degradato · " + action : "Degradato";
    else if (action) label = raid.sync_action === "check" ? "Verifica in corso" : action;
  }
  const age = storageAge(data);
  if (age > storageMaxAge) label = "Ultima rilevazione · " + label;
  if (!finite(age)) label += " · Età sconosciuta";
  const status = document.querySelector("#raid-status");
  if (status.textContent !== "RAID " + label) status.textContent = "RAID " + label;
  return finite(age) ? label + " · " + elapsedText(age) : label;
}

function showVolume(data) {
  const hasMounts = Array.isArray(data.mounts);
  const mount = hasMounts ? data.mounts.find(item => item.name === "/srv/revival/data") : null;
  const volume = document.querySelector("#volume-overview");
  const {available_bytes: available, total_bytes: total} = mount ?? {};
  const capacityKnown = finite(total) && total > 0 && finite(available) && available >= 0 && available <= total;
  const access = mount?.readonly === true ? "Sola lettura" : mount?.readonly === false ? "Lettura e scrittura" : noData;
  const mountState = mount ? "Montato" : hasMounts ? "Non montato" : noData;
  const facts = element("dl", undefined, "volume-facts");
  facts.append(
    metric("Mount", mountState),
    metric("Accesso", access),
    metric("RAID", raidSummary(data)),
  );
  volume.replaceChildren(facts, element("p", capacityKnown
    ? `${bytes(available)} disponibili su ${bytes(total)}` : "Capacità non disponibile", "volume-capacity"));
  if (!capacityKnown) return;
  const progress = element("progress");
  progress.max = total;
  progress.value = total - available;
  progress.setAttribute("aria-label", "Spazio usato");
  volume.append(element("span", "Spazio usato " + measurement(progress.value / total * 100, "%")), progress);
}

const trafficChart = document.querySelector("#traffic-chart");
const networkTraffic = document.querySelector("#network-traffic");
const historyTable = document.querySelector("#traffic-data");
const trafficSamples = [];
const maxInterval = 30;
const maxAge = maxInterval + 1;
let previousTraffic;
let trafficTime = 0;
let trafficUnavailable;

function speed(value) {
  if (!finite(value)) return noData;
  return value >= 1048576 ? measurement(value, "MiB/s", 1048576) : measurement(value, "KiB/s", 1024);
}

function measureTraffic(data, elapsed, comparable) {
  const ports = new Map();
  for (const port of Array.isArray(data.network) ? data.network : []) {
    if (/^eth[0-9]+$/.test(port?.name)) ports.set(port.name, port);
  }
  const valid = finite(data.uptime_seconds) && data.uptime_seconds >= 0 && ports.size &&
    [...ports.values()].every(port => counter(port.rx_bytes) && counter(port.tx_bytes));
  const rates = new Map();
  let rx = 0, tx = 0;
  if (previousTraffic) {
    const wallTime = (sampleReceivedAt - previousTraffic.received) / 1000;
    const samePorts = valid && !trafficUnavailable && ports.size === previousTraffic.ports.size;
    if (samePorts && elapsed === 0 && [...ports].every(([name, port]) => {
      const old = previousTraffic.ports.get(name);
      return old && port.rx_bytes === old.rx_bytes && port.tx_bytes === old.tx_bytes;
    })) return;
    comparable &&= samePorts && wallTime <= maxAge;
    if (comparable) {
      for (const [name, port] of ports) {
        const old = previousTraffic.ports.get(name);
        if (!old || port.rx_bytes < old.rx_bytes || port.tx_bytes < old.tx_bytes) {
          comparable = false;
          break;
        }
        const rate = {rx: (port.rx_bytes - old.rx_bytes) / elapsed, tx: (port.tx_bytes - old.tx_bytes) / elapsed};
        rates.set(name, rate);
        rx += rate.rx;
        tx += rate.tx;
      }
    }
    trafficTime += elapsed > 0 ? elapsed : Math.max(1, wallTime);
    trafficSamples.push({
      at: trafficTime, received: sampleReceivedAt, duration: elapsed,
      rx: comparable ? rx : null, tx: comparable ? tx : null,
      ports: comparable ? [...ports.keys()].join(", ") : "",
    });
  }
  previousTraffic = {ports, rates, received: sampleReceivedAt};
  trafficUnavailable = !valid;
  pruneTraffic(sampleReceivedAt);
}

function pruneTraffic(now = performance.now()) {
  while (trafficSamples.length > 25 ||
      (trafficSamples.length && (trafficTime - trafficSamples[0].at > 300 || now - trafficSamples[0].received > 300_000)))
    trafficSamples.shift();
}

function trafficAge(point) {
  return Math.max(trafficTime - point.at, (performance.now() - point.received) / 1000);
}

function currentTrafficRate() {
  const point = trafficSamples.at(-1);
  return !trafficUnavailable && finite(point?.rx) && trafficAge(point) <= maxAge ? point : undefined;
}

function unavailableTrafficText() {
  return trafficUnavailable || trafficSamples.length ||
    (previousTraffic && (performance.now() - previousTraffic.received) / 1000 > maxAge)
    ? "Velocità non disponibile" : waiting;
}

function renderOverviewTraffic() {
  pruneTraffic();
  const rate = currentTrafficRate();
  const output = document.querySelector("#overview-traffic");
  if (!rate) {
    output.textContent = unavailableTrafficText();
    return;
  }
  output.replaceChildren(element("span", "Ricezione " + speed(rate.rx), "traffic-rx"),
    " · ", element("span", "Invio " + speed(rate.tx), "traffic-tx"));
}

function renderTraffic() {
  if (!networkTraffic.open) return;
  pruneTraffic();
  const points = trafficSamples.filter(point => finite(point.rx));
  const latest = points.at(-1);
  document.querySelector("#traffic-rx").textContent = speed(latest?.rx);
  document.querySelector("#traffic-tx").textContent = speed(latest?.tx);
  document.querySelector("#traffic-ports").textContent = latest ? "Interfacce aggregate · " + latest.ports : "";
  const period = document.querySelector("#traffic-period");
  const starting = trafficSamples[0];
  const elapsed = starting ? trafficTime - starting.at : 0;
  period.textContent = latest
    ? `Ultimo intervallo valido di ${format.format(latest.duration)} s · ${format.format(Math.floor(trafficAge(latest)))} s fa` +
      (elapsed > 0 ? ` · ${points.length} intervalli validi in ${format.format(elapsed)} s` : "")
    : "";
  const empty = document.querySelector("#traffic-empty");
  empty.hidden = Boolean(currentTrafficRate());
  if (!empty.hidden) empty.textContent = unavailableTrafficText();
  trafficChart.parentElement.hidden = !latest;
  historyTable.hidden = !latest;
  if (historyTable.open && latest) {
    table("traffic-table", ["Fine intervallo", "Durata", "Ricezione", "Invio", "Interfacce"],
      trafficSamples, point => [point.at === trafficTime ? "Ultimo campione" : `${format.format(trafficTime - point.at)} s prima`,
        finite(point.rx) ? measurement(point.duration, "s") : "Lacuna", speed(point.rx), speed(point.tx),
        point.ports || noData], "Nessun intervallo disponibile", false);
  }
  drawTraffic();
}

function drawTraffic() {
  if (!networkTraffic.open || trafficChart.parentElement.hidden) return;
  const width = trafficChart.clientWidth;
  const height = trafficChart.clientHeight;
  if (!width || !height) return;
  const pixelRatio = window.devicePixelRatio || 1;
  trafficChart.width = Math.round(width * pixelRatio);
  trafficChart.height = Math.round(height * pixelRatio);
  const context = trafficChart.getContext("2d");
  if (!context) return;
  context.scale(pixelRatio, pixelRatio);
  const colors = getComputedStyle(document.body);
  const max = Math.max(1024, ...trafficSamples.flatMap(({rx, tx}) => [rx ?? 0, tx ?? 0]));
  const unit = max >= 1048576 ? "MiB/s" : "KiB/s";
  const factor = unit === "MiB/s" ? 1048576 : 1024;
  const ceiling = Math.ceil(2 * max / factor) / 2;
  const left = 64;
  const top = 30;
  const right = width - 7;
  const bottom = height - 33;
  const span = Math.max(30, trafficTime - trafficSamples[0].at);
  const x = at => right - (trafficTime - at) * (right - left) / span;
  const y = value => bottom - value * (bottom - top) / (ceiling * factor);
  context.strokeStyle = colors.getPropertyValue("--control-line");
  context.fillStyle = colors.getPropertyValue("--muted");
  context.font = "12px system-ui, sans-serif";
  context.textBaseline = "middle";
  context.fillText(unit, 0, 11);
  for (const fraction of [0, .5, 1]) {
    const row = y(ceiling * factor * fraction);
    context.fillText(format.format(ceiling * fraction), 0, row);
    context.beginPath();
    context.moveTo(left, row);
    context.lineTo(right, row);
    context.stroke();
  }
  context.textBaseline = "alphabetic";
  context.fillText(`−${format.format(span)} s`, left, bottom + 18);
  context.textAlign = "right";
  context.fillText("Ultimo campione", right, bottom + 18);
  for (const [series, color, dash] of [["rx", "--accent", []], ["tx", "--traffic-tx", [5, 4]]]) {
    context.strokeStyle = colors.getPropertyValue(color);
    context.fillStyle = context.strokeStyle;
    context.setLineDash(dash);
    context.lineWidth = 2;
    let lastPoint;
    for (const point of trafficSamples) {
      if (!finite(point[series])) {
        lastPoint = null;
        continue;
      }
      const coordinates = [x(point.at), y(point[series])];
      context.beginPath();
      if (lastPoint) {
        context.moveTo(...lastPoint);
        context.lineTo(...coordinates);
        context.stroke();
      }
      context.beginPath();
      context.arc(...coordinates, 2.5, 0, 2 * Math.PI);
      context.fill();
      lastPoint = coordinates;
    }
  }
}
networkTraffic.addEventListener("toggle", renderTraffic);
historyTable.addEventListener("toggle", renderTraffic);
window.addEventListener("resize", drawTraffic);

function applyTheme(light) {
  const toggle = document.querySelector("#theme-toggle");
  document.body.dataset.theme = light ? "light" : "dark";
  document.documentElement.dataset.revivalTheme = document.body.dataset.theme;
  toggle.setAttribute("aria-pressed", String(light));
  toggle.textContent = light ? "Tema scuro" : "Tema chiaro";
  drawTraffic();
}
try { applyTheme(localStorage.getItem("revival-theme") !== "dark"); }
catch { applyTheme(true); }
document.querySelector("#theme-toggle").addEventListener("click", () => {
  const light = document.body.dataset.theme !== "light";
  applyTheme(light);
  try { localStorage.setItem("revival-theme", light ? "light" : "dark"); }
  catch { /* Theme remains active for this document. */ }
});

let cpuUsage;

function counter(value) {
  return Number.isSafeInteger(value) && value >= 0;
}

function validCpu(cpu) {
  return counter(cpu?.busy_ticks) && counter(cpu.total_ticks) && cpu.busy_ticks <= cpu.total_ticks;
}

function display(data) {
  const received = performance.now();
  const then = latestSample?.uptime_seconds;
  const elapsed = finite(then) && then >= 0 && finite(data.uptime_seconds) ? data.uptime_seconds - then : 0;
  const comparable = !consecutiveFailures && elapsed > 0 && elapsed <= maxInterval &&
    received - sampleReceivedAt <= maxAge * 1000;
  const cpu = data.cpu;
  const valid = validCpu(cpu) && finite(data.uptime_seconds) && data.uptime_seconds >= 0;
  cpuUsage = valid ? waiting : noData;
  if (comparable && valid && validCpu(latestSample.cpu)) {
    const busy = cpu.busy_ticks - latestSample.cpu.busy_ticks;
    const total = cpu.total_ticks - latestSample.cpu.total_ticks;
    if (total > 0 && busy >= 0 && busy <= total)
      cpuUsage = measurement(100 * busy / total, "%") + " su " + measurement(elapsed, "s");
  }
  latestSample = data;
  sampleReceivedAt = received;
  measureTraffic(data, elapsed, comparable);
  if (currentRoute) renderView(data, currentRoute);
}

function recentTelemetry() {
  if (canRead() && performance.now() - sampleReceivedAt < samplePeriod)
    return {data: latestSample, receivedAt: sampleReceivedAt};
}

const interfaceStates = new Map([
  ["up", "Attiva"], ["down", "Inattiva"], ["unknown", "Stato sconosciuto"], ["dormant", "In attesa"],
  ["lowerlayerdown", "Collegamento inattivo"], ["notpresent", "Assente"],
]);

const loadFormat = new Intl.NumberFormat("it-IT", {maximumFractionDigits: 2});

function loadAverage(value) {
  return finite(value) && value >= 0 ? loadFormat.format(value) : noData;
}

function mib(value) {
  return measurement(value, "MiB", 1048576);
}

function memoryPair(free, total) {
  return counter(free) && counter(total) && free <= total;
}

function renderView(data, {view, page}) {
  if (view === "overview") {
    const sensor = Array.isArray(data.sensors) && data.sensors.find(item => /^kirkwood|^mv64|^soc/i.test(item.label ?? "") &&
      finite(item.temperature_millicelsius));
    const {available_bytes: free, total_bytes: total, swap_total_bytes: swap, swap_free_bytes: unused} = data.memory ?? {};
    const validRam = total > 0 && memoryPair(free, total);
    summary.replaceChildren(
      metric("CPU", cpuUsage),
      metric("RAM disponibile", validRam ? mib(free) : noData),
      metric("SoC", measurement(sensor?.temperature_millicelsius, "°C", 1000)),
      metric("Tempo di attività", duration(data.uptime_seconds)),
    );
    document.querySelector("#resources dl").replaceChildren(
      metric("Carico medio", [1, 5, 15].map((n, i) => n + " min " + loadAverage(data.load?.[i])).join(" · ")),
      metric("RAM disponibile", validRam ? mib(free) + " su " + mib(total) : noData),
      metric("Swap", !memoryPair(unused, swap) ? noData : swap ? mib(swap - unused) + " usati su " + mib(swap) : "Assente"),
    );
    showVolume(data);
    showOverviewAlert(data.storage_alert);
    renderOverviewTraffic();
  } else if (view === "storage") {
    if (page === "volumes") {
      table("raid", ["Array", "Livello", "Stato", "Membri", "Degradati"], data.raid, array =>
        [array.name, smartLabel(array.level).toUpperCase() || noData,
          arrayHealth.get(array.state) ?? array.state, array.members, array.degraded], "Nessun array rilevato.");
      window.revivalDashboard.showRaidRecovery?.(data);
      window.revivalDashboard.readRaidRecovery?.(data);
      const volumes = data.storage_protection?.volumes;
      const capacity = new Map(Array.isArray(volumes) ? volumes.slice(0, 8).map(volume =>
        [volume?.mountpoint, capacityLabels.get(volume?.space)]) : []);
      table("mounts", ["Percorso", "Sorgente", "Tipo", "Modalità", "Liberi", "Totali"], data.mounts, mount =>
        [mount.name, mount.source, mount.type,
          (mount.readonly === true ? "Sola lettura" : mount.readonly === false ? "Lettura e scrittura" : noData) +
          (mount.journal_replay_disabled ? " · noload" : ""),
          [bytes(mount.available_bytes), capacity.get(mount.name)].filter(Boolean).join(" · "),
          bytes(mount.total_bytes)], "Nessun filesystem montato rilevato.");
    } else if (page === "disks") {
      storageHealth(data);
      storageTrends(data);
      window.revivalDashboard.focusBaySmart?.();
    } else if (page === "maintenance") {
      storageMaintenance(data);
    } else if (page === "events") {
      storageEvents(data);
    }
    window.revivalDashboard.showStorageBays?.(data);
  } else if (view === "network-view" && page === "interfaces") {
    const point = currentTrafficRate();
    document.querySelector("#network-period").textContent = point
      ? "Velocità Ethernet su " + measurement(point.duration, "s") : unavailableTrafficText();
    table("network", ["Interfaccia", "Stato", "Ricezione", "Invio", "Ricevuti cumulati", "Inviati cumulati"],
      data.network, iface => {
        const rate = point && previousTraffic.rates.get(iface.name);
        return [iface.name, interfaceStates.get(iface.state) ?? iface.state, speed(rate?.rx), speed(rate?.tx),
          mib(iface.rx_bytes), mib(iface.tx_bytes)];
      }, "Nessuna interfaccia rilevata.");
    renderTraffic();
  } else if (view === "hardware") {
    document.querySelector("#hardware-cpu").textContent = cpuUsage;
    document.querySelector("#hardware-load-average").textContent = loadAverage(data.load?.[0]);
    const source = {"qemu-user": "Telemetria QEMU da host", "revival-ssh": "Telemetria NAS via SSH", native: "Telemetria locale"};
    document.querySelector("#hardware-source").textContent =
      [data.release && "Revival OS " + data.release, data.kernel, data.machine, source[data.runtime]].filter(Boolean).join(" · ");
    table("sensors", ["Sensore", "Temperatura", "Ventola"], data.sensors, sensor =>
      [sensor.label ?? sensor.name, measurement(sensor.temperature_millicelsius, "°C", 1000),
        measurement(sensor.fan_rpm, "RPM")], "Nessun sensore rilevato.");
  }
}

function renderUnavailableStorage({view, page}) {
  if (view !== "storage") return;
  if (page === "maintenance") storageMaintenance({});
  if (page === "events") storageEvents({});
}

const refreshButton = document.querySelector("#telemetry-refresh");
const connection = document.querySelector("#connection-state");
const sampleTime = document.querySelector("#sample-time");

function receivedTime(date) {
  return date.toLocaleTimeString("it-IT", {hour: "2-digit", minute: "2-digit"});
}

function scheduleRefresh() {
  clearTimeout(sampleTimer);
  const enabled = canRead() && !filesOnly && currentRoute?.telemetry;
  refreshButton.setAttribute("aria-disabled", String(!enabled || Boolean(sampleRequest)));
  if (currentRoute && !currentRoute.telemetry) viewer.setAttribute("aria-busy", "false");
  if (enabled && !sampleRequest) {
    sampleTimer = setTimeout(() => {
      if (performance.now() < nextSample) scheduleRefresh();
      else refresh();
    }, Math.max(0, nextSample - performance.now()));
  }
}

function stopTelemetry() {
  clearTimeout(sampleTimer);
  if (sampleRequest && !latestSample && !consecutiveFailures) nextSample = -Infinity;
  sampleRequest?.controller.abort();
}

function refresh() {
  if (!canRead() || filesOnly || !currentRoute?.telemetry) return;
  if (sampleRequest) return sampleRequest.promise;
  clearTimeout(sampleTimer);
  const controller = new AbortController();
  const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(7000)]);
  const route = currentRoute.hash;
  const withWorkload = currentRoute.page === "maintenance" && !legacyTelemetry;
  const current = () => !controller.signal.aborted && canRead() && currentRoute?.hash === route;
  nextSample = performance.now() + samplePeriod;
  refreshButton.setAttribute("aria-disabled", "true");
  const promise = read();
  sampleRequest = {controller, promise};
  return promise;

  async function read() {
    try {
      const options = {cache: "no-store", signal};
      let response = await fetch(withWorkload ? "/api/telemetry?workload=1" : "/api/telemetry", options);
      if (!current()) return;
      // Older gateways reject query parameters. Remember a successful fallback for this page.
      const fallback = withWorkload && response.status === 400;
      if (fallback) response = await fetch("/api/telemetry", options);
      if (!current()) return;
      if (response.status === 401) window.dispatchEvent(new Event("revival-session-check"));
      if (!response.ok) throw new Error("Sorgente non accessibile");
      const sample = await response.json();
      signal.throwIfAborted();
      if (!current()) return;
      if (sample?.schema !== 1) throw new Error("Risposta di telemetria non valida");
      if (fallback) legacyTelemetry = true;
      display(sample);
      consecutiveFailures = 0;
      last = new Date();
      sampleTime.dateTime = last.toISOString();
      sampleTime.textContent = receivedTime(last);
      sampleTime.title = last.toLocaleString("it-IT", {dateStyle: "long", timeStyle: "long"});
      connection.dataset.state = "online";
      if (connection.textContent !== "Dati ricevuti alle") connection.textContent = "Dati ricevuti alle";
      status.textContent = "";
    } catch {
      if (!current()) return;
      consecutiveFailures++;
      nextSample = performance.now() + (consecutiveFailures === 1 ? 30_000 : 60_000);
      connection.dataset.state = "stale";
      trafficUnavailable = true;
      cpuUsage = waiting;
      if (latestSample && (currentRoute.page === "maintenance" ||
          ["overview", "network-view", "hardware"].includes(currentRoute.view)))
        renderView(latestSample, currentRoute);
      if (!latestSample) renderUnavailableStorage(currentRoute);
      connection.textContent = last ? "Dati non aggiornati · Ultima ricezione alle" : "Telemetria non disponibile";
      status.textContent = last
        ? "Sorgente non accessibile. Ultimi dati del " + last.toLocaleTimeString("it-IT") + "."
        : "Telemetria non disponibile.";
    } finally {
      sampleRequest = undefined;
      if (current()) viewer.setAttribute("aria-busy", "false");
      scheduleRefresh();
    }
  }
}

refreshButton.addEventListener("click", refresh);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    stopTelemetry();
    scheduleRefresh();
  } else if (sessionMode === "native" || sessionMode === "files") {
    window.dispatchEvent(new Event("revival-session-check"));
  } else {
    resumeView();
  }
});

const services = new Map([["smb", "Samba"], ["nfs", "NFS"], ["rtorrent", "rTorrent"]]);
const adminStatus = document.querySelector("#admin-status");
const serviceStates = new Map();
const serviceReload = document.querySelector("#services-reload");
let servicesRefreshing = false;
let lastServiceRefresh = -Infinity;

async function panelRequest(path, body, signal, headers = {}) {
  if (body === undefined) {
    const scopes = [viewReads.signal, sessionReads.signal];
    if (signal) scopes.push(signal);
    signal = AbortSignal.any(scopes);
    signal.throwIfAborted();
    if (sessionMode && sessionValidation) await confirmedRead(signal);
  }
  const options = {cache: "no-store", signal};
  const binary = body instanceof Blob;
  if (body !== undefined) Object.assign(options, {
    method: "POST",
    headers: {"Content-Type": binary ? "application/octet-stream" : "application/json", "X-Revival-Admin": "1", ...headers},
    body: binary ? body : JSON.stringify(body),
  });
  const response = await fetch(path, options);
  signal?.throwIfAborted();
  const data = await response.json().catch(() => null);
  signal?.throwIfAborted();
  if (body === undefined && sessionMode && sessionValidation) await confirmedRead(signal);
  if (response.ok && data) return data;
  const error = new Error(data?.message || data?.error || "Richiesta rifiutata o servizio non disponibile.");
  error.status = response.status;
  error.code = data?.error;
  if (error.status === 401) window.dispatchEvent(new Event("revival-session-check"));
  throw error;
}

async function confirmedRead(signal) {
  const validation = sessionValidation;
  const wait = Promise.withResolvers();
  const abort = () => wait.reject(signal.reason);
  signal.addEventListener("abort", abort, {once: true});
  try {
    await Promise.race([validation, wait.promise]);
    signal.throwIfAborted();
  } finally {
    signal.removeEventListener("abort", abort);
  }
}

async function adminRequest(query, action, signal) {
  const data = await panelRequest("/api/admin" + query, action, signal);
  return data.result;
}

async function serviceStatus(service, signal) {
  const target = serviceStates.get(service);
  try {
    const online = await adminRequest("?service=" + service, undefined, signal) === "ok";
    target.textContent = online ? "Operativo" : "Non operativo";
    target.classList.toggle("good", online);
  } catch (error) {
    if (error.name === "AbortError") return;
    target.textContent = "Stato non disponibile";
    target.classList.remove("good");
  }
}

async function refreshServices(force) {
  if (servicesRefreshing || !canRead() || currentRoute?.view !== "services" ||
      (!force && performance.now() - lastServiceRefresh < 30_000) ||
      document.querySelector("#admin-controls button:disabled")) return;
  const {signal} = viewReads;
  servicesRefreshing = true;
  serviceReload.disabled = true;
  try {
    for (const service of services.keys()) {
      if (signal.aborted || !canRead()) return;
      await serviceStatus(service, signal);
    }
    if (signal.aborted) return;
    lastServiceRefresh = performance.now();
  } finally {
    servicesRefreshing = false;
    serviceReload.disabled = false;
    if (signal.aborted) refreshServices(false);
  }
}

const logStatus = document.querySelector("#log-status");

function actionButton(label, action, service) {
  const button = element("button", label, "button");
  button.type = "button";
  button.addEventListener("click", async () => {
    const actionStatus = service ? adminStatus : logStatus;
    const buttons = service ? document.querySelectorAll("#admin-controls button") : [button];
    for (const control of buttons) control.disabled = true;
    actionStatus.textContent = "Operazione in corso…";
    try {
      if (await adminRequest("", action) !== "ok") throw new Error();
      actionStatus.textContent = service ? "Operazione completata." : "Snapshot salvato.";
    } catch {
      actionStatus.textContent = service
        ? "Operazione non completata. Verifica i prerequisiti del servizio."
        : "Impossibile salvare lo snapshot.";
    } finally {
      if (service && currentRoute?.view === "services" && canRead()) await serviceStatus(service);
      for (const control of buttons) control.disabled = false;
    }
  });
  return button;
}

const logs = document.querySelector("#logs-text");
const logFilter = document.querySelector("#log-filter");
const logExport = document.querySelector("#log-export");
const logReload = document.querySelector("#log-reload");
const logClear = document.querySelector("#log-clear");
let logSample = null;
let logPending = false;

function filterLogs() {
  if (logSample === null) return;
  const query = logFilter.value.trim().toLocaleLowerCase("it-IT");
  const rows = logSample.text.split("\n").filter(row => row && row.toLocaleLowerCase("it-IT").includes(query));
  logs.textContent = rows.join("\n");
  logExport.disabled = !rows.length;
  logClear.hidden = !administrator || !Object.hasOwn(logSample, "cursor");
  logClear.disabled = logPending || !!query || !rows.length || !logSample.cursor;
  document.querySelector("#log-result").textContent =
    `${rows.length} righe${logSample.truncated ? " · estratto limitato agli eventi più recenti" : ""}`;
}

async function loadLogs(force, message = "") {
  if (logPending || !canRead() || currentRoute?.view !== "logs" ||
      (!force && logSample !== null)) return;
  const {signal} = viewReads;
  logPending = true;
  logReload.disabled = true;
  logClear.disabled = true;
  logStatus.textContent = "Lettura dei log…";
  try {
    const data = await panelRequest("/api/logs");
    if (typeof data.text !== "string") throw new Error("Risposta dei log non valida.");
    logSample = data;
    filterLogs();
    logStatus.textContent = message;
  } catch (error) {
    if (!signal.aborted) logStatus.textContent = error.message;
  } finally {
    logPending = false;
    logReload.disabled = false;
    filterLogs();
    if (signal.aborted) loadLogs(false);
  }
}

logFilter.addEventListener("input", filterLogs);
logReload.addEventListener("click", () => loadLogs(true));
logClear.addEventListener("click", async () => {
  if (!administrator || logClear.disabled ||
      !window.confirm("Nascondere le righe già viste? I log di sistema restano disponibili nello snapshot diagnostico.")) return;
  const cursor = logSample.cursor;
  logPending = true;
  logReload.disabled = true;
  logClear.disabled = true;
  logStatus.textContent = "Aggiornamento della vista…";
  let reloadMessage = "";
  try {
    const reply = await panelRequest("/api/logs?action=clear-view", {cursor});
    if (reply.schema !== 1 || reply.cleared !== true) throw new Error("Conferma non disponibile.");
    logSample = {text: "", truncated: false, cursor: null};
    reloadMessage = "Righe già viste nascoste.";
  } catch (error) {
    logStatus.textContent = error.message;
    if (error.status === 409) reloadMessage = error.message;
  } finally {
    logPending = false;
    logReload.disabled = false;
    filterLogs();
  }
  if (reloadMessage) loadLogs(true, reloadMessage);
});
logExport.addEventListener("click", () => {
  if (logExport.disabled) return;
  const url = URL.createObjectURL(new Blob([logs.textContent, "\n"], {type: "text/plain"}));
  const link = element("a");
  link.href = url;
  link.download = "revival-log.txt";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

async function administration(signal) {
  try {
    const timeout = AbortSignal.timeout(7000);
    const data = await panelRequest("/api/admin", undefined, signal ? AbortSignal.any([signal, timeout]) : timeout);
    if (data.result === "denied") return;
    if (data.result !== "ok") throw new Error("Risposta delle funzionalità amministrative non valida.");
  } catch (error) {
    if ([403, 404].includes(error.status)) return;
    throw error;
  }
  administrator = true;
  const controls = document.querySelector("#admin-controls");
  const body = element("tbody");
  const table = element("table");
  table.setAttribute("aria-labelledby", "administration-heading");
  for (const [service, name] of services) {
    const row = element("tr");
    const heading = element("th", name);
    heading.scope = "row";
    const cell = element("span", "Stato in verifica…", "status");
    serviceStates.set(service, cell);
    const info = element("td");
    info.append(cell);
    const actions = element("td");
    actions.append(actionButton("Avvia", service + ".start", service), " ",
      actionButton("Arresta", service + ".stop", service));
    row.append(heading, info, actions);
    body.append(row);
  }
  table.append(body);
  controls.append(table);
  document.querySelector("#log-controls").append(actionButton("Salva snapshot dei log", "logs.snapshot"));
  document.querySelector("#observer-role").textContent = "Amministrazione · LAN autenticata";
  document.querySelector("#administration").hidden = false;
  for (const item of document.querySelectorAll("[data-owner]:not([data-package-manager])")) item.hidden = false;
  document.querySelector("[data-domain=thermal]").hidden = false;
}

serviceReload.addEventListener("click", () => refreshServices(true));
function resumeServiceReads() {
  if (currentRoute?.view === "services") refreshServices(false);
  if (currentRoute?.view === "logs") loadLogs(false);
}
document.addEventListener("revival-view", resumeServiceReads);
document.addEventListener("revival-session-ready", resumeServiceReads);
document.addEventListener("DOMContentLoaded", () => {
  if (document.body.dataset.dashboardListener === "loopback") setSession("loopback");
});
