// Loaded with Storage. Offline observations are never an authority for operations.
const identifyGuide = bayButton("Verifica baie", () => openIdentification());
identifyGuide.hidden = !administrator;
bayTop.append(identifyGuide);
let identification;

function checkIdentification() {
  if (identification && (!administrator || !canRead() ||
      identification.snapshot !== inventorySnapshot(false) || identification.alarm !== identificationAlarm()))
    identification.close();
}

function identificationAlarm() {
  const sample = latestSample;
  return !!sample?.storage_alert || sample?.storage_protection?.mode !== "normal";
}

for (const event of ["revival-view","revival-session-paused","visibilitychange"])
  document.addEventListener(event, () => identification?.close());

function activityReplay(report, snapshot) {
  // Reject ambiguous, unrelated or unbounded imports. Times are centiseconds
  // since boot, never wall-clock times. No filenames or HTML from the report.
  if (!snapshot || report?.scope !== "green_activity_only" || report.read_bytes !== 98304 ||
      typeof report.run !== "string" || !bayIdentity.test(report.run) || !Array.isArray(report.pulses_cs) ||
      report.pulses_cs.length !== 3) return;
  const leds = report.port_to_green;
  if (!bayNumber(leds?.[1]) || !bayNumber(leds?.[2]) || leds[1] === leds[2]) return;
  const {observed} = observedStorage(latestSample);
  for (const port of [1,2]) {
    const identity = report.identities?.[port];
    if (typeof identity !== "string" || !bayIdentity.test(identity)) return;
    const row = uniqueRow(observed,d => d.identity === identity);
    if (!row || knownSataPort(identity,row.ata_port) !== port) return;
  }
  let end;
  const timeline = [];
  for (const [i,pair] of report.pulses_cs.entries()) {
    if (!Array.isArray(pair) || pair.length !== 2 || !pair.every(counter)) return;
    const [start,stop] = pair;
    const gap = i === 1 ? 400 : 200;
    if (stop-start < 56 || stop-start > 91 ||
        (i && (start-end < gap-20 || start-end > gap+140))) return;
    const port = i ? 2 : 1;
    timeline.push({port,position:leds[port],start,stop});
    end = stop;
  }
  return timeline;
}

