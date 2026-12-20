// People and things: every extracted entity, plus the profile shared with the link graph.
import { api } from "../api.js";
import { esc, flagTitle, mount, opens, plural, recordText, typeName, where } from "../ui.js";

export function profileHTML(p) {
  const list = (title, items) => items?.length ? `<section><h3>${title}</h3><ul>${items.map((i) => `<li>${i}</li>`).join("")}</ul></section>` : "";
  return `
    <h2>${esc(p.name)}</h2>
    <p class="muted">${typeName(p.type)}, ${plural(p.mentions, "mention")} in ${plural(p.docs.length, "record")}</p>
    ${p.owner ? `<p>Belongs to <b>${esc(p.owner)}</b></p>` : ""}
    ${list(p.phones?.length > 1 ? "Phone numbers" : "Phone number", p.phones?.map(esc))}
    ${list("Contradictions", p.flags?.map((f) => `<a class="red" href="#/contradictions?focus=${f.id}">${esc(flagTitle(f.title))}</a>`))}
    ${list("Appears most with", p.connections?.map(([n, c]) => `<button class="linkish" data-entity="${esc(n)}">${esc(n)}</button> <span class="muted">${plural(c, "time")}</span>`))}
    <section><h3>Records in time order</h3>${p.records.map((r) => `
      <div class="rec" ${opens(r)}>${r.time ? `<span class="where">${esc(r.time.replace("T", " ").slice(0, 16))}</span>` : ""}
        <p class="quote">${esc(recordText(r.text).slice(0, 220))}</p>${where(r)}</div>`).join("")}</section>`;
}

export async function renderEntities(root, params) {
  const ents = await api.entities();
  const types = ["PERSON", "ORG", "LOCATION", "VEHICLE", "PHONE", "OBJECT", "MONEY", "TOWER", "CAMERA", "ACCOUNT"].filter((t) => ents.some((e) => e.type === t));
  const wanted = ents.find((e) => e.name === params.get("name"));
  let active = wanted?.type || types[0] || "ALL", selected = null;

  mount(root, `
    <div class="page-head"><div><h1>People and things</h1>
    <p>Names, places, vehicles and numbers found across the case. Phone numbers are matched to their owners, so a call record that shows only a number still leads to a person.</p></div></div>
    <div class="filters">${[...types, "ALL"].map((t) => `<button class="filter" data-t="${t}">${t === "ALL" ? "Everything" : typeName(t, true)} ${t === "ALL" ? ents.length : ents.filter((e) => e.type === t).length}</button>`).join("")}</div>
    <div class="split people">
      <div class="scroll"><table class="tbl"><thead><tr><th>Name</th><th>Mentions</th><th>Records</th><th id="owner-h">Belongs to</th></tr></thead><tbody id="ents"></tbody></table></div>
      <div class="profile" id="ent-profile" aria-live="polite"></div>
    </div>`);

  const draw = () => {
    const list = ents.filter((e) => active === "ALL" || e.type === active);
    const owners = list.some((e) => e.owner);
    root.querySelector("#owner-h").hidden = !owners;
    root.querySelector("#ents").innerHTML = list.map((e) => `
      <tr data-entity="${esc(e.name)}" class="${e.name === selected ? "active" : ""}"><td><button class="linkish">${esc(e.name)}</button></td>
        <td class="num">${e.mentions}</td><td class="num">${e.docs.length}</td>${owners ? `<td>${esc(e.owner || "")}</td>` : ""}</tr>`).join("");
    root.querySelectorAll("[data-t]").forEach((b) => b.classList.toggle("active", b.dataset.t === active));
  };
  const box = root.querySelector("#ent-profile");
  const show = async (name) => {
    selected = name;
    root.querySelectorAll("#ents tr").forEach((r) => r.classList.toggle("active", r.dataset.entity === name));
    try {
      const p = await api.entity(name);
      if (selected === name) box.innerHTML = profileHTML(p);
    } catch (e) { box.innerHTML = `<p class="empty">Profile not loaded: ${esc(e.message)}</p>`; }
  };
  root.querySelector(".filters").addEventListener("click", (e) => {
    const b = e.target.closest("[data-t]");
    if (b) { active = b.dataset.t; draw(); }
  });
  // Bound to this view's own markup, which is replaced on navigation, so listeners never pile up.
  root.querySelector(".split").addEventListener("click", async (e) => {
    const c = e.target.closest("[data-entity]");
    if (!c) return;
    // Keep the address in step, so this person can be bookmarked or shared.
    history.replaceState(null, "", `#/entities?name=${encodeURIComponent(c.dataset.entity)}`);
    await show(c.dataset.entity);
    if (box.getBoundingClientRect().top < 0) box.scrollIntoView({ block: "start" });
  });
  draw();
  const top = wanted || ents.find((e) => active === "ALL" || e.type === active);
  if (top) await show(top.name);
  if (wanted && box.getBoundingClientRect().top > window.innerHeight) return box;
}
