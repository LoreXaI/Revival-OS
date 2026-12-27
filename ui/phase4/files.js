"use strict";

(() => {
  const view = document.querySelector("#files");
  if (!view) return;
  const find = id => view.querySelector("#files-" + id);
  const shareSelect = find("share");
  const table = find("table");
  const rows = find("entries");
  const shortcuts = find("shortcuts");
  const status = find("status");
  const more = find("more");
  const mkdir = find("mkdir");
  const clear = find("clear");
  const summary = find("summary");
  const actions = Array.from(view.querySelectorAll("[data-file-action]"));
  const dialog = find("operation");
  const form = find("operation-form");
  const input = find("new-name");
  const cancel = find("operation-cancel");
  const confirm = find("operation-confirm");
  const report = find("operation-status");
  const destinationMore = find("destination-more");
  const dateFormat = new Intl.DateTimeFormat("it-IT", {dateStyle: "short", timeStyle: "short"});
  const numberFormat = new Intl.NumberFormat("it-IT", {maximumFractionDigits: 1});
  const verbs = {mkdir: "Nuova cartella", rename: "Rinomina", move: "Sposta", delete: "Elimina"};
  const capability = {rename: "can_rename", move: "can_move", delete: "can_delete"};
  const filter = find("filter");
  const address = find("address");
  const pathInput = find("path");
  let shortcutsFolders = [];
  const entryRows = new Map();
  const renderedEntries = new WeakMap();
  let shares;
  let folder;
  let selected;
  let gesture;
  let suppressClick;
  let highlighted;
  let operation;
  let destination;
  let listing;
  let choosing;
  let applying = false;
  let active = false;

  function node(tag, label, cssClass) {
    const element = document.createElement(tag);
    if (label !== undefined) element.textContent = label;
    if (cssClass) element.className = cssClass;
    return element;
  }

  function button(label, action, cssClass) {
    const control = node("button", label, cssClass);
    control.type = "button";
    control.addEventListener("click", action);
    return control;
  }

  function icon(kind) {
    const element = node("span", undefined, "files-icon");
    element.dataset.icon = kind;
    element.setAttribute("aria-hidden", "true");
    return element;
  }

  function message(target, text, failure = false) {
    target.textContent = text;
    target.classList.toggle("settings-notice", failure);
  }

  function child(path, name) {
    return path ? path + "/" + name : name;
  }

  function shareLabel(share) {
    return share === "@volume" || (folder?.share === share && folder.volume) ? "Volume dati" : share;
  }

  function pathParts(share, path) {
    const parts = path ? path.split("/") : [];
    if (folder?.volume && parts[0] === "amule") parts[0] = "Completati aMule";
    return [shareLabel(share), ...parts];
  }

  function isAmulePath(path) {
    return path.split("/")[0] === "amule";
  }

  function placeButtons(target, places, path, open) {
    target.hidden = !places.length;
    target.replaceChildren(...places.map(([directory, label, kind]) => {
      const control = button(label, () => open(directory), "files-place");
      control.prepend(icon(kind));
      control.dataset.filePath = directory;
      if (directory === (directory === "" ? path : path.split("/")[0])) {
        control.setAttribute("aria-current", "location");
      }
      return control;
    }));
  }

  function breadcrumbs(target, share, path, open) {
    const parts = pathParts(share, path);
    const segments = path.split("/");
    target.replaceChildren();
    parts.forEach((part, index) => {
      if (index) {
        const separator = node("span", "›");
        separator.setAttribute("aria-hidden", "true");
        target.append(separator);
      }
      if (index === parts.length - 1) {
        const current = node("span", part);
        current.setAttribute("aria-current", "location");
        current.tabIndex = -1;
        target.append(current);
      } else {
        target.append(button(part, () => open(segments.slice(0, index).join("/"))));
      }
    });
  }

  function size(bytes) {
    if (!Number.isFinite(bytes) || bytes < 0) return "—";
    const units = ["B", "KiB", "MiB", "GiB", "TiB"];
    let order = 0;
    while (bytes >= 1024 && order < units.length - 1) {
      bytes /= 1024;
      order += 1;
    }
    return numberFormat.format(bytes) + " " + units[order];
  }

  function time(seconds) {
    if (!Number.isFinite(seconds)) return "—";
    const date = new Date(seconds * 1000);
    return Number.isNaN(date.getTime()) ? "—" : dateFormat.format(date);
  }

  function validName(name) {
    return typeof name === "string" && name.length > 0 && name !== "." && name !== ".." &&
      !name.includes("/") && !name.includes("\u0000");
  }

  function mediaDestinations() {
    return folder?.amule_completed && Array.isArray(folder.media_destinations)
      ? [...new Set(folder.media_destinations.filter(path =>
          typeof path === "string" && path.split("/").every(validName)))] : [];
  }

  function canUseAction(action, entry) {
    return (folder?.writable === true && entry?.[capability[action]] === true) ||
      (action === "move" && entry?.can_move_to_media === true && mediaDestinations().length > 0);
  }

  async function readFolder(share, path, signal, offset = 0) {
    const query = new URLSearchParams({share, path, offset});
    const data = await window.revivalDashboard.request("/api/files?" + query, undefined, signal);
    if (data?.share !== share || data.path !== path || typeof data.writable !== "boolean" ||
        !Array.isArray(data.entries) || !data.entries.every(entry => validName(entry?.name)) ||
        (data.next_offset !== null && (!Number.isSafeInteger(data.next_offset) || data.next_offset <= offset))) {
      throw new Error("Risposta della cartella non valida.");
    }
    return data;
  }

  function guidance() {
    if (!folder) return "";
    if (folder.amule_completed) {
      if (!mediaDestinations().length)
        return "I download completati sono in sola lettura.";
      if (selected && !canUseAction("move", selected))
        return "aMule non ha ancora confermato il completamento del file.";
      return "Puoi spostare i file completati nella libreria multimediale.";
    }
    if (!folder.writable) return "Per modificare questa cartella serve l’accesso in scrittura.";
    if (selected && !selected.can_move && !selected.can_rename && !selected.can_delete)
      return "Questo elemento è in sola lettura.";
    return "";
  }

  function updateControls() {
    const frozen = Boolean(listing) || applying || dialog.open;
    find("table").setAttribute("aria-busy", String(Boolean(listing)));
    find("reload").disabled = frozen;
    mkdir.disabled = frozen || folder?.writable !== true;
    shareSelect.disabled = frozen || !shares?.length;
    find("up").disabled = frozen || !folder?.path;
    find("edit").disabled = filter.disabled = frozen || !folder;
    more.hidden = folder?.next_offset == null;
    more.disabled = frozen;
    find("location").querySelectorAll("button").forEach(control => { control.disabled = frozen; });
    shortcuts.querySelectorAll("button").forEach(control => { control.disabled = frozen; });
    const permission = find("permission");
    permission.textContent = folder ? (folder.writable ? "Lettura e scrittura"
      : mediaDestinations().length ? "Completati aMule" : "Sola lettura") : "";
    permission.dataset.writable = String(folder?.writable === true);
    find("guidance").textContent = guidance();
    clear.hidden = !selected;
    clear.disabled = frozen;
    for (const control of actions) {
      control.hidden = !canUseAction(control.dataset.fileAction, selected);
      control.disabled = frozen || control.hidden;
    }
    for (const row of entryRows.values()) {
      row.querySelector("input").disabled = frozen;
      for (const control of row.querySelectorAll("button")) control.disabled = frozen;
    }
  }

  function showCount(count) {
    const partial = folder?.next_offset != null || folder?.truncated;
    const label = count === 1 ? "1 elemento" : count + " elementi";
    summary.textContent = count || filter.value ? label + (partial ? " · elenco parziale" : "") : "";
  }

  function select(entry) {
    const previous = selected && entryRows.get(selected.name);
    if (previous) {
      previous.removeAttribute("data-selected");
      previous.querySelector("input").checked = false;
    }
    selected = entry;
    if (entry) {
      const row = entryRows.get(entry.name);
      row.setAttribute("data-selected", "");
      row.querySelector("input").checked = true;
      summary.textContent = row.querySelector(".files-entry-name").textContent;
    } else {
      showCount(filter.value ? rows.querySelectorAll("tr:not([hidden])").length : folder?.entries.length);
    }
    updateControls();
  }

  function filterRows() {
    const term = filter.value.toLocaleLowerCase("it");
    let count = 0;
    for (const row of entryRows.values()) {
      row.hidden = term !== "" && !row.querySelector(".files-entry-name").textContent.toLocaleLowerCase("it").includes(term);
      if (!row.hidden) count++;
    }
    if (selected) select(undefined);
    else showCount(count);
  }
  filter.addEventListener("input", filterRows);

  for (const mode of ["grid", "list"]) {
    find(mode).addEventListener("click", () => {
      table.classList.toggle("files-grid", mode === "grid");
      find("grid").setAttribute("aria-pressed", String(mode === "grid"));
      find("list").setAttribute("aria-pressed", String(mode === "list"));
    });
  }

  function editPath(editing) {
    address.hidden = !editing;
    find("location").hidden = find("edit").hidden = editing;
    pathInput.value = editing ? "/" + folder.path : "";
    if (editing) {
      pathInput.focus();
      pathInput.select();
    }
  }
  find("up").addEventListener("click", () => openFolder(folder.share, folder.path.split("/").slice(0, -1).join("/")));
  find("edit").addEventListener("click", () => editPath(true));
  find("address-cancel").addEventListener("click", () => {
    editPath(false);
    find("edit").focus();
  });
  address.addEventListener("submit", event => {
    event.preventDefault();
    if (listing || applying || !folder) return;
    const path = pathInput.value.replace(/^\/|\/$/g, "");
    if (path && !path.split("/").every(validName)) {
      message(status, "Usa nomi di cartelle separati da una barra, per esempio /Foto/Estate.", true);
      return;
    }
    openFolder(folder.share, path);
  });

  const other = find("other");
  function resetOther() {
    other.open = false;
    find("other-disks").replaceChildren();
    find("other-time").textContent = find("other-help").textContent = "";
  }

  document.addEventListener("revival-session-paused", resetOther);
  other.addEventListener("toggle", () => {
    if (!other.open || other.hidden) return resetOther();
    // Only consult the administrator's previous inventory. Never load storage here.
    const snapshot = window.revivalDashboard.knownOtherDisks?.();
    const help = find("other-help");
    if (!snapshot || !Number.isFinite(snapshot.at) || !Array.isArray(snapshot.disks)) {
      help.textContent = "Apri Volumi e RAID per consultare l’inventario, poi torna qui.";
      return;
    }
    find("other-time").textContent = "Inventario del " + dateFormat.format(performance.timeOrigin + snapshot.at);
    find("other-disks").replaceChildren(...snapshot.disks.map(disk => {
      const item = node("li");
      item.append(node("strong", disk.model || "Disco"), node("span", disk.device + " · " + size(disk.size_bytes)));
      return item;
    }));
    help.textContent = snapshot.disks.length
      ? "L’inventario può includere il disco di sistema. Non distingue USB ed eSATA. Per aprire i file usa le posizioni autorizzate."
      : "L’inventario non riportava altri dischi.";
  });

  function forgetPlaces() {
    resetOther();
    editPath(false);
    shares = folder = undefined;
    shareSelect.replaceChildren();
    renderFolder();
  }

  function revokeOperation(error) {
    dialog.close();
    forgetPlaces();
    message(status, (errors[error.code ?? error.message] ?? error.message) + " Ricarica le posizioni.", true);
  }

  function renderFolder(preferred) {
    if (!folder) filter.value = "";
    rows.replaceChildren();
    entryRows.clear();
    table.hidden = folder === undefined;
    find("location").replaceChildren();
    if (!folder || !folder.path) {
      shortcutsFolders = [];
      for (const entry of folder?.entries ?? []) {
        if (entry.kind === "directory" && !(folder.volume && isAmulePath(entry.name)))
          shortcutsFolders.push(entry.name);
        if (shortcutsFolders.length === 12) break;
      }
    }
    const places = folder ? [["", shareLabel(folder.share), "volume"],
      ...shortcutsFolders.map(path => [path, path, "folder"])] : [];
    if (folder?.volume && folder.amule_visible) places.push(["amule", "Completati aMule", "folder"]);
    placeButtons(shortcuts, places, folder?.path ?? "", path => openFolder(folder.share, path));
    if (folder) {
      shareSelect.value = folder.share;
      const activeOption = shareSelect.selectedOptions[0];
      if (activeOption) activeOption.textContent = shareLabel(folder.share);
      breadcrumbs(find("location"), folder.share, folder.path, path => openFolder(folder.share, path));
      for (const entry of folder.entries) {
        const row = node("tr");
        const visibleName = folder.volume && folder.path === "" && entry.name === "amule" && folder.amule_visible
          ? "Completati aMule" : entry.name;
        const chooser = node("input");
        chooser.type = "radio";
        chooser.name = "files-selection";
        chooser.setAttribute("aria-label", "Seleziona " + visibleName);
        chooser.addEventListener("change", () => select(entry));
        const picker = node("td");
        const mark = icon(entry.kind === "directory" ? "folder" : "file");
        if (entry.kind === "file") {
          const suffix = entry.name.match(/\.([a-z0-9]{1,4})$/i);
          if (suffix) {
            mark.textContent = suffix[1].toUpperCase();
            mark.dataset.extension = suffix[1].toLowerCase();
          }
        }
        chooser.title = "Seleziona " + visibleName;
        picker.append(chooser, mark);
        const name = node("td");
        const label = node("span", undefined, "files-entry-name");
        if (entry.kind === "directory") {
          label.append(button(visibleName, () => openFolder(folder.share, child(folder.path, entry.name)), "files-name"));
        } else {
          label.append(node("span", visibleName));
        }
        name.append(label);
        const gripCell = node("td");
        if (folder.writable && entry.can_move === true) {
          const grip = button("", event => {
            if (suppressClick === grip && event.detail) return;
            select(entry);
            openOperation("move");
          }, "files-grip");
          grip.setAttribute("aria-haspopup", "dialog");
          grip.setAttribute("aria-label", "Sposta " + visibleName);
          grip.title = "Trascina oppure scegli la destinazione";
          grip.append(icon("grip"));
          gripCell.append(grip);
        }
        if (canUseAction("delete", entry)) {
          const remove = button("", () => {
            select(entry);
            openOperation("delete");
          }, "files-tool files-delete");
          remove.setAttribute("aria-haspopup", "dialog");
          remove.setAttribute("aria-label", "Elimina " + visibleName);
          remove.title = "Elimina";
          remove.append(icon("trash"));
          gripCell.append(remove);
        }
        renderedEntries.set(row, entry);
        row.append(picker, name, node("td", entry.kind === "file" ? size(entry.size) : "—"),
          node("td", time(entry.mtime)), gripCell);
        rows.append(row);
        entryRows.set(entry.name, row);
      }
    }
    if (filter.value) filterRows();
    else select(folder?.entries.find(entry => entry.name === preferred));
  }

  async function openFolder(share, path, offset = 0, success = "", preferred = "") {
    listing?.abort();
    clearDrag();
    editPath(false);
    const request = new AbortController();
    const focusLocation = !offset && !success &&
      [rows, shortcuts, find("location")].some(area => area.contains(document.activeElement));
    listing = request;
    updateControls();
    message(status, "Lettura della cartella…");
    try {
      const result = await readFolder(share, path, request.signal, offset);
      if (listing !== request) return;
      if (offset) {
        const prior = new Set(folder.entries.map(entry => entry.name));
        result.entries = folder.entries.concat(result.entries.filter(entry => !prior.has(entry.name)));
        preferred = selected?.name;
      }
      if (!offset) filter.value = "";
      folder = result;
      renderFolder(preferred);
      const notice = folder.truncated
        ? "La cartella è troppo grande per mostrare tutti gli elementi."
        : folder.entries.length || folder.next_offset !== null ? "" : "La cartella è vuota.";
      message(status, [success, notice].filter(Boolean).join(" "));
    } catch (error) {
      if (listing !== request) return;
      if ([401, 403].includes(error.status)) {
        forgetPlaces();
      } else if (success || (error.status === 404 && folder?.path === path && folder?.share === share)) {
        folder = undefined;
        renderFolder();
      }
      shareSelect.value = folder?.share ?? share;
      const detail = (errors[error.code ?? error.message] ?? error.message) + (!shares ? " Ricarica le posizioni." : "");
      message(status, success ? success + " " + detail : detail, true);
    } finally {
      if (listing === request) {
        listing = undefined;
        updateControls();
        if (focusLocation) (find("location").querySelector("[aria-current]") ?? find("reload")).focus();
      }
    }
  }

  async function loadShares() {
    listing?.abort();
    editPath(false);
    const request = new AbortController();
    listing = request;
    updateControls();
    message(status, "Lettura delle condivisioni…");
    try {
      const data = await window.revivalDashboard.request("/api/files", undefined, request.signal);
      if (listing !== request) return;
      if (!Array.isArray(data) || data.some(entry => !validName(entry?.name) || !["read", "write"].includes(entry.permission))) {
        throw new Error("Elenco delle condivisioni non valido.");
      }
      shortcutsFolders = [];
      shares = data;
      shareSelect.replaceChildren(...shares.map(share => {
        const option = node("option", shareLabel(share.name));
        option.value = share.name;
        return option;
      }));
      const previous = shares.find(share => share.name === folder?.share);
      if (shares.length) {
        if (!previous) {
          folder = undefined;
          renderFolder();
        }
        const volume = shares.find(share => share.name === "@volume");
        await openFolder((previous ?? volume ?? shares[0]).name, folder?.path ?? "", 0, "", selected?.name);
      } else {
        folder = undefined;
        renderFolder();
        message(status, "Nessuna condivisione accessibile.");
      }
    } catch (error) {
      if (listing !== request) return;
      forgetPlaces();
      message(status, errors[error.code ?? error.message] ?? error.message, true);
    } finally {
      if (listing === request) {
        listing = undefined;
        updateControls();
      }
    }
  }

  function invalidDestination(path, parent = operation) {
    if (path === parent.path || (parent.volume && isAmulePath(path))) return true;
    const original = child(parent.path, parent.entry.name);
    return parent.entry.kind === "directory" && (path === original || path.startsWith(original + "/"));
  }

  function updateDialog() {
    if (!operation) return;
    const {action, entry} = operation;
    cancel.disabled = applying;
    input.disabled = applying || !["rename", "mkdir"].includes(action);
    confirm.disabled = applying ||
      (action === "mkdir" && !validName(input.value)) ||
      (action === "rename" && (!validName(input.value) || input.value === entry.name)) ||
      (action === "move" && (Boolean(choosing) || !destination?.writable || invalidDestination(destination.path)));
    destinationMore.hidden = destination?.next_offset == null;
    destinationMore.disabled = applying || Boolean(choosing);
    view.querySelectorAll("#files-destination button").forEach(control => {
      if (control !== destinationMore) control.disabled = applying || Boolean(choosing);
    });
    form.setAttribute("aria-busy", String(applying || Boolean(choosing)));
  }

  async function chooseDestination(path, offset = 0) {
    choosing?.abort();
    const request = new AbortController();
    const location = find("destination-location");
    const list = find("destination-entries");
    const focusLocation = !offset && [location, list, find("destination-shortcuts")]
      .some(area => area.contains(document.activeElement));
    choosing = request;
    updateDialog();
    message(report, "Lettura della destinazione…");
    try {
      const result = await readFolder(operation.share, path, request.signal, offset);
      if (choosing !== request) return;
      if (offset) {
        const prior = new Set(destination.entries.map(entry => entry.name));
        result.entries = destination.entries.concat(result.entries.filter(entry => !prior.has(entry.name)));
      }
      destination = result;
      breadcrumbs(location, destination.share, destination.path, chooseDestination);
      const folders = destination.entries.filter(entry => entry.kind === "directory" &&
        (!operation.volume || !isAmulePath(child(destination.path, entry.name))));
      list.replaceChildren(...folders.map(entry => {
        const item = node("li");
        const control = button(entry.name, () => chooseDestination(child(destination.path, entry.name)), "files-place");
        control.prepend(icon("folder"));
        item.append(control);
        return item;
      }));
      const hint = invalidDestination(path) ? "Scegli una destinazione consentita e diversa dall’origine."
        : destination.writable ? "" : "La destinazione è in sola lettura.";
      const limit = destination.truncated ? "Alcune cartelle di destinazione non sono elencate." : "";
      message(report, [hint, limit].filter(Boolean).join(" "));
    } catch (error) {
      if (choosing !== request) return;
      if ([401, 403].includes(error.status)) return revokeOperation(error);
      destination = undefined;
      list.replaceChildren();
      location.replaceChildren(button("Riprova dalla radice", () => chooseDestination("")));
      message(report, errors[error.code ?? error.message] ?? error.message, true);
    } finally {
      if (choosing === request) {
        choosing = undefined;
        updateDialog();
        if (focusLocation) (location.querySelector("[aria-current], button") ?? cancel).focus();
      }
    }
  }

  function openOperation(action, initialDestination) {
    if (!folder || applying || listing || dialog.open) return;
    const create = action === "mkdir";
    if (create ? !folder.writable : !canUseAction(action, selected)) return;
    const mediaPaths = action === "move" && folder.amule_completed ? mediaDestinations() : null;
    const named = create || action === "rename";
    operation = {action, share: folder.share, path: folder.path, volume: Boolean(folder.volume),
      entry: selected, opener: document.activeElement};
    destination = undefined;
    find("operation-heading").textContent = verbs[action];
    const affected = create ? folder.path : child(folder.path, selected.name);
    find("operation-item").textContent = pathParts(folder.share, affected).join(" / ");
    const label = find("rename-label");
    label.textContent = create ? "Nome cartella" : "Nuovo nome";
    input.hidden = label.hidden = !named;
    find("destination").hidden = action !== "move";
    find("delete-help").hidden = action !== "delete";
    find("destination-entries").replaceChildren();
    find("destination-location").replaceChildren();
    placeButtons(find("destination-shortcuts"), action === "move" && !mediaPaths
      ? shortcutsFolders.map(path => [path, path, "folder"]) : [], "", chooseDestination);
    confirm.textContent = create ? "Crea cartella" : verbs[action];
    confirm.classList.toggle("danger", action === "delete");
    confirm.classList.toggle("primary", action !== "delete");
    input.value = action === "rename" ? selected.name : "";
    message(report, "");
    updateDialog();
    dialog.showModal();
    updateControls();
    if (named) {
      input.focus();
      input.select();
    } else {
      cancel.focus();
    }
    if (mediaPaths) {
      find("destination-entries").replaceChildren(...mediaPaths.map(path => {
        const item = node("li");
        const control = button(path, () => {
          destination = {path, writable: true};
          for (const other of find("destination-entries").querySelectorAll("button"))
            other.setAttribute("aria-pressed", String(control === other));
          updateDialog();
        }, "files-place");
        control.setAttribute("aria-pressed", "false");
        item.append(control);
        return item;
      }));
    } else if (action === "move") {
      chooseDestination(initialDestination ?? (operation.volume ? operation.path : ""));
    }
  }

  const errors = {
    session: "La sessione è scaduta.",
    unavailable: "Il servizio file non è disponibile.",
    unsafe_path: "Il percorso contiene un collegamento, un altro volume o un elemento che non è una cartella.",
    busy: "L’elemento è in uso. Riprova tra poco.",
    io_error: "Errore di lettura o scrittura sul volume.",
    changed: "L’elemento o la cartella è cambiato. Ricarica e riprova.",
    name_conflict: "Nella destinazione esiste già un elemento con questo nome.",
    not_empty: "La cartella contiene ancora elementi.",
    read_only: "La cartella o il volume è in sola lettura.",
    forbidden: "Il permesso per questa operazione non è più disponibile.",
    not_found: "L’elemento o la cartella non è più disponibile.",
    invalid: "Il nome o la destinazione non sono validi.",
    amule_completed_unavailable: "La cartella dei download completati di aMule non è disponibile.",
    completion_unverified: "aMule non ha ancora confermato il completamento di questo file.",
    media_destination_unavailable: "La cartella multimediale configurata non è disponibile.",
    media_move_recovery_pending: "Il NAS ha conservato il file dopo un trasferimento interrotto. Ricarica la cartella.",
    media_move_sync_error: "Il file è nella destinazione. Il NAS non ha confermato il salvataggio dei metadati.",
    storage_busy: "Il volume dati è occupato. Riprova tra poco.",
    volume_unavailable: "Il volume dati non è disponibile.",
  };

  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (confirm.disabled) return;
    const {action, share, path, entry} = operation;
    const body = {share, path, name: action === "mkdir" ? input.value : entry.name};
    if (action === "rename") body.new_name = input.value;
    if (action === "move") body.destination = destination.path;
    applying = true;
    updateDialog();
    message(report, "Operazione in corso…");
    let focusName;
    try {
      const result = await window.revivalDashboard.request("/api/files?action=" + action, body);
      if (result?.ok !== true) throw new Error("Operazione non confermata. Ricarica la cartella.");
      const success = {mkdir: "Cartella creata.", rename: "Nome aggiornato.", move: "Elemento spostato.", delete: "Elemento eliminato."};
      const nextName = action === "rename" ? body.new_name : action === "mkdir" ? body.name : "";
      dialog.close();
      if (active) {
        await openFolder(share, path, 0, success[action], nextName);
        focusName = nextName;
      }
    } catch (error) {
      if ([401, 403].includes(error.status)) return revokeOperation(error);
      message(report, errors[error.code ?? error.message] ?? error.message, true);
    } finally {
      applying = false;
      updateDialog();
      updateControls();
      if (active && focusName !== undefined) {
        (entryRows.get(focusName)?.querySelector("input") ?? rows.querySelector("input") ?? find("reload")).focus();
      }
    }
  });

  dialog.addEventListener("cancel", event => { if (applying) event.preventDefault(); });
  dialog.addEventListener("close", () => {
    choosing?.abort();
    choosing = undefined;
    const opener = operation?.opener;
    operation = undefined;
    destination = undefined;
    updateControls();
    if (active && !applying && opener?.isConnected) opener.focus();
  });
  cancel.addEventListener("click", () => dialog.close());
  input.addEventListener("input", updateDialog);
  destinationMore.addEventListener("click", () => chooseDestination(destination.path, destination.next_offset));
  mkdir.addEventListener("click", () => openOperation("mkdir"));
  actions.forEach(control => control.addEventListener("click", () => openOperation(control.dataset.fileAction)));

  function clearSelection() {
    if (!selected || clear.disabled) return;
    const radio = entryRows.get(selected.name).querySelector("input");
    select(undefined);
    radio.focus({preventScroll: true});
  }
  clear.addEventListener("click", clearSelection);
  view.addEventListener("keydown", event => {
    if (dialog.open || listing || applying) return;
    if (event.key === "Escape" && !address.hidden) return find("address-cancel").click();
    if (event.target === filter || event.target === pathInput || event.target === shareSelect) return;
    if (event.key === "Escape") clearSelection();
    if (event.key === "Delete" && selected && !event.repeat && entryRows.get(selected.name)?.contains(event.target))
      openOperation("delete");
  });
  rows.addEventListener("click", event => {
    if (event.target.closest("button, input") || !window.getSelection().isCollapsed) return;
    const radio = event.target.closest("tr")?.querySelector("input");
    if (!radio || radio.disabled) return;
    radio.focus({preventScroll: true});
    radio.click();
  });

  function clearDrop() {
    highlighted?.removeAttribute("data-drop");
    highlighted = undefined;
  }

  function clearDrag() {
    gesture?.grip.removeAttribute("data-dragging");
    gesture = undefined;
    clearDrop();
  }

  function dropTarget(event) {
    if (!gesture?.dragging || !folder || listing || applying || dialog.open) return;
    const target = document.elementFromPoint(event.clientX, event.clientY);
    if (!target || !view.contains(target)) return;
    const place = target.closest("#files-shortcuts [data-file-path]");
    const row = target.closest("tr");
    const entry = renderedEntries.get(row);
    const path = place?.dataset.filePath ??
      (entry?.kind === "directory" && entry.can_receive === true ? child(folder.path, entry.name) : undefined);
    if (path === undefined || invalidDestination(path, {...folder, entry: gesture.entry})) return;
    return {element: place ?? row, path};
  }

  rows.addEventListener("pointerdown", event => {
    const grip = event.target.closest(".files-grip");
    if (!grip || grip.disabled || !event.isPrimary || event.button !== 0) return;
    suppressClick = undefined;
    if (event.pointerType === "touch") return;
    const entry = renderedEntries.get(grip.closest("tr"));
    gesture = {grip, entry, pointer: event.pointerId, x: event.clientX, y: event.clientY, dragging: false};
  });
  document.addEventListener("pointermove", event => {
    if (gesture?.pointer !== event.pointerId) return;
    if (!(event.buttons & 1)) return clearDrag();
    if (!gesture.dragging) {
      if (Math.hypot(event.clientX - gesture.x, event.clientY - gesture.y) < 6) return;
      gesture.dragging = true;
      gesture.grip.setAttribute("data-dragging", "");
      select(gesture.entry);
    }
    event.preventDefault();
    const target = dropTarget(event);
    if (target?.element === highlighted) return;
    clearDrop();
    if (!target) return;
    highlighted = target.element;
    highlighted.setAttribute("data-drop", "");
  });
  document.addEventListener("pointerup", event => {
    if (gesture?.pointer !== event.pointerId) return;
    const target = dropTarget(event);
    if (gesture.dragging) suppressClick = gesture.grip;
    clearDrag();
    if (target) openOperation("move", target.path);
  });
  document.addEventListener("pointercancel", event => {
    if (gesture?.pointer === event.pointerId) clearDrag();
  });
  window.addEventListener("blur", clearDrag);

  find("reload").addEventListener("click", loadShares);
  shareSelect.addEventListener("change", () => openFolder(shareSelect.value, ""));
  more.addEventListener("click", () => openFolder(folder.share, folder.path, folder.next_offset));
  document.addEventListener("revival-view", ({detail}) => {
    const showing = detail.view === "files";
    other.hidden = !showing || detail.administrator !== true;
    if (other.hidden) resetOther();
    if (showing === active) return;
    active = showing;
    if (active) {
      loadShares();
    } else {
      listing?.abort();
      listing = undefined;
      clearDrag();
      forgetPlaces();
      if (dialog.open && !applying) dialog.close();
    }
  });
})();
