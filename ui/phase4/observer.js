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
  ["settings/thermal", {group: "system", title: "Profilo ventola", returnTo: "hardware"}],
  ["settings/lcd", {group: "system", title: "Display LCD", returnTo: "hardware"}],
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
  ["storage/maintenance", "Manutenzione"], ["storage/events", "Eventi"],
]);
const storageMenu = element("nav", undefined, "storage-menu");
storageMenu.setAttribute("aria-label", "Dischi e volumi");
for (const [hash, label] of storageSections) {
  const link = element("a", label);
  link.href = "#" + hash;
  storageMenu.append(link);
}
for (const [hash, route] of routes) {
  if (["storage/disks","storage/layout"].includes(hash)) continue;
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
    if (linkHash === (["storage/disks","storage/layout"].includes(route.hash) ? "storage" : route.hash) && !link.hidden) {
      link.setAttribute("aria-current", "page");
      currentLink = link;
    } else link.removeAttribute("aria-current");
  }
  for (const branch of groups) {
    const active = branch.item.dataset.group === group;
    branch.item.hidden = !Array.from(branch.links.children).some(link => !link.hidden);
    if (active && !currentLink) branch.toggle.setAttribute("aria-current", "location");
    else branch.toggle.removeAttribute("aria-current");
    if (routeChanged) toggleBranch(branch, !wide.matches && active);
  }
  document.querySelector("#hardware-settings").hidden = !administrator || Boolean(configurationCatalog);
  for (const link of document.querySelectorAll("[data-shortcut]")) {
    link.hidden = !routeAvailable(routes.get(link.hash.slice(1)));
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
    const target = routes.get(route.returnTo || "settings");
    link.hidden = !routeAvailable(target);
    if (!link.hidden) {
      link.href = "#" + (route.returnTo || "settings");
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
  if (page !== "disks") pendingPortFocus = null;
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

const wide = matchMedia("(min-width: 1320px)");
function dismissBranches() {
  if (wide.matches) for (const branch of groups) toggleBranch(branch, false);
}
wide.addEventListener("change", () => {
  for (const branch of groups)
    toggleBranch(branch, !wide.matches && currentRoute?.group === branch.item.dataset.group);
});
for (const type of ["click","focusin"]) document.addEventListener(type, event => {
  if (!navigationPanel.contains(event.target) || (type === "click" && event.target.closest("a"))) dismissBranches();
});
navigationPanel.addEventListener("keydown", event => {
  if (wide.matches && event.key === "Escape") {
    const open = groups.find(branch => !branch.links.hidden);
    dismissBranches();
    open?.toggle.focus();
  }
});

const finder = document.querySelector("#finder");
const query = finder.querySelector("input");
const results = finder.querySelector("div");
function findViews() {
  const terms = query.value.toLocaleLowerCase().trim().split(/\s+/);
  const hits = [];
  for (const [hash, route] of routes) {
    if (!routeAvailable(route) || (route.domain && !configurationCatalog && !route.menu)) continue;
    const title = routeTitle(route);
    const group = groups.find(g => g.item.dataset.group === route.group)?.toggle.textContent ?? "";
    const keywords = {storage:"dischi spazio", "services/torrents":"rtorrent amule magnet", hardware:"cpu temperatura",
      "network-view":"ethernet ge0 ge1",apps:"versione aggiornamento"}[hash] || "";
    const text = [title,group,keywords].join(" ").toLocaleLowerCase();
    if (!terms.every(term => text.includes(term))) continue;
    const link = element("a",title);
    link.append(element("small",group));
    link.href = "#"+hash;
    hits.push(link);
  }
  results.replaceChildren(...(hits.length ? hits : [element("p","Nessuna pagina trovata")]));
  results.scrollTop = 0;
}
function openFinder() {
  if (filesOnly || !canRead() || document.querySelector("dialog[open]")) return;
  consoleMenu.open = false;
  showNavigation(false);
  query.value = "";
  findViews();
  finder.showModal();
  query.focus();
}
query.addEventListener("input",findViews);
query.addEventListener("keydown",event => {
  if (event.key === "Enter") results.querySelector("a")?.click();
  if (event.key === "ArrowDown") { event.preventDefault(); results.querySelector("a")?.focus(); }
});
finder.addEventListener("keydown",event => {
  if (event.key === "Escape") {
    event.preventDefault();
    finder.close();
  } else if (event.target.matches("a") && ["ArrowUp","ArrowDown"].includes(event.key)) {
    event.preventDefault();
    if (event.key === "ArrowUp") (event.target.previousElementSibling ?? query).focus();
    else event.target.nextElementSibling?.focus();
  }
});
finder.addEventListener("click",event => {
  if (event.target.closest("button,a")) finder.close();
});
document.querySelector("#find-view").addEventListener("click",openFinder);
document.addEventListener("revival-session-paused",() => finder.close());
document.addEventListener("keydown",event => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k" && !filesOnly && canRead()) {
    event.preventDefault();
    openFinder();
  }
});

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
  if (!link || link.hasAttribute("target") || link.hasAttribute("download")) return;
  const hash = link.getAttribute("href");
  if (hash === "#observer") {
    event.preventDefault();
    viewer.querySelector(":scope > .view:not([hidden]) h1")?.focus();
    return;
  }
  if (!routes.has(hash.slice(1)) && !hash.startsWith("#settings/") && !hash.startsWith("#storage/disks/bay/")) return;
  event.preventDefault();
  if (link.closest("#chassis")) pendingPortFocus = link.dataset.smartId;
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
  activity.length = 0;
  storageResources.inventory = storageResources.base = undefined;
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

