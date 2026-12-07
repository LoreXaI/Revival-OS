import { store } from "./store.js";
import { api, API_TIMEOUT_MS } from "./api.js";

const resources = new Map();
const active = new Map();
const pending = new Map();
const failures = new Set();
let period;
let nextTick;
let statusActive = false;
let generation = 0;
const interval = 15000;

function report(key, failed) {
  if (failed === failures.has(key)) return;
  const first = failures.size === 0;
  if (failed) failures.add(key);
  else failures.delete(key);
  store.set("revival:error:" + key, failed);
  store.set("revival:error", failures.size > 0);
  if (failed && first) schedule(4000);
}

function cancel(key) {
  const current = pending.get(key);
  pending.delete(key);
  current?.controller.abort();
}

function seed(key, label, load, publish) {
  if (document.hidden || pending.has(key)) return pending.get(key)?.request;
  const controller = new AbortController();
  const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(API_TIMEOUT_MS)]);
  const current = () => !controller.signal.aborted && (label === generation || label === active.get(key));
  const request = load(signal).then(result => {
    if (!current()) return;
    publish(result);
    report(key, false);
  }).catch(error => {
    if (error.status !== 401 && current()) report(key, true);
  }).finally(() => {
    if (pending.get(key)?.request === request) pending.delete(key);
  });
  pending.set(key, {controller, request});
  return request;
}

async function refresh(key, afterPending = false) {
  const label = active.get(key);
  if (!label) return;
  if (afterPending && pending.has(key)) await pending.get(key).request;
  if (label === active.get(key)) {
    return seed(key, label, resources.get(key).list, rows => store.set(key, rows || []));
  }
}

function tick(manual = false) {
  clearTimeout(period);
  period = undefined;
  if (!statusActive || document.hidden) return;
  schedule(interval);
  seed("status", generation, async signal => {
    const value = await api.get("status", {signal});
    if (!value || value.ec_connected === false) throw new Error("amule_ec_disconnected");
    return value;
  }, value => store.set("status", value));
  for (const key of active.keys()) {
    if (manual || resources.get(key).poll !== false || failures.has(key)) refresh(key);
  }
}

function schedule(delay) {
  const due = Date.now() + delay;
  if (!statusActive || document.hidden || (period && nextTick <= due)) return;
  clearTimeout(period);
  nextTick = due;
  period = setTimeout(tick, delay);
}

document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    clearTimeout(period);
    period = undefined;
    for (const key of pending.keys()) cancel(key);
  } else tick();
});

export const data = {
  register(spec) { resources.set(spec.key, spec); },
  ensure(key) {
    if (active.has(key) || !resources.has(key)) return;
    active.set(key, Symbol(key));
    return refresh(key);
  },
  release(key) {
    active.delete(key);
    cancel(key);
    report(key, false);
    store.set(key, undefined);
  },
  ensureStatus() {
    if (statusActive) return;
    statusActive = true;
    tick();
  },
  refresh: key => refresh(key, true),
  retry: () => tick(true),
  isLive: () => false,
  stop() {
    generation++;
    statusActive = false;
    clearTimeout(period);
    period = undefined;
    for (const key of pending.keys()) cancel(key);
    for (const key of active.keys()) {
      report(key, false);
      store.set(key, undefined);
    }
    active.clear();
    report("status", false);
    store.set("status", undefined);
  },
};
