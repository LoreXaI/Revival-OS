import { api } from "./api.js";
import { data } from "./events.js";
import { html, useEffect, useState, useStore } from "./dom.js";

const pageSize = 100;

export function usePagedResource(key, path, field, identity, init) {
  const [offset, setOffset] = useState(0);
  const [total, setTotal] = useState(0);
  const failed = useStore("revival:error:" + key);
  useEffect(() => {
    let present = true;
    const separator = path.includes("?") ? "&" : "?";
    data.register({
      key, id: identity,
      list: signal => api.get(path + separator + "limit=" + pageSize + "&offset=" + offset, {signal})
        .then(reply => {
          const rows = reply[field];
          if (!Array.isArray(rows) || !Number.isSafeInteger(reply.total) || reply.total < 0) {
            throw new Error("Risposta dell’elenco non valida.");
          }
          if (present) {
            setTotal(reply.total);
            if (offset >= reply.total && offset > 0) {
              setOffset(Math.max(0, Math.floor((reply.total - 1) / pageSize) * pageSize));
            }
          }
          return rows;
        }),
    });
    data.ensure(key);
    return () => { present = false; data.release(key); };
  }, [offset]);
  useEffect(() => { if (init) init(); }, []);
  return {
    offset, total, pageSize, failed,
    previous: () => setOffset(value => Math.max(0, value - pageSize)),
    next: () => { if (offset + pageSize < total) setOffset(offset + pageSize); },
  };
}

export function Pages({ page }) {
  const { offset, total, pageSize, previous, next } = page;
  if (total <= pageSize) return null;
  return html`<div class="revival-pagination">
    <span>${offset + 1}–${Math.min(offset + pageSize, total)} di ${total} · Filtri sulla pagina corrente</span>
    <button class="btn btn-sm" type="button" disabled=${offset === 0} onClick=${previous}>Precedenti</button>
    <button class="btn btn-sm" type="button" disabled=${offset + pageSize >= total} onClick=${next}>Successivi</button>
  </div>`;
}
