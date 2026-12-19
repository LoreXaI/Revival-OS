"use strict";

(() => {
  const views = new Map([
    ["access", {markup: ["access"], depends: "view-config-request"}],
    ["accounts", {markup: ["accounts"], script: "accounts"}],
    ["apps", {markup: ["apps"]}],
    ["configurations", {markup: ["configurations", "settings"], script: "view-settings", depends: "view-config-request"}],
    ["files", {markup: ["files"], script: "files", style: "files"}],
    ["layout", {markup: ["layout"], depends: "view-storage-recovery", style: "storage"}],
    ["media", {markup: ["media"]}],
    ["network-view/address", {markup: ["network-address"], parent: "#network-view", selector: '[data-page="address"]'}],
    ["network-view/https", {markup: ["network-https"], parent: "#network-view", selector: '[data-page="https"]'}],
    ["remote", {markup: ["remote"]}],
    ["settings", {markup: ["configurations", "settings"], script: "view-settings", depends: "view-config-request"}],
    ["sftp", {markup: ["sftp"]}],
    ["storage/volumes", {markup: [], script: "view-storage-recovery", style: "storage"}],
    ["storage/disks", {markup: [], script: "view-storage-recovery", style: "storage"}],
    ["storage/maintenance", {markup: ["storage-maintenance"], parent: "#storage", selector: '[data-page="maintenance"]'}],
    ["share-permissions", {markup: ["share-permissions"], script: "share-permissions", style: "share-permissions"}],
    ["torrents", {markup: ["torrents"]}],
  ]);
  const pending = new Map();
  const loaded = new Set();
  const scriptAttempts = new Map();

  function once(key, load) {
    if (loaded.has(key)) return;
    if (!pending.has(key)) {
      pending.set(key, Promise.resolve().then(load)
        .then(() => loaded.add(key))
        .finally(() => pending.delete(key)));
    }
    return pending.get(key);
  }

  function loadMarkup(name, parent, selector) {
    return once("markup/" + name, async () => {
      const source = name === "files" || name === "share-permissions" ? name : "view-" + name;
      const response = await fetch("/" + source + ".html", {
        credentials: "same-origin", redirect: "error", signal: AbortSignal.timeout(7000),
      });
      if (!response.ok) throw new Error("Dashboard fragment unavailable");
      const template = document.createElement("template");
      template.innerHTML = await response.text();
      const root = template.content.firstElementChild;
      if (!root?.matches(selector || "#" + name) || root.nextElementSibling)
        throw new Error("Dashboard fragment invalid");
      root.hidden = true;
      document.querySelector(parent).append(root);
    });
  }

  function loadStyle(name) {
    if (!name) return;
    return once("style/" + name, () => new Promise((resolve, reject) => {
      const link = document.createElement("link");
      const timeout = setTimeout(failed, 7000);
      function failed() {
        clearTimeout(timeout);
        link.remove();
        reject(new Error("Dashboard stylesheet unavailable"));
      }
      link.addEventListener("load", () => {
        clearTimeout(timeout);
        resolve();
      }, {once: true});
      link.addEventListener("error", failed, {once: true});
      link.rel = "stylesheet";
      link.href = "/" + name + ".css";
      document.head.append(link);
    }));
  }

  function loadScript(name) {
    const key = "script/" + name;
    if (!loaded.has(key) && !pending.has(key)) {
      // Module fetch failures are cached for the original URL within a document.
      const attempts = scriptAttempts.get(name) || 0;
      const retry = attempts ? "?retry=" + attempts : "";
      return once(key, () => import("/" + name + ".js" + retry).catch(error => {
        scriptAttempts.set(name, attempts + 1);
        throw error;
      }));
    }
    return pending.get(key);
  }

  function loadView({view, page}) {
    const name = view === "network-view" || view === "storage" ? view + "/" + page : view;
    const asset = views.get(name);
    if (!asset || loaded.has("view/" + name)) return;
    return once("view/" + name, async () => {
      await Promise.all([
        ...asset.markup.map(fragment => loadMarkup(fragment, asset.parent || "main", asset.selector)),
        loadStyle(asset.style),
        asset.depends && loadScript(asset.depends),
      ]);
      await loadScript(asset.script || "view-" + asset.markup[0]);
    });
  }

  const power = document.querySelector("#power-open");
  if (power) power.addEventListener("click", async () => {
    power.disabled = true;
    const report = document.querySelector("#native-session-report");
    try {
      if (report) report.textContent = "";
      await loadMarkup("power", "body", "#power-dialog");
      await loadScript("view-power");
      if (!power.hidden && !power.closest("[hidden]")) {
        const dialog = document.querySelector("#power-dialog");
        dialog.hidden = false;
        if (!dialog.open) document.dispatchEvent(new Event("revival-power"));
      }
    } catch {
      if (report) report.textContent = "Comandi di alimentazione non disponibili. Riprova.";
      else power.title = "Comandi di alimentazione non disponibili. Riprova.";
    } finally {
      power.disabled = false;
    }
  });

  window.revivalAssets = {loadView};
})();