function openIdentification(disk) {
  if (!administrator || !canRead() || identification) return;
  const dialog = element("dialog",undefined,"storage-help-dialog identify");
  dialog.setAttribute("aria-labelledby","identify-title");
  const heading = element("h3",disk ? "Identifica disco" : "Verifica baie");
  heading.id = "identify-title";
  const subtitle = disk ? [disk.model,disk.sata ? "SATA " + disk.sata : disk.port,
    "…"+(disk.smartId ?? disk.id).slice(-8)].filter(Boolean).join(" · ") : "TS-419P+ · Da sinistra a destra";
  const drawing = document.createElementNS("http://www.w3.org/2000/svg","svg");
  drawing.setAttribute("viewBox","0 0 426 257");
  drawing.setAttribute("aria-hidden","true");
  const slots = chassis(drawing);
  for (const {group,led} of slots) {
    group.removeAttribute("href");
    led.setAttribute("height","6");
    led.setAttribute("y","5");
  }
  for (const node of drawing.querySelectorAll("[id]")) {
    const id = node.id;
    node.id = "guide-" + id;
    for (const part of drawing.querySelectorAll('[fill="url(#'+id+')"]'))
      part.setAttribute("fill","url(#guide-"+id+")");
  }
  const lcd = drawing.querySelector("#guide-chassis-lcd");
  const note = element("p",undefined,"identify-status");
  note.setAttribute("role","status");
  const panel = element("div",undefined,"identify-panel");
  const options = element("div",undefined,"bay-actions");
  const green = bayButton("Attività SATA", () => show(false));
  const red = bayButton("LED rossi", () => show(true));
  options.append(green,red);
  const close = bayButton("Chiudi", () => session.close());
  const top = element("div",undefined,"bay-workspace-header");
  top.append(heading,close);
  dialog.append(top,element("p",subtitle,"field-hint"),drawing,note,options,panel);
  const timers = [];
  const session = {snapshot:inventorySnapshot(false), alarm:identificationAlarm(), close() {
    if (identification !== session) return;
    reset();
    identification = undefined;
    dialog.close();
    dialog.remove();
  }};
  identification = session;
  function resetLights() {
    for (const {led} of slots) led.setAttribute("fill","#65747b");
  }
  function reset() {
    timers.splice(0).forEach(clearTimeout);
    resetLights();
  }
  function show(errors) {
    reset();
    red.setAttribute("aria-pressed",String(errors));
    green.setAttribute("aria-pressed",String(!errors));
    lcd.textContent = errors ? "LED ROSSI" : "ATTIVITÀ SATA";
    if (errors) {
      note.textContent = "Questo firmware non può accendere i LED rossi.";
      panel.replaceChildren(element("p","Quando il banco comanda un LED, annota il vano illuminato, anche se vuoto. Attendi lo spegnimento prima di proseguire."));
      const list = element("ol");
      for (const pin of [49,48,47,46]) list.append(element("li","HDD"+(50-pin)+" · GPIO "+pin+" · Da verificare"));
      panel.append(list,element("small","Interrompi se compare un allarme o si accendono più LED. Questa prova riguarda solo le spie rosse."));
      const record = bayButton("Annota osservazioni", () => {
        const positions = [];
        const prompt = element("p");
        const choices = element("div",undefined,"bay-actions");
        const result = element("ol");
        const stop = bayButton("Segnale incerto", () => {
          prompt.textContent = "Verifica interrotta. Lascia il canale senza associazione.";
          choices.remove();
        });
        function next() {
          const index = positions.length;
          if (index === 4) {
            prompt.textContent = "Quattro osservazioni locali. Conserva il riepilogo prima di chiudere.";
            choices.remove();
            return;
          }
          prompt.textContent = "HDD"+(index+1)+" · GPIO "+(49-index)+". Quale LED rosso hai visto accendersi?";
          choices.replaceChildren(...slots.map(({led},i) => {
            const position = i+1;
            return bayButton("Vano "+position, () => {
              if (positions.includes(position)) {
                prompt.textContent = "Posizione già assegnata. Interrompi la verifica e controlla il cablaggio.";
                choices.remove();
                return;
              }
              positions.push(position);
              result.append(element("li","HDD"+(index+1)+" → LED rosso "+position));
              led.setAttribute("fill","#ff8b79");
              next();
            });
          }),stop);
        }
        note.textContent = "Appunti del banco · nessun comando al NAS";
        panel.replaceChildren(prompt,choices,result);
        next();
      });
      panel.append(record);
      return;
    }
    note.textContent = "Lampeggio fisico non disponibile.";
    if (disk && (![1,2].includes(disk.sata) || !disk.smartId ||
        knownSataPort(disk.smartId,disk.raw.ata_port ?? disk.raw.port) !== disk.sata)) {
      panel.replaceChildren(element("p","La prova verde richiede un’identità verificata sulla porta SATA 1 o 2. Per i vani vuoti consulta la guida ai LED rossi."));
      return;
    }
    const pick = element("input");
    pick.type = "file";
    pick.accept = ".json";
    pick.hidden = true;
    const load = bayButton("Apri esito SATA-02", () => pick.click());
    load.classList.add("primary");
    panel.replaceChildren(element("p","Durante la prova al banco, osserva un gruppo di lampi verdi e, dopo la pausa, due gruppi. Annota la posizione di ciascuno, contando da sinistra."),
      element("p","Apri il risultato sul PC per rivedere il ritmo e le posizioni osservate."),pick,load);
    pick.addEventListener("change",async () => {
      const file = pick.files[0];
      if (!file) return;
      pick.value = "";
      load.disabled = true;
      let events;
      try {
        if (file.size <= 4096) events = activityReplay(JSON.parse(await file.text()),session.snapshot);
      } catch { /* Invalid file. No network fallback. */ }
      checkIdentification();
      if (!pick.isConnected) return;
      load.disabled = false;
      if (!events) {
        note.textContent = "Esito non valido o dischi diversi. Verifica le identità SATA 1 e 2 in Volumi e RAID.";
        return;
      }
      const focus = disk && events.find(e => e.port === disk.sata);
      const result = focus ? "Disco selezionato · SATA "+focus.port+" → LED verde "+focus.position :
        events.slice(0,2).map(e => "SATA "+e.port+" → LED verde "+e.position).join(" · ");
      if (focus) slots[focus.position-1].led.setAttribute("fill","#59ff96");
      const play = bayButton("Riproduci sul frontale", () => {
        reset();
        play.disabled = true;
        const origin = events[0].start;
        const schedule = (t,fn) => timers.push(setTimeout(() => {
          checkIdentification();
          if (identification === session) fn();
        },(t-origin)*10));
        for (const {position,port,start,stop} of events) {
          schedule(start,() => {
            lcd.textContent = "REPLAY · SATA "+port;
            slots[position-1].led.setAttribute("fill","#59ff96");
          });
          schedule(stop,resetLights);
        }
        schedule(events[2].stop,() => {play.disabled = false; lcd.textContent = "FINE REPLAY";});
      });

      note.textContent = result;
      panel.replaceChildren(element("p","Il frontale riproduce i tempi delle letture registrate. La riproduzione avviene solo sul PC."),play);
    });
  }
  dialog.addEventListener("cancel", e => {e.preventDefault(); session.close();});
  document.body.append(dialog);
  show(false);
  dialog.showModal();
}
