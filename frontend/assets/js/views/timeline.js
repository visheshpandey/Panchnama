// Timeline: one chronology normalised from every timestamp format in the case.
import { api } from "../api.js";
import { esc, mount, opens, recordText } from "../ui.js";

const state = { scope: "incident", kind: "all", hideAdmin: true };

export async function renderTimeline(root) {
  const [events, flags] = await Promise.all([api.timeline(), api.contradictions()]);
  const flagged = new Map();
  flags.forEach((c) => [c.a, c.b, ...(c.also || [])].forEach((s) => flagged.set(s.chunk_id, c.id)));
  const kinds = [...new Set(events.map((e) => e.doc_kind))].sort();

  mount(root, `
    <div class="page-head"><div><h1>Timeline</h1>
      <p>${events.length} events from every record, put onto one clock. A time in red belongs to a record that another one contradicts.</p></div></div>
    <div class="filters">
      <button class="filter" data-scope="incident">Night of the theft</button>
      <button class="filter" data-scope="all">Whole case</button>
      <select id="kind" aria-label="Type of record"><option value="all">All records</option>${kinds.map((k) => `<option ${state.kind === k ? "selected" : ""}>${esc(k)}</option>`).join("")}</select>
      <label class="toggle" style="margin-left:8px"><input type="checkbox" id="hide-admin" ${state.hideAdmin ? "checked" : ""} /> Hide paperwork dates</label>
    </div>
    <div class="tl" id="tl"></div>`);

  function draw() {
    let list = events;
    if (state.hideAdmin) list = list.filter((e) => e.category !== "admin");
    if (state.scope === "incident") list = list.filter((e) => e.iso >= "2026-11-14T21:00" && e.iso <= "2026-11-15T01:30");
    if (state.kind !== "all") list = list.filter((e) => e.doc_kind === state.kind);
    let lastDay = "";
    root.querySelector("#tl").innerHTML = list.map((e) => {
      const day = e.date !== lastDay ? `<h2 class="tl-day">${esc(e.date)}</h2>` : "";
      lastDay = e.date;
      const flag = flagged.get(e.chunk_id);
      return `${day}
        <div class="tl-ev ${flag ? "flag" : ""}" ${opens(e)}>
          <div class="tl-time">${e.time}${e.approximate ? "<small>about</small>" : ""}${e.date_inferred ? "<small>date inferred</small>" : ""}</div>
          <div><p class="quote">${esc(recordText(e.text))}</p>
            <p class="where"><b>${esc(e.doc_title)}</b>, line ${e.line}, written as “${esc(e.raw)}”${flag ? `. <a href="#/contradictions?focus=${flag}">See the contradiction</a>` : ""}</p></div>
        </div>`;
    }).join("") || '<p class="empty">No events match. Try the whole case, or all records.</p>';
    root.querySelectorAll("[data-scope]").forEach((b) => b.classList.toggle("active", b.dataset.scope === state.scope));
  }
  root.querySelector(".filters").addEventListener("click", (e) => {
    const b = e.target.closest("[data-scope]");
    if (b) { state.scope = b.dataset.scope; draw(); }
  });
  root.querySelector("#kind").addEventListener("change", (e) => { state.kind = e.target.value; draw(); });
  root.querySelector("#hide-admin").addEventListener("change", (e) => { state.hideAdmin = e.target.checked; draw(); });
  draw();
}
