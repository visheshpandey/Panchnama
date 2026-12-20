// Overview: what this case is, what needs checking first, and a way into every section.
import { api } from "../api.js";
import { askLink, personLink } from "../search.js";
import { esc, flagTitle, mount, opens, plural, recordText, where } from "../ui.js";

export async function renderOverview(root) {
  const [{ meta, stats }, flags, ents, events, docs] = await Promise.all([api.case(), api.contradictions(), api.entities(), api.timeline(), api.documents()]);
  const first = [...new Map(flags.filter((f) => f.severity === "high").map((f) => [f.title, f])).values()].slice(0, 5);
  const people = ents.filter((e) => e.type === "PERSON").slice(0, 8);
  const inFlags = (name) => flags.filter((f) => `${f.title} ${f.explanation}`.includes(name)).length;
  // Key times: the moments that a contradiction turns on, one per clock time.
  const disputed = new Set(flags.flatMap((f) => [f.a, f.b, ...(f.also || [])]).map((s) => s.chunk_id));
  const times = [...new Map(events.filter((e) => e.category !== "admin" && disputed.has(e.chunk_id)).map((e) => [e.iso, e])).values()].slice(0, 6);

  mount(root, `
    <h1>${esc(meta.title)}</h1>
    <p class="lead">${plural(stats.documents, "record")}, ${plural(stats.events, "dated event")} and ${plural(stats.entities, "name", "names and numbers")} on file. The records disagree in ${plural(stats.contradictions, "place")}.</p>
    <form class="ask-box" id="ov-ask" autocomplete="off">
      <input type="text" name="question" aria-label="Ask a question about the case" placeholder="Ask a question, such as ${esc(meta.suggested_questions[2] || meta.suggested_questions[0] || "Who was there?")}" />
      <button class="btn primary" type="submit">Ask</button>
    </form>
    <div class="over">
      <section class="first"><header><h2>Check these first</h2><a href="#/contradictions">All ${flags.length} contradictions</a></header>
        ${first.map((f) => `<a class="row" href="#/contradictions?focus=${f.id}"><b>${esc(flagTitle(f.title))}</b><span>${esc(f.explanation)}</span></a>`).join("") || '<p class="empty">No high-severity contradictions.</p>'}
      </section>
      <section><header><h2>People</h2><a href="#/entities">All people and things</a></header>
        <table class="tbl"><thead><tr><th>Name</th><th>Mentions</th><th>Contradictions</th></tr></thead><tbody>
        ${people.map((p) => `<tr><td><a href="${personLink(p.name)}">${esc(p.name)}</a></td><td class="num">${p.mentions}</td><td class="num">${inFlags(p.name) ? `<b class="red">${inFlags(p.name)}</b>` : "0"}</td></tr>`).join("")}</tbody></table>
      </section>
      <section><header><h2>Disputed times</h2><a href="#/timeline">Full timeline</a></header>
        ${times.map((e) => `<div class="tl-ev" ${opens(e)}><div class="tl-time">${e.time}<small>${esc(e.date.replace(/ \d{4}$/, ""))}</small></div><div><p class="quote clip">${esc(recordText(e.text))}</p>${where(e)}</div></div>`).join("") || '<p class="empty">No disputed times.</p>'}
      </section>
      <section><header><h2>Records</h2><a href="#/vault">Add or check files</a></header>
        <ul class="docs">${docs.map((d) => `<li><button class="linkish" data-doc="${esc(d.doc_id)}">${esc(d.title)}</button> <span class="where">${esc(d.filename)}</span></li>`).join("")}</ul>
      </section>
    </div>`);
  root.querySelector("#ov-ask").addEventListener("submit", (e) => {
    e.preventDefault();
    const q = e.target.question.value.trim();
    if (q.length > 1) location.hash = askLink(q);
  });
}