// An older sample may have no BBL observation. Never infer support from zeroes,
// nor infer sector overlap from two independently flagged members.
function bblStatus(record) {
  if (record === undefined) return "";
  return ["clear", "risk", "overlap", "unknown"].includes(record?.status) ? record.status : "unknown";
}

function bblWarning(array) {
  // The shell emits null when no managed two-way mirror was identified.
  if (array?.bbl === null && ["absent", "unmanaged"].includes(array.state)) return "";
  const members = Array.isArray(array?.members) ? array.members.map(member => bblStatus(member?.bbl)) : [];
  const states = [bblStatus(array?.bbl), ...members];
  if (states.includes("overlap")) return "Settori a rischio su entrambe le copie";
  if (states.includes("risk")) return "Ridondanza a rischio";
  return states.includes("unknown") ? "Settori da verificare" : "";
}

function raidLabel(label, warning) {
  if (!warning) return label;
  return label && !["Regolare", "Attenzione", "Non disponibile"].includes(label) ? label + " · " + warning : warning;
}

function bblRoleKnown(record, role) {
  return Number.isInteger(record?.unknown) && record.unknown >= 0 && record.unknown <= 3 &&
    !(record.unknown & (1 << role));
}

function bblCount(value) {
  return Number.isSafeInteger(value) && value >= 0 ? format.format(value) : "n.d.";
}

function bblFlags(flags) {
  return Number.isInteger(flags) && flags >= 0 && flags <= 3
    ? ["Nessuna", "Errore di scrittura", "Sostituzione richiesta", "Errore di scrittura e sostituzione richiesta"][flags]
    : "n.d.";
}

