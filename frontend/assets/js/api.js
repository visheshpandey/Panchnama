// Thin API client. Every call goes through here so errors surface consistently.
async function request(path, opts = {}) {
  const res = await fetch(`/api${path}`, {
    headers: opts.body && !(opts.body instanceof FormData) ? { "Content-Type": "application/json" } : {},
    ...opts,
  });
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try { msg = (await res.json()).detail || msg; } catch { /* not json */ }
    throw new Error(msg);
  }
  const type = res.headers.get("content-type") || "";
  return type.includes("application/json") ? res.json() : res.text();
}

const cache = new Map();
async function cached(path) {
  if (!cache.has(path)) cache.set(path, request(path).catch((e) => { cache.delete(path); throw e; }));
  return cache.get(path);
}

export const api = {
  clearCache: () => cache.clear(),
  case: () => cached("/case"),
  ask: (question, use_llm = true) => request("/ask", { method: "POST", body: JSON.stringify({ question, use_llm }) }),
  documents: () => cached("/documents"),
  document: (id) => cached(`/documents/${encodeURIComponent(id)}`),
  search: (q) => request(`/search?k=6&q=${encodeURIComponent(q)}`),
  timeline: () => cached("/timeline"),
  contradictions: () => cached("/contradictions"),
  entities: () => cached("/entities"),
  entity: (name) => request(`/entities/${encodeURIComponent(name)}`),
  graph: () => cached("/graph"),
  integrity: () => request("/integrity"),
  audit: () => request("/audit"),
  brief: (pins, analyst) => request("/brief", { method: "POST", body: JSON.stringify({ pins, analyst }) }),
  upload: (files) => {
    const fd = new FormData();
    [...files].forEach((f) => fd.append("files", f));
    return request("/documents", { method: "POST", body: fd });
  },
};
