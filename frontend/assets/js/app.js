// App shell: hash router, case header, keyboard shortcuts.
import { api } from "./api.js";
import { store } from "./store.js";
import { closeDoc, esc } from "./ui.js";
import { openSearch } from "./search.js";
import { renderAsk } from "./views/ask.js";
import { renderAudit } from "./views/audit.js";
import { renderBrief } from "./views/brief.js";
import { renderContradictions } from "./views/contradictions.js";
import { renderEntities } from "./views/entities.js";
import { renderGraph } from "./views/graph.js";
import { renderOverview } from "./views/overview.js";
import { renderTimeline } from "./views/timeline.js";
import { renderVault } from "./views/vault.js";

const VIEWS = {
  overview: renderOverview, ask: renderAsk, timeline: renderTimeline, contradictions: renderContradictions, graph: renderGraph,
  entities: renderEntities, vault: renderVault, audit: renderAudit, brief: renderBrief,
};

async function refreshShell() {
  const { meta, stats } = await api.case();
  document.getElementById("case-card").innerHTML = `
    <p class="case-title">${esc(meta.title)}</p>
    <p class="case-sub">Case ${esc(meta.case_id)}${meta.jurisdiction ? `, ${esc(meta.jurisdiction)}` : ""}</p>`;
  document.getElementById("c-flags").textContent = stats.contradictions;
  document.getElementById("c-events").textContent = stats.events;
  document.getElementById("c-entities").textContent = stats.entities;
  document.getElementById("c-docs").textContent = stats.documents;
  document.getElementById("mode-pill").textContent = stats.llm_enabled ? "An AI model words the answers, using only the cited records." : "Working offline. Answers quote the records directly.";
}

function updatePins() {
  document.getElementById("c-pins").textContent = store.pins.length || "";
}

const side = document.getElementById("side"), menu = document.getElementById("menu");
function toggleMenu(open) {
  side.classList.toggle("open", open);
  document.body.classList.toggle("menu-open", open);
  menu.setAttribute("aria-expanded", open);
  menu.textContent = open ? "Close" : "Menu";
}

let visit = 0;
async function route() {
  const mine = ++visit;
  toggleMenu(false);
  const [path, query] = (location.hash.slice(2) || "overview").split("?");
  const name = VIEWS[path] ? path : "overview";
  document.querySelectorAll("#nav a").forEach((a) => {
    const on = a.dataset.view === name;
    a.classList.toggle("active", on);
    if (on) { a.setAttribute("aria-current", "page"); document.title = `${a.firstChild.textContent} | Panchnama`; } else a.removeAttribute("aria-current");
  });
  // Each visit draws into its own element, so a slow page cannot overwrite a newer one.
  const root = document.createElement("div");
  root.innerHTML = '<p class="empty">Loading…</p>';
  document.getElementById("view").replaceChildren(root);
  closeDoc();
  let target;
  try {
    target = await VIEWS[name](root, new URLSearchParams(query || ""), refreshShell);
  } catch (e) {
    root.innerHTML = `<p class="empty">This section did not load: ${esc(e.message)}. Check that the server is running, then reload the page.</p>`;
  }
  if (mine !== visit) return;
  if (target instanceof Element) target.scrollIntoView({ block: "start" });
  else window.scrollTo({ top: 0 });
}

document.getElementById("drawer-close").addEventListener("click", closeDoc);
document.getElementById("scrim").addEventListener("click", () => { closeDoc(); toggleMenu(false); });
menu.addEventListener("click", () => toggleMenu(!side.classList.contains("open")));
side.addEventListener("click", (e) => { if (e.target.closest("a")) toggleMenu(false); });
document.getElementById("skip").addEventListener("click", (e) => { e.preventDefault(); document.getElementById("view").focus(); });
document.addEventListener("keydown", (e) => {
  if (document.getElementById("search").open) return; // the dialog handles its own keys
  if (e.key === "Escape") { closeDoc(); toggleMenu(false); }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openSearch(); }
  if (e.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) {
    e.preventDefault();
    openSearch();
  }
});
window.addEventListener("hashchange", route);
store.subscribe(updatePins);

updatePins();
refreshShell().catch(() => {});
route();
