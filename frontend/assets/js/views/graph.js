// Link graph: who / what / where appear together in the same record.
import { api } from "../api.js";
import { TYPE_COLORS, esc, mount, plural, typeName } from "../ui.js";
import { profileHTML } from "./entities.js";

export async function renderGraph(root) {
  const g = await api.graph();
  mount(root, `
    <div class="page-head"><div><h1>Connections</h1>
    <p>A line means two names appear in the same record, and a thicker line means more shared records. Dashed lines join a phone number to its owner. Select a name to read its records.</p></div></div>
    <div class="legend">${Object.entries(TYPE_COLORS).slice(0, 7).map(([t, c]) => `<span><i class="dot" style="background:${c}"></i>${typeName(t)}</span>`).join("")}
      <span><i class="dot ring"></i>In a contradiction</span></div>
    <div class="split">
      <div id="graph"></div>
      <div class="profile" id="g-profile"></div>
    </div>`);

  const ensureVis = () => new Promise((res) => {
    if (window.vis) return res();
    const iv = setInterval(() => { if (window.vis) { clearInterval(iv); res(); } }, 60);
    setTimeout(() => { clearInterval(iv); res(); }, 6000);
  });
  await ensureVis();
  if (!window.vis) {
    root.querySelector("#graph").innerHTML = '<p class="empty" style="padding:22px">The graph could not be drawn. The same names are listed under People and things.</p>';
    return;
  }
  const nodes = new vis.DataSet(g.nodes.map((n) => ({
    id: n.id, label: n.label, value: n.count,
    color: { background: TYPE_COLORS[n.type] || "#6b7789", border: n.flagged ? "#b3211d" : "#ffffff",
             highlight: { background: "#ffe866", border: "#17253d" } },
    borderWidth: n.flagged ? 4 : 2,
    font: { color: "#17253d", size: 20, face: "Bahnschrift, Inter, sans-serif", strokeWidth: 4, strokeColor: "#eff5ef" },
    shape: n.type === "PERSON" ? "dot" : n.type === "LOCATION" ? "square" : n.type === "PHONE" ? "diamond" : "dot",
    title: `${typeName(n.type)}, ${plural(n.count, "mention")}`,
  })));
  const edges = new vis.DataSet(g.edges.map((e, i) => ({
    id: i, from: e.from, to: e.to, value: e.weight,
    dashes: e.kind === "owns", color: { color: e.kind === "owns" ? "#0d7c8c" : "rgba(74,88,112,0.25)", highlight: "#1d3fb0" },
    title: e.kind === "owns" ? "Phone owner" : plural(e.weight, "shared record"),
  })));
  const net = new vis.Network(root.querySelector("#graph"), { nodes, edges }, {
    nodes: { scaling: { min: 8, max: 30 } },
    edges: { scaling: { min: 1, max: 6 }, smooth: { type: "continuous" } },
    physics: { barnesHut: { gravitationalConstant: -5200, springLength: 140, springConstant: 0.03 }, stabilization: { iterations: 250 } },
    interaction: { hover: true, tooltipDelay: 120 },
  });
  const box = root.querySelector("#g-profile");
  async function show(name) {
    try { box.innerHTML = profileHTML(await api.entity(name)); } catch { box.innerHTML = `<div class="muted">${esc(name)}</div>`; }
  }
  net.on("click", (p) => { if (p.nodes[0]) show(p.nodes[0]); });
  box.addEventListener("click", (e) => {
    const c = e.target.closest("[data-entity]");
    if (c) { net.selectNodes([c.dataset.entity]); net.focus(c.dataset.entity, { scale: 1.1, animation: true }); show(c.dataset.entity); }
  });
  const first = g.nodes.filter((n) => n.type === "PERSON").sort((a, b) => b.count - a.count)[0] || g.nodes[0];
  if (first) { show(first.id); net.selectNodes([first.id]); }
}