const alertMessages = new Map([
  ["raid-bbl", "Il RAID potrebbe non proteggere tutti i dati. Verifica il backup e controlla i dischi."],
  ["raid-bbl-overlap", "Le due copie RAID segnalano problemi negli stessi settori. Verifica subito il backup."],
  ["raid-bbl-unknown", "Impossibile verificare i settori RAID. Controlla la diagnostica dei dischi."],
  ["smart-warning", "Anomalia SMART"], ["smart-failure", "SMART fallito"], ["disk-degrading", "Deterioramento del disco"],
  ["raid-degraded", "RAID degradato"], ["raid-rebuild", "Ricostruzione RAID in corso"],
  ["space-low", "Spazio in esaurimento"], ["volume-full", "Spazio critico"],
  ["filesystem-unavailable", "Filesystem non disponibile"],
  ["heat", "Temperatura elevata"], ["fan-fault", "Guasto ventola"], ["protective-shutdown", "Arresto protettivo"],
  ["sata-errors", "Errori SATA"], ["scsi-timeouts", "Timeout di I/O"], ["ext4-errors", "Errori ext4"],
]);
const storageTechnical = document.querySelector("#storage-technical");
document.querySelector("#storage-technical-toggle").addEventListener("click", event => {
  storageTechnical.hidden = !storageTechnical.hidden;
  event.currentTarget.setAttribute("aria-expanded", String(!storageTechnical.hidden));
});

const smartDiskList = document.querySelector("#storage-smart");
let smartDiskRevision = "";
let pendingBayFocus;
let pendingPortFocus;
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
  label = raidLabel(label, bblWarning(raid));
  const age = storageAge(data);
  if (age > storageMaxAge) label = "Ultima rilevazione · " + label;
  if (!finite(age)) label += " · Età sconosciuta";
  const status = document.querySelector("#raid-status");
  if (status.textContent !== "RAID " + label) status.textContent = "RAID " + label;
  return finite(age) ? label + " · " + elapsedText(age) : label;
}

const bayDevice = /^(?:\/dev\/)?(sd[a-z]{1,3})(?:([1-9][0-9]*))?$/;
const bayIdentity = /^[a-f0-9]{64}$/;
function bayNumber(value) {
  return Number.isInteger(value) && value >= 1 && value <= 4 ? value : null;
}


// One session, one observation and one optional administrator inventory.
// The lazy storage module supplies joins. Neither source grants file access.
const storageResources = {};

function observedStorage(sample) {
  const validHealth = sample?.storage_health?.schema === 1;
  const at = sample === latestSample ? sampleReceivedAt : undefined;
  const age = at === undefined ? 0 : (performance.now() - at) / 1000;
  const fresh = validHealth && storageAge(sample) + age <= storageMaxAge;
  const base = storageResources.base;
  if (base && base.sample === sample && base.fresh === fresh) return base;
  const health = fresh ? sample.storage_health : null;
  const observed = (Array.isArray(health?.disks) ? health.disks : []).filter(row => {
    const device = bayDevice.exec(row?.name ?? "");
    const system = bayDevice.exec(health.system_device ?? "");
    return device && !device[2] && device[1] !== system?.[1];
  });
  const protection = sample?.storage_protection;
  const result = {sample,at,fresh,health,observed,protection,
    generation:protection?.evaluated_generation, evaluated:protection?.sample_uptime};
  if (sample && sample === latestSample) {
    storageResources.base = result;
    storageResources.reconcile?.(result);
  }
  return result;
}

function resourceSlots(disks, reportsByBay) {
  // The host-local SATA port is independent of the global ataN index.
  // Never publish a SATA number as a verified physical bay.
  const byPort = !reportsByBay?.length && disks.length > 0 && disks.every(d => d.stable && !d.bay && d.sata) &&
    new Set(disks.map(d => d.sata)).size === disks.length;
  const slots = [1,2,3,4].map(number => {
    if (byPort) {
      const disk = disks.find(d => d.sata === number);
      return {number, name:"SATA " + number, state:disk ? "disk" : "unseen", key:disk?.key ?? "sata:" + number, disk};
    }
    const locations = disks.filter(disk => disk.bay === number);
    const reports = (Array.isArray(reportsByBay) ? reportsByBay : [])
      .filter(row => row?.number === number);
    const report = reports.length === 1 ? reports[0] : null;
    const ambiguous = locations.length > 1 || reports.length > 1 ||
      locations.length === 1 && ["empty","error","missing"].includes(report?.state);
    if (!ambiguous && locations.length === 1) return {number, state:"disk", key:locations[0].key, disk:locations[0]};
    const state = !ambiguous && ["empty","error","missing"].includes(report?.state) ? report.state : "unknown";
    return {number,state,key:"bay:" + number};
  });
  return {slots, byPort};
}

