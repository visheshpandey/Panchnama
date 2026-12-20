// Search the whole case from any page: sections, names, records, contradictions and record text.
import { api } from "./api.js";
import { esc, flagTitle, highlight, openDoc, recordText, typeName } from "./ui.js";

const box = document.getElementById("search");
const input = document.getElementById("search-input");
const list = document.getElementById("search-results");
let rows = [], at = 0, run = 0, timer;

const go = (hash) => () => {
  if (location.hash === hash) window.dispatchEvent(new HashChangeEvent("hashchange"));
  else location.hash = hash;
};
export const askLink = (q) => `#/ask?q=${encodeURIComponent(q)}`;
export const personLink = (name) => `#/entities?name=${encodeURIComponent(name)}`;

const sections = () => [...document.querySelectorAll("#nav a")].map((a) => ({ text: a.firstChild.textContent, open: go(a.getAttribute("href")) }));
// Every typed word must appear; phone numbers also match when typed without + or dashes.
const squash = (s) => s.toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
const matches = (q) => {
  const words = q.toLowerCase().split(/\s+/).filter(Boolean), tight = squash(q);
  return (...fields) => {
    const hay = fields.join(" ").toLowerCase();
    return words.every((w) => hay.includes(w)) || (tight.length > 3 && squash(hay).includes(tight));
  };
};

async function build(q) {
  if (!q) {
    const { meta } = await api.case();
    return [["Go to", sections()], ["Ask", meta.suggested_questions.slice(0, 4).map((s) => ({ text: s, open: go(askLink(s)) }))]];
  }
  const hit = matches(q);
  const [ents, docs, flags, text] = await Promise.all([api.entities(), api.documents(), api.contradictions(), api.search(q)]);
  const groups = [
    ["Go to", sections().filter((s) => hit(s.text))],
    ["People and things", ents.filter((e) => hit(e.name, e.owner || "")).sort((a, b) => hit(b.name) - hit(a.name)).slice(0, 6).map((e) => ({ text: e.name, note: e.owner ? `${typeName(e.type)}, belongs to ${e.owner}` : typeName(e.type), open: go(personLink(e.name)) }))],
    ["Records", docs.filter((d) => hit(d.title, d.filename, d.kind)).slice(0, 5).map((d) => ({ text: d.title, note: d.filename, open: () => openDoc(d.doc_id) }))],
    ["Contradictions", flags.filter((f) => hit(flagTitle(f.title), f.explanation)).slice(0, 4).map((f) => ({ text: flagTitle(f.title), note: f.explanation, open: go(`#/contradictions?focus=${f.id}`) }))],
    ["Text in records", text.slice(0, 6).map((t) => ({ text: recordText(t.text), note: `${t.doc_title}, line ${t.line}`, quote: true, open: () => openDoc(t.doc_id, t.line) }))],
  ];
  const ask = ["Ask", q.length > 1 ? [{ text: `Ask: ${q}`, open: go(askLink(q)) }] : []];
  // A typed question is most likely meant for Ask; a single word is most likely a lookup.
  if (/\?$/.test(q) || q.split(/\s+/).length > 3) groups.unshift(ask); else groups.push(ask);
  return groups;
}

function paint(q, groups) {
  rows = groups.flatMap(([, items]) => items);
  at = 0;
  const terms = q.split(/\s+/);
  let i = 0;
  const found = groups.filter(([title, items]) => items.length && title !== "Ask").length;
  list.innerHTML = (q && !found ? `<p class="empty">Nothing in the case matches “${esc(q)}”. Check the spelling, or try one word.</p>` : "")
    + groups.filter(([, items]) => items.length).map(([title, items]) => `<div role="group" aria-label="${title}"><h3 aria-hidden="true">${title}</h3>${items.map((r) =>
      `<div class="hit" role="option" id="hit-${i}" data-i="${i++}"><span class="${r.quote ? "quote" : ""}">${highlight(r.text, terms)}</span>${r.note ? `<span class="where">${esc(r.note)}</span>` : ""}</div>`).join("")}</div>`).join("");
  mark();
}

function mark() {
  list.querySelectorAll(".hit").forEach((h, i) => {
    h.setAttribute("aria-selected", i === at);
    if (i === at) h.scrollIntoView({ block: "nearest" });
  });
  if (rows.length) input.setAttribute("aria-activedescendant", `hit-${at}`); else input.removeAttribute("aria-activedescendant");
}

async function update() {
  const mine = ++run, q = input.value.trim();
  try {
    const groups = await build(q);
    if (mine === run) { paint(q, groups); if (at === 0) list.scrollTop = 0; }
  } catch (e) {
    if (mine !== run) return;
    rows = [];
    list.innerHTML = `<p class="empty">Search did not run: ${esc(e.message)}. Check that the server is running.</p>`;
  }
}

function choose(i) {
  const r = rows[i];
  if (!r) return;
  box.close();
  r.open();
}

export function openSearch() {
  if (box.open) return;
  box.showModal();
  input.value = "";
  update();
}

input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(update, 120); });
input.addEventListener("keydown", async (e) => {
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    if (rows.length) { at = (at + (e.key === "ArrowDown" ? 1 : -1) + rows.length) % rows.length; mark(); }
  } else if (e.key === "Enter" && !e.isComposing) {
    e.preventDefault();
    const picked = at;
    clearTimeout(timer);
    await update(); // results may still belong to the previous keystroke
    choose(picked < rows.length ? picked : 0);
  }
});
list.addEventListener("click", (e) => { const h = e.target.closest(".hit"); if (h) choose(+h.dataset.i); });
box.addEventListener("click", (e) => { if (e.target === box) box.close(); });
document.getElementById("search-close").addEventListener("click", () => box.close());
document.getElementById("find").addEventListener("click", openSearch);
