// Tiny client-side store: chat history and pinned findings (kept for the session).
const listeners = new Set();
const KEY = "panchnama.pins.v1";

function load() {
  try { return JSON.parse(localStorage.getItem(KEY) || "[]"); } catch { return []; }
}

export const store = {
  history: [],
  pins: load(),
  subscribe(fn) { listeners.add(fn); return () => listeners.delete(fn); },
  emit() { listeners.forEach((fn) => fn(this)); },
  togglePin(result) {
    const i = this.pins.findIndex((p) => p.question === result.question);
    if (i >= 0) this.pins.splice(i, 1);
    else this.pins.push(result);
    try { localStorage.setItem(KEY, JSON.stringify(this.pins)); } catch { /* storage unavailable */ }
    this.emit();
    return i < 0;
  },
  isPinned(q) { return this.pins.some((p) => p.question === q); },
};