// Orthographic projection. Roof and right side share the same depth vector (62, -37).
function chassis(box = document.querySelector("#chassis")) {
  const svg = (parent, tag, attrs, value) => {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [key, val] of Object.entries(attrs)) node.setAttribute(key, val);
    if (value) node.textContent = value;
    parent.append(node);
    return node;
  };
  const rect = (parent, x, y, width, height, rx, fill, stroke = "none") =>
    svg(parent, "rect", {x,y,width,height,rx,fill,stroke});
  const defs = svg(box, "defs", {});
  for (const [id, from, to] of [["case","#52616a","#121b21"],["lid","#99a1a1","#394248"],
    ["door","#35434d","#1e2b34"],["slat","#75858f","#111d23"]]) {
    const g = svg(defs, "linearGradient", {id:"nas-"+id, x2:id === "lid" ? ".6" : "0", y2:"1"});
    svg(g, "stop", {offset:0,"stop-color":from});
    svg(g, "stop", {offset:1,"stop-color":to});
  }
  svg(box,"path",{d:"M10 46L72 9Q75 7 82 7H411Q420 7 420 16L358 53Z",fill:"url(#nas-lid)"});
  svg(box,"path",{d:"M358 53L420 16V196Q420 203 414 207L352 244Z",fill:"#172025"});
  for (let i=0;i<8;i++) rect(box,366+i*6,67-i*3.58,2,78,1,"#070f14");
  rect(box,19,239,45,11,3,"#111619");
  rect(box,296,239,45,11,3,"#111619");
  rect(box,5,44,353,201,12,"url(#nas-case)","#101619");
  rect(box,11,50,341,54,8,"#131d23","#65717b");
  svg(box,"text",{x:25,y:83,fill:"#ecf1f3","font-weight":750,"font-style":"italic"},"QNAP");
  rect(box,92,55,214,44,5,"#030b10");
  rect(box,96,59,206,36,3,"#0c2e40");
  svg(box,"text",{id:"chassis-lcd",x:106,y:82,fill:"#89e2fc","font-family":"monospace","letter-spacing":2},"REVIVAL OS");
  for (const y of [65,82]) rect(box,317,y,24,6,3,"url(#nas-slat)");
  svg(box,"path",{d:"M23 171v8m-4-5a8 8 0 1 0 8 0",fill:"none",stroke:"#7bddcd","stroke-width":1.6});
  rect(box,18,202,10,19,1,"#0b1216","#98a9af");
  return Array.from({length:4}, (_, i) => {
    const group = svg(box,"a",{transform:"translate("+(43+i*76)+" 113)",href:"#storage"});
    const title = svg(group,"title",{});
    rect(group,0,0,69,121,5,"url(#nas-door)","#0a1116");
    const led = rect(group,23,7,23,3,2,"#65747b");
    svg(group,"text",{x:35,y:27,fill:"white","text-anchor":"middle","font-weight":700},String(i+1));
    rect(group,8,35,53,49,4,"#090f13");
    for (let j=0;j<8;j++) rect(group,10,37+6*j,49,5,2,"url(#nas-slat)");
    rect(group,30,90,9,10,5,"url(#nas-slat)");
    rect(group,34,92,1,6,0,"black");
    const size = svg(group,"text",{x:35,y:114,fill:"#dee8ee","font-size":11,"text-anchor":"middle"});
    return {group, title, led, size};
  });
}

