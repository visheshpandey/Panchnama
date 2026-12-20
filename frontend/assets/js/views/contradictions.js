// Contradictions: conflicting records side by side, each opening at its exact line.
import { api } from "../api.js";
import { esc, flagTitle, mount, opens, recordText, where } from "../ui.js";

const TYPES = {
  ALIBI: "Whereabouts", DENIAL: "Denied contact", QUANTITY: "Number of items",
  HEADCOUNT: "Number of people", VEHICLE: "Vehicle", POLARITY: "Opposite claims",
};
const typeLabel = (t) => TYPES[t] || t;
const side = (s) => `<div ${opens(s)}>${where(s)}<p class="quote">“${esc(recordText(s.text))}”</p></div>`;

export async function renderContradictions(root, params) {
  const flags = await api.contradictions();
  let active = "ALL";
  const types = [...new Set(flags.map((f) => f.type))];
  const high = flags.filter((f) => f.severity === "high").length;

  mount(root, `
    <div class="page-head"><div><h1>Contradictions</h1>
      <p>Statements are checked against each other and against call towers, door badges and chats. ${high} of the ${flags.length} found are high severity. Open one to compare the two records.</p></div></div>
    <div class="filters">
      <button class="filter" data-type="ALL">All ${flags.length}</button>
      ${types.map((t) => `<button class="filter" data-type="${t}">${typeLabel(t)} ${flags.filter((f) => f.type === t).length}</button>`).join("")}
    </div>
    <div id="flags"></div>`);

  function draw() {
    const list = active === "ALL" ? flags : flags.filter((f) => f.type === active);
    root.querySelector("#flags").innerHTML = list.map((c) => `
      <details class="flag-card" id="${c.id}">
        <summary><h2>${esc(flagTitle(c.title))}</h2><span class="sev ${c.severity === "high" ? "red" : ""}">${c.severity === "high" ? "High" : esc(c.severity[0].toUpperCase() + c.severity.slice(1))}</span>
          <p>${esc(c.explanation)} <span class="pair">${esc(c.a.doc_title)} and ${esc(c.b.doc_title)}</span></p></summary>
        <div class="vs">${side(c.a)}${side(c.b)}</div>
        ${c.also?.length ? `<p>Also contradicted by ${c.also.map((s) => `<button class="linkish" data-doc="${s.doc_id}" data-line="${s.line}">${esc(s.doc_title || s.doc_id)}, line ${s.line}</button>`).join("; ")}</p>` : ""}
        <p class="where">${typeLabel(c.type)}, ${c.id}${c.delta ? `, ${esc(c.delta)}` : ""}. ${esc(c.disclaimer)}</p>
      </details>`).join("") || '<p class="empty">No contradictions found.</p>';
    root.querySelectorAll("[data-type]").forEach((b) => b.classList.toggle("active", b.dataset.type === active));
  }
  root.querySelector(".filters").addEventListener("click", (e) => {
    const b = e.target.closest("[data-type]");
    if (b) { active = b.dataset.type; draw(); }
  });
  draw();
  const target = params.get("focus") && document.getElementById(params.get("focus"));
  if (target) { target.open = true; target.classList.add("focus"); return target; }
  const top = root.querySelector(".flag-card");
  if (top) top.open = true;
}
