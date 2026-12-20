// Shared UI helpers: escaping, labels, toast and the source record pane.
import { api } from "./api.js";

export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

export function mount(target, markup) {
  target.innerHTML = markup;
  return target;
}

export const TYPE_COLORS = {
  PERSON: "#1d3fb0", ORG: "#7a3e9d", LOCATION: "#2c7a52", VEHICLE: "#b86a00", OBJECT: "#17253d",
  PHONE: "#0d7c8c", MONEY: "#8a7300", TOWER: "#6b7789", CAMERA: "#6b7789", ACCOUNT: "#6b7789",
};
const TYPE_NAMES = {
  PERSON: ["Person", "People"], ORG: ["Organisation", "Organisations"], LOCATION: ["Place", "Places"], VEHICLE: ["Vehicle", "Vehicles"],
  OBJECT: ["Object", "Objects"], PHONE: ["Phone", "Phones"], MONEY: ["Amount", "Amounts"], TOWER: ["Cell tower", "Cell towers"],
  CAMERA: ["Camera", "Cameras"], ACCOUNT: ["Account", "Accounts"],
};
export const typeName = (t, many = false) => TYPE_NAMES[t]?.[many ? 1 : 0] || t;
export const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

// Table-style records join their fields with pipes or dots; show them as a readable list.
export const recordText = (s) => String(s ?? "").replace(/\s+[|·]\s+/g, "; ");
// Flag titles join two names with an arrow; say it in words.
export const flagTitle = (s) => String(s ?? "").replace(/\s*↔\s*/g, " and ");
// Attributes that make an element open a source line, by mouse or keyboard.
export const opens = (s) => `data-doc="${esc(s.doc_id)}" data-line="${s.line}"${s.end_line ? ` data-end="${s.end_line}"` : ""} role="button" tabindex="0"`;
export const where = (s) => `<p class="where"><b>${esc(s.doc_title)}</b>, line ${s.line}</p>`;

let toastTimer;
export function toast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), 2400);
}

export function highlight(text, terms = []) {
  let out = esc(text);
  const clean = [...new Set(terms)].filter((t) => t && t.length > 2).sort((a, b) => b.length - a.length);
  for (const t of clean) {
    const re = new RegExp(`\\b(${t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\w*)`, "gi");
    out = out.replace(re, "<mark>$1</mark>");
  }
  return out;
}

// ---- Source record pane: docked beside the view when wide, an overlay when narrow ----
const sheet = document.getElementById("sheet");
export const paneDocks = () => window.matchMedia("(min-width: 1240px)").matches;
let openRequest = 0;

export async function openDoc(docId, line = null, endLine = null) {
  const mine = ++openRequest;
  const body = document.getElementById("drawer-body");
  sheet.classList.add("doc-open");
  if (!paneDocks()) document.getElementById("drawer-close").focus();
  try {
    const d = await api.document(docId);
    if (mine !== openRequest) return;
    document.getElementById("drawer-kind").textContent = `${d.kind}, ${d.filename}`;
    document.getElementById("drawer-title").textContent = d.title;
    document.getElementById("drawer-meta").textContent = `SHA-256 ${d.sha256}`;
    body.classList.toggle("data", /\.(csv|json|log)$/i.test(d.filename));
    const from = line ?? -1, to = endLine ?? line ?? -1;
    body.innerHTML = d.lines.map((tx, i) => {
      const n = i + 1;
      return `<div class="src-line ${n >= from && n <= to ? "hl" : ""}"><span class="ln">${n}</span><span class="tx">${esc(tx) || " "}</span></div>`;
    }).join("");
    // Scroll only the pane, so the page stays where the reader left it.
    const hit = body.querySelector(".hl");
    body.scrollTop = hit ? hit.offsetTop - body.offsetTop - body.clientHeight / 3 : 0;
  } catch (e) {
    if (mine !== openRequest) return;
    document.getElementById("drawer-title").textContent = "Record not opened";
    document.getElementById("drawer-kind").textContent = "";
    document.getElementById("drawer-meta").textContent = "";
    body.innerHTML = `<p class="empty" style="padding:22px">${esc(e.message)}. Close this and try again.</p>`;
  }
}
export function closeDoc() {
  openRequest++;
  sheet.classList.remove("doc-open");
}

// Any element with data-doc opens its source line. Real links inside it keep working.
document.addEventListener("click", (ev) => {
  const t = ev.target.closest("[data-doc]");
  if (!t || ev.target.closest("a[href]")) return;
  openDoc(t.dataset.doc, t.dataset.line ? +t.dataset.line : null, t.dataset.end ? +t.dataset.end : null);
});
document.addEventListener("keydown", (ev) => {
  if ((ev.key === "Enter" || ev.key === " ") && ev.target.matches("[role=button]")) { ev.preventDefault(); ev.target.click(); }
});