let doors;
function renderChassis(data) {
  doors ??= chassis();
  const {health,observed} = observedStorage(data);
  const records = observed.map(d => {
    const stable = bayIdentity.test(d.identity) && observed.filter(row => row.identity === d.identity).length === 1;
    return {raw:d,stable, bay:stable ? bayNumber(d.bay) : null,
      sata:bayNumber(d.sata_port) ?? window.revivalDashboard.knownSataPort?.(d.identity,d.ata_port)};
  });
  const {slots,byPort:ports} = resourceSlots(records, health?.bays);
  const display = document.querySelector("#chassis-lcd");
  const count = observed.length;
  const caption = ports ? "PORTE SATA" : count && !slots.some(slot => slot.disk)
    ? count + (count === 1 ? " DISCO" : " DISCHI") : "REVIVAL OS";
  if (display.textContent !== caption) display.textContent = caption;
  const temperatures = [];
  doors.forEach(({group,title,led,size}, i) => {
    const {number:n,disk:entry,state,name} = slots[i];
    const disk = entry?.raw;
    const known = Boolean(disk);
    const label = name ?? "Baia " + n;
    const info = known ? bytes(disk.capacity_bytes) : state === "empty" ? "Libera" : "—";
    const text = label + " · " + (info === "—" ? "Vedi dischi e volumi" : info);
    if (title.textContent !== text) {
      title.textContent = text;
      group.setAttribute("aria-label", text);
      size.textContent = info === noData ? "—" : info;
    }
    const href = known && !ports ? "#storage/disks/bay/" + n : known ? "#storage/disks" : "#storage";
    if (ports && known) group.dataset.smartId = disk.identity;
    else delete group.dataset.smartId;
    if (group.getAttribute("href") !== href) group.setAttribute("href",href);
    const color = !known ? "#65747b" : ["attention","critical","degrading"].includes(disk.diagnostics?.health)
      ? "#ffae6e" : "#6de5d1";
    if (led.getAttribute("fill") !== color) led.setAttribute("fill",color);
    const age = data.uptime_seconds - disk?.sampled_uptime_seconds;
    if (known && finite(disk.temperature_c) && age >= 0 && age <= storageMaxAge &&
        (!disk.diagnostics?.freshness || disk.diagnostics.freshness === "fresh"))
      temperatures.push(label + " · " + measurement(disk.temperature_c,"°C"));
  });
  const readings = temperatures.length ? temperatures : observed.map(row => {
    const age = data.uptime_seconds - row.sampled_uptime_seconds;
    if (finite(row.temperature_c) && finite(row.sampled_uptime_seconds) && age >= 0 && age <= storageMaxAge &&
        (!row.diagnostics?.freshness || row.diagnostics.freshness === "fresh"))
      return row.name + " · " + measurement(row.temperature_c,"°C");
  }).filter(Boolean);
  document.querySelector("#door-info").textContent = readings.join("   ") || "Inventario e SMART";
}

// Same sample window as traffic. Never interpolate across a pause or counter reset.
const activity = [];
function recordActivity(data, comparable, cpu) {
  if (!comparable) activity.length = 0;
  const {total_bytes: total, available_bytes: free} = data.memory ?? {};
  const ram = total > 0 && memoryPair(free,total) ? 100 * free / total : null;
  activity.push([data.uptime_seconds,cpu,ram]);
  while (activity.length > 25 || data.uptime_seconds - activity[0][0] > 300) activity.shift();
}

function drawActivity() {
  const panel = document.querySelector("#summary-line").parentElement;
  const seconds = activity.at(-1)?.[0] - activity[0]?.[0];
  panel.hidden = activity.length < 3 || !(seconds > 0);
  if (panel.hidden) return;
  panel.querySelector("small").textContent = "CPU e RAM disponibile · " + measurement(seconds, "s");
  for (const [i, line] of document.querySelectorAll("#summary-line path").entries()) {
    let path = "", move = true;
    for (const point of activity) {
      const value = point[i+1];
      if (!finite(value)) { move = true; continue; }
      const x = 200 - (activity.at(-1)[0]-point[0])*200/seconds;
      path += (move ? "M" : "L") + x.toFixed(1) + " " + (102 - value).toFixed(1);
      move = false;
    }
    line.setAttribute("d",path);
  }
}

