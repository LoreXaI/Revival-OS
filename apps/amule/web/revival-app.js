import { api, setUnauthorizedHandler } from "./api.js";
import { data } from "./events.js";
import { searches } from "./searches.js";
import { html, render, useState, useEffect, useStore, useRef } from "./dom.js";
import { Placeholder } from "./components.js";
import { formatSpeed } from "./format.js";
import { t, terr } from "./i18n.js";
import { Icon } from "./icons.js";

const routes = ["downloads", "search", "networks", "shared", "clients", "stats"];
const labels = {
  downloads: "Trasferimenti",
  search: "Ricerca",
  networks: "Reti",
  shared: "Condivisi",
  clients: "Peer",
  stats: "Statistiche",
};
const views = {
  downloads: () => import("./views/downloads.js"),
  search: () => import("./views/search.js"),
  networks: () => import("./views/networks.js"),
  shared: () => import("./views/shared.js"),
  clients: () => import("./views/clients.js"),
  stats: () => import("./views/stats.js"),
};

function selectedRoute() {
  const name = location.hash.replace(/^#\/?/, "").split("?")[0];
  return routes.includes(name) ? name : "downloads";
}

function focusCurrentSection() {
  document.querySelector(".revival-nav [aria-current=page]")?.focus();
}

function App() {
  const [route, setRoute] = useState(selectedRoute);
  const [access, setAccess] = useState(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let present = true;
    const onHash = () => setRoute(selectedRoute());
    window.addEventListener("hashchange", onHash);
    const expired = () => {
      data.stop();
      searches.reset();
      location.replace("/login.html");
    };
    setUnauthorizedHandler(expired);
    api.session().then(session => {
      if (!present) return;
      if (session.role !== "admin") {
        expired();
        return;
      }
      setAccess({ cancelPartial: session.cancel_partial === true });
      data.ensureStatus();
    }).catch(err => {
      if (!present) return;
      if (err.status === 401 || err.status === 403) expired();
      else setError("aMule non è disponibile. Controlla lo stato del servizio.");
    });
    return () => {
      present = false;
      window.removeEventListener("hashchange", onHash);
      setUnauthorizedHandler(null);
      data.stop();
      searches.reset();
    };
  }, [attempt]);
  useEffect(() => {
    if (access && attempt > 0) focusCurrentSection();
  }, [access]);
  return html`<header class="revival-head">
      <a class="revival-back" href="/#services/torrents">← Download Station</a>
      <div class="revival-brand">
        <${Icon} name="networks" size=${22} />
        <div><h1>Revival · aMule</h1><p>eD2k / Kademlia</p></div>
      </div>
    </header>
    ${access ? html`
      <${Summary} />
      <nav class="revival-nav" aria-label="Sezioni aMule">
        ${routes.map(name => html`<a href=${"#/" + name} aria-current=${name === route ? "page" : null}>
          <${Icon} name=${name} /> ${labels[name]}
        </a>`)}
        <a href="/#settings/amule"><${Icon} name="preferences" /> Impostazioni</a>
      </nav>
      <main class="view revival-view" id="view">
        ${route === "downloads" ? html`<${AddLink} />` : null}
        ${route === "networks" ? html`<${Connectivity} />` : null}
        <${RouteView} key=${route} route=${route} cancelPartialAvailable=${access.cancelPartial} />
      </main>` : html`
      <${Placeholder} kind=${error ? "error" : "loading"}>
        <p role="status">${error || "Verifica dell’accesso aMule…"}</p>
        ${error ? html`<button class="btn btn-sm" type="button" onClick=${() => {
          setError("");
          setAttempt(value => value + 1);
        }}>Riprova</button>` : null}
      <//>`}`;
}

function Summary() {
  const status = useStore("status");
  const error = useStore("revival:error");
  const restoreFocus = useRef(false);
  useEffect(() => {
    if (error || !restoreFocus.current) return;
    restoreFocus.current = false;
    if (document.activeElement === document.body) focusCurrentSection();
  }, [error]);
  const speed = status?.speeds;
  const kad = status?.kad?.state;
  const kadLabel = {
    connected: "Connessa",
    connecting: "Connessione in corso",
    disconnected: "Disconnessa",
    firewalled: "Dietro firewall",
  }[kad] || "n.d.";
  const rate = value => Number.isFinite(value) ? formatSpeed(value) : "n.d.";
  return html`<dl class="revival-summary">
    <div><dt>Download</dt><dd>${rate(speed?.download_speed_bytes_per_second)}</dd></div>
    <div><dt>Upload</dt><dd>${rate(speed?.upload_speed_bytes_per_second)}</dd></div>
    <div><dt>Kad</dt><dd>${kadLabel}</dd></div>
  </dl>${error ? html`<div class="revival-status">
    <p role="status">Impossibile aggiornare i dati di aMule.</p>
    <button class="btn btn-sm" type="button" onClick=${event => {
      restoreFocus.current = document.activeElement === event.currentTarget;
      data.retry();
    }}>Riprova</button>
  </div>` : null}`;
}

