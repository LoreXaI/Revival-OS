;(() => {
  let openButton, panel;
  const allowed = () => administrator && currentRoute?.view === "hardware" && canRead();

  function report(data) {
    // Project individual scalars. Never serialize a telemetry object or label.
    const result = {};
    function add(key, value, max, scale = 1) {
      if (Number.isFinite(value) && value >= 0 && value <= max)
        result[key] = Math.round(value / scale);
    }
    add("uptime_min", data.uptime_seconds, 1e9, 60);
    const load = data.load?.[0];
    if (Number.isFinite(load) && load >= 0 && load <= 65535) result.load_1m = Math.round(load * 100) / 100;
    const ram = data.memory;
    if (ram && memoryPair(ram.available_bytes, ram.total_bytes)) {
      add("ram_total_mib", ram.total_bytes, 2 ** 40, 1048576);
      add("ram_available_mib", ram.available_bytes, 2 ** 40, 1048576);
    }
    if (Array.isArray(data.sensors)) {
      let hottest = -Infinity, fastest = -Infinity;
      for (const sensor of data.sensors) {
        const t = sensor?.temperature_millicelsius, rpm = sensor?.fan_rpm;
        if (Number.isFinite(t) && t <= 150000) hottest = Math.max(hottest, t);
        if (Number.isFinite(rpm) && rpm <= 50000) fastest = Math.max(fastest, rpm);
      }
      add("max_sensor_c", hottest, 150000, 1000);
      add("max_fan_rpm", fastest, 50000);
    }
    const bbl = data.storage_health?.schema === 1 ? data.storage_health.raid?.bbl : undefined;
    if (bbl !== undefined) {
      result.raid_bbl_status = bblStatus(bbl);
      add("raid_bbl_affected_mask", bbl?.affected, 3);
      add("raid_bbl_unknown_mask", bbl?.unknown, 3);
      if (bbl?.unknown === 0) add("raid_bbl_overlap_sectors", bbl.overlap, Number.MAX_SAFE_INTEGER);
      for (const role of [0, 1]) {
        const prefix = "raid_bbl_role_" + role + "_";
        add(prefix + "flags", bbl?.flags?.[role], 3);
        if (!bblRoleKnown(bbl, role)) continue;
        add(prefix + "sectors", bbl.sectors?.[role], Number.MAX_SAFE_INTEGER);
        add(prefix + "pending", bbl.pending?.[role], Number.MAX_SAFE_INTEGER);
      }
    }
    const mode = data.storage_protection?.mode;
    if (protectionModes.has(mode)) result.storage_protection = mode;
    return Object.keys(result).length ? JSON.stringify(result, null, 2) : "";
  }

  function preview() {
    if (!allowed() || panel) return;
    const text = latestSample && report(latestSample);
    const dialog = panel = element("dialog");
    dialog.id = "diagnostic-report";
    dialog.setAttribute("aria-label", "Rapporto diagnostico");
    const back = element("button", "Chiudi", "button");
    back.onclick = () => dialog.close();
    const actions = element("div", undefined, "settings-toolbar");
    actions.append(back);
    dialog.append(element("h2", "Rapporto diagnostico"));
    let url;
    if (text) {
      const age = Math.floor((performance.now() - sampleReceivedAt) / 1000);
      dialog.append(element("p", "Ultimo campione ricevuto " + age + " s fa. Il file contiene solo i dati qui sotto."),
        element("pre", text, "media-log"));
      const link = element("a", "Scarica JSON", "button primary");
      link.download = "revival-diagnostica.json";
      link.href = url = URL.createObjectURL(new Blob([text], {type: "application/json"}));
      link.onclick = () => allowed();
      actions.append(link);
    } else {
      dialog.append(element("p", "Nessun dato disponibile. Chiudi e scegli Aggiorna dati."));
    }
    dialog.append(actions);
    dialog.onclose = () => {
      if (url) URL.revokeObjectURL(url);
      dialog.remove();
      panel = undefined;
    };
    document.body.append(dialog);
    dialog.showModal();
  }

  document.addEventListener("revival-session-paused", () => panel?.close());
  document.addEventListener("revival-view", ({detail}) => {
    if (detail.view !== "hardware" || !detail.administrator) {
      panel?.close();
      openButton?.remove();
      openButton = undefined;
    } else if (!openButton) {
      openButton = element("button", "Genera rapporto diagnostico", "button");
      openButton.id = "diagnostic-open";
      openButton.setAttribute("aria-haspopup", "dialog");
      openButton.onclick = preview;
      document.querySelector("#hardware-source").after(openButton);
    }
  });
})();