function showVolume(data) {
  renderChassis(data);
  drawActivity();
  const hasMounts = Array.isArray(data.mounts);
  const roots = hasMounts ? data.mounts.filter(item => item?.name === "/srv/revival/data") : [];
  const mount = roots.length === 1 ? roots[0] : null;
  const volume = document.querySelector("#volume-overview");
  const {available_bytes: available, total_bytes: total} = mount ?? {};
  const capacityKnown = finite(total) && total > 0 && finite(available) && available >= 0 && available <= total;
  const access = mount?.readonly === true ? "Sola lettura" : mount?.readonly === false ? "Lettura e scrittura" : noData;
  const mountState = mount ? "Montato" : hasMounts && !roots.length ? "Non montato" : noData;
  const facts = element("dl", undefined, "volume-facts");
  const protection = data.storage_protection?.mode;
  const limited = ["warning","limited","paused","shutdown"].includes(protection);
  volume.dataset.limited = String(limited || mount?.readonly === true);
  facts.append(
    metric("Stato", mountState),
    metric("Accesso", access),
    metric("RAID", raidSummary(data)),
  );
  volume.replaceChildren(facts, element("p", capacityKnown
    ? `${bytes(available)} disponibili su ${bytes(total)}` : "Capacità non disponibile", "volume-capacity"));
  if (limited) {
    const link = element("a",protectionModes.get(protection) ?? "Verifica le protezioni","policy-link");
    link.href = "#storage/disks";
    facts.firstElementChild.lastElementChild.append(" · ",link);
  }
  if (!capacityKnown) return;
  const progress = element("progress");
  progress.max = total;
  progress.value = total - available;
  progress.setAttribute("aria-label", "Spazio usato");
  volume.prepend(element("strong",bytes(total - available) + " usati", "volume-used"));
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
      rates: comparable ? rates : null,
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

const trafficSelector = document.querySelector("#traffic-selector");
let historyPoints = [];
function renderTraffic() {
  if (!networkTraffic.open || currentRoute?.page !== "interfaces") return;
  pruneTraffic();
  const names = [...(previousTraffic?.ports.keys() ?? [])];
  let selected = trafficSelector.querySelector('[aria-pressed="true"]')?.value || "";
  if (names.length < 2 || !names.includes(selected)) selected = "";
  trafficSelector.hidden = names.length < 2;
  if (trafficSelector.dataset.ports !== names.join(",")) {
    trafficSelector.dataset.ports = names.join(",");
    trafficSelector.replaceChildren(...["", ...names].map(name => {
      const button = element("button", name || "Totale", "button");
      button.type = "button";
      button.value = name;
      button.setAttribute("aria-pressed", String(name === selected));
      return button;
    }));
  }
  historyPoints = selected ? trafficSamples.map(point => {
    const rate = point.rates?.get(selected);
    return {...point, rx: rate?.rx, tx: rate?.tx, ports: rate ? selected : ""};
  }) : trafficSamples;
  const points = historyPoints.filter(point => finite(point.rx));
  const latest = points.at(-1);
  document.querySelector("#traffic-rx").textContent = speed(latest?.rx);
  document.querySelector("#traffic-tx").textContent = speed(latest?.tx);
  const interfaces = document.querySelector("#traffic-ports");
  const label = latest ? (selected || "Interfacce aggregate · " + latest.ports) : "";
  if (interfaces.textContent !== label) interfaces.textContent = label;
  const period = document.querySelector("#traffic-period");
  const starting = historyPoints[0];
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
      historyPoints, point => [point.at === trafficTime ? "Ultimo campione" : `${format.format(trafficTime - point.at)} s prima`,
        finite(point.rx) ? measurement(point.duration, "s") : "Lacuna", speed(point.rx), speed(point.tx),
        point.ports || noData], "Nessun intervallo disponibile", false);
  }
  drawTraffic();
}