function AddLink() {
  const [link, setLink] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const submit = async event => {
    event.preventDefault();
    const value = String(new FormData(event.currentTarget).get("ed2k_link") || "").trim();
    if (busy || !value) return;
    if (!/^ed2k:\/\/\|file\|[^|]+\|[0-9]+\|[0-9a-fA-F]{32}\|/.test(value) ||
        new TextEncoder().encode(value).length > 4096) {
      setMessage("Link eD2k non valido. Controlla il formato e il limite di 4096 byte.");
      return;
    }
    setBusy(true);
    setMessage("Invio del link…");
    try {
      const result = await api.post("downloads", { links: [value] });
      const item = result?.results?.[0];
      if (item?.ok === true) {
        setLink("");
        setMessage(t("app_toast_link_added"));
        data.refresh("downloads");
      } else if (item?.error?.code === "already_shared") {
        setMessage("File già presente in Condivisi.");
      } else {
        setMessage(terr(item?.error) || t("app_error"));
      }
    } catch (error) {
      setMessage(error.code === "storage_protection_active"
        ? "La protezione del volume dati impedisce di aggiungere il download."
        : terr(error) || t("app_error"));
    } finally {
      setBusy(false);
    }
  };
  return html`<form class="revival-add" onSubmit=${submit}>
    <label class="sr-only" for="amule-link">Link eD2k</label>
    <input id="amule-link" class="input" type="text" name="ed2k_link" placeholder="Inserisci collegamento ed2k://…"
           maxlength="4096" required value=${link} aria-describedby="amule-link-message" disabled=${busy}
           onInput=${event => { setLink(event.target.value); setMessage(""); }} />
    <button class="btn" type="submit" disabled=${busy}>Aggiungi</button>
    <p id="amule-link-message" class="revival-add-message" role="status">${message}</p>
  </form>`;
}

function Connectivity() {
  const [ports, setPorts] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const activeRequest = useRef(null);

  async function refresh() {
    activeRequest.current?.abort();
    const request = new AbortController();
    activeRequest.current = request;
    const {signal} = request;
    setBusy(true);
    setError("");
    try {
      const deadline = AbortSignal.any([signal, AbortSignal.timeout(7000)]);
      const options = {cache: "no-store", signal: deadline};
      let response = await fetch("/api/amule?action=ports", options);
      if (response.status === 400 || response.status === 404) {
        response = await fetch("/api/amule?action=status", options);
      }
      if (!response.ok) throw new Error("amule status");
      const status = await response.json();
      if (!signal.aborted) setPorts(status.peer_ports || null);
    } catch {
      if (!signal.aborted) setError("Stato delle porte non disponibile.");
    } finally {
      if (!signal.aborted) setBusy(false);
    }
  }

  useEffect(() => {
    refresh();
    return () => activeRequest.current?.abort();
  }, []);

  const endpoint = (port, state, ready) => {
    const validPort = Number.isSafeInteger(port) && port > 0 && port <= 65535;
    return html`<div><dt>${validPort ? port : "—"}</dt>
      <dd>${state === true ? ready : state === false ? "Non rilevato" : "Non disponibile"}</dd></div>`;
  };
  const wan = ports?.external_reachability;
  return html`<section class="revival-connectivity" aria-labelledby="amule-connectivity-heading">
    <header>
      <h2 id="amule-connectivity-heading">Connettività</h2>
      <button class="btn btn-sm" type="button" disabled=${busy} onClick=${refresh}>Rileva porte</button>
    </header>
    ${error ? html`<p role="status">${error}</p>` : null}
    ${ports ? html`<div class="revival-endpoints">
      <section><h3>TCP eD2k</h3><dl>${endpoint(ports.tcp, ports.tcp_listening, "In ascolto")}</dl></section>
      <section><h3>UDP Kad</h3><dl>${endpoint(ports.udp, ports.udp_listening, "Socket attivo")}</dl></section>
      <section><h3>UDP server</h3><dl>${endpoint(ports.server_udp, ports.server_udp_bound, "Socket attivo")}</dl></section>
      <section><h3>Raggiungibilità WAN</h3><p>${wan === true ? "Verificata" : wan === false ? "Prova negativa" : "Non verificata"}</p></section>
    </div>` : null}
  </section>`;
}

function RouteView({ route, cancelPartialAvailable }) {
  const [View, setView] = useState(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let present = true;
    const timeout = setTimeout(() => setFailed(true), 12000);
    views[route]().then(module => {
      if (present) setView(() => module.default);
    }).catch(() => {
      if (present) setFailed(true);
    }).finally(() => clearTimeout(timeout));
    return () => {
      present = false;
      clearTimeout(timeout);
    };
  }, [route]);
  if (View) return html`<${View} isGuest=${false} cancelPartialAvailable=${cancelPartialAvailable} />`;
  return html`<${Placeholder} kind=${failed ? "error" : "loading"}>
    ${failed ? html`<p>Impossibile aprire questa sezione.</p>
      <button class="btn btn-sm" type="button" onClick=${() => location.reload()}>Ricarica</button>` : t("app_loading")}
  <//>`;
}

export function startApp() {
  render(html`<${App} />`, document.getElementById("app"));
}