function drawTraffic() {
  if (!networkTraffic.open || currentRoute?.page !== "interfaces" || !historyPoints.length || trafficChart.parentElement.hidden) return;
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
  const max = Math.max(1024, ...historyPoints.flatMap(({rx, tx}) => [rx ?? 0, tx ?? 0]));
  const unit = max >= 1048576 ? "MiB/s" : "KiB/s";
  const factor = unit === "MiB/s" ? 1048576 : 1024;
  const ceiling = Math.ceil(2 * max / factor) / 2;
  const left = 64;
  const top = 30;
  const right = width - 7;
  const bottom = height - 33;
  const span = Math.max(30, trafficTime - historyPoints[0].at);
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
    for (const point of historyPoints) {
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
trafficSelector.addEventListener("click", event => {
  if (event.target.tagName !== "BUTTON") return;
  for (const button of trafficSelector.children)
    button.setAttribute("aria-pressed", String(button === event.target));
  renderTraffic();
});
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
try { applyTheme(localStorage.getItem("revival-theme") === "light"); }
catch { applyTheme(false); }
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
  let cpuPercent = null;
  cpuUsage = valid ? waiting : noData;
  if (comparable && valid && validCpu(latestSample.cpu)) {
    const busy = cpu.busy_ticks - latestSample.cpu.busy_ticks;
    const total = cpu.total_ticks - latestSample.cpu.total_ticks;
    if (total > 0 && busy >= 0 && busy <= total) {
      cpuPercent = 100 * busy / total;
      cpuUsage = measurement(cpuPercent, "%") + " su " + measurement(elapsed, "s");
    }
  }
  recordActivity(data, comparable, cpuPercent);
  if (elapsed < 0) storageResources.inventory = undefined;
  latestSample = data;
  sampleReceivedAt = received;
  if (storageResources.inventory) observedStorage(data);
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
      const evaluated = data.storage_protection?.arrays;
      table("raid", ["Array", "Livello", "Stato", "Membri", "Degradati"], data.raid, array =>
        [array.name, smartLabel(array.level).toUpperCase() || noData,
          raidLabel(arrayHealth.get(array.state) ?? array.state, bblWarning(
            Array.isArray(evaluated) && evaluated.find(row => row?.name === array.name && row.level === array.level))),
          array.members, array.degraded], "Nessun array rilevato.");
      window.revivalDashboard.showRaidRecovery?.(data);
      window.revivalDashboard.readRaidRecovery?.(data);
      table("mounts", ["Percorso", "Sorgente", "Tipo", "Modalità", "Liberi", "Totali"], data.mounts, mount =>
        [mount.name, mount.source, mount.type,
          (mount.readonly === true ? "Sola lettura" : mount.readonly === false ? "Lettura e scrittura" : noData) +
          (mount.journal_replay_disabled ? " · noload" : ""),
          [bytes(mount.available_bytes), capacityLabels.get(storageResources.protectedMount(data,mount.name,mount.source)?.space)].filter(Boolean).join(" · "),
          bytes(mount.total_bytes)], "Nessun filesystem montato rilevato.");
    } else if (page === "disks") {
      window.revivalDashboard.storageHealth(data);
      window.revivalDashboard.storageTrends(data);
      window.revivalDashboard.focusBaySmart?.();
      if (pendingPortFocus) {
        const card = [...smartDiskList.children].find(node => node.dataset.key === pendingPortFocus);
        pendingPortFocus = null;
        card?.querySelector("h3")?.focus();
      }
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
  if (path.startsWith("/api/storage-layout?")) error.layout = data;
  if ([401,403].includes(error.status) && path.split("?")[0] === "/api/storage-layout")
    storageResources.inventory = undefined;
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
    `${rows.length === 1 ? "1 riga" : rows.length + " righe"}${query ? " con il filtro attivo" : ""}${logSample.truncated ? " · estratto limitato agli eventi più recenti" : ""}`;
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
