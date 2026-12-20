// Case brief: pinned findings + flags + timeline + hashes, exported as Markdown.
import { api } from "../api.js";
import { store } from "../store.js";
import { esc, mount, toast } from "../ui.js";

function md(src) {
  // Minimal, safe Markdown renderer for the brief (headings, lists, tables, quotes, bold/italic, code).
  const lines = esc(src).split("\n");
  let out = "", inList = false, inTable = false;
  const inline = (s) => s.replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>").replace(/\*([^*]+)\*/g, "<i>$1</i>").replace(/_([^_]+)_/g, "<i>$1</i>");
  for (const l of lines) {
    if (/^\|/.test(l)) {
      if (/^\|[-| ]+\|$/.test(l)) continue;
      if (!inTable) { out += "<table>"; inTable = true; }
      out += "<tr>" + l.split("|").slice(1, -1).map((c) => `<td>${inline(c.trim())}</td>`).join("") + "</tr>";
      continue;
    } else if (inTable) { out += "</table>"; inTable = false; }
    if (/^\s*- /.test(l)) {
      if (!inList) { out += "<ul>"; inList = true; }
      out += `<li${/^\s{2}/.test(l) ? ' style="margin-left:16px;list-style:circle"' : ""}>${inline(l.replace(/^\s*- /, ""))}</li>`;
      continue;
    } else if (inList) { out += "</ul>"; inList = false; }
    if (/^### /.test(l)) out += `<h3>${inline(l.slice(4))}</h3>`;
    else if (/^## /.test(l)) out += `<h2>${inline(l.slice(3))}</h2>`;
    else if (/^# /.test(l)) out += `<h1>${inline(l.slice(2))}</h1>`;
    else if (/^&gt; /.test(l)) out += `<blockquote>${inline(l.slice(5))}</blockquote>`;
    else if (l.trim()) out += `<p>${inline(l)}</p>`;
  }
  return out + (inList ? "</ul>" : "") + (inTable ? "</table>" : "");
}

export async function renderBrief(root) {
  let markdown = "";
  const { meta } = await api.case();
  mount(root, `
    <div class="page-head"><div><h1>Case brief</h1>
    <p>Add answers from the Ask tab, then create a brief with those findings, every contradiction, the incident timeline and the file hashes.</p></div></div>
    <div class="brief">
      <div>
        <label for="analyst">Prepared by</label><input type="text" id="analyst" value="Investigating Analyst" />
        <h2>Answers to include</h2>
        <div id="pins">${store.pins.map((p, i) => `<div class="pin"><div>${esc(p.question)}<p class="where">${p.status === "answered" ? `${esc(p.confidence_label)} confidence, ${p.confidence} of 100` : "Not enough evidence"}</p></div><button class="linkish" data-un="${i}" aria-label="Remove: ${esc(p.question)}">Remove</button></div>`).join("") || '<p class="muted">None yet. <a href="#/ask">Ask a question</a> and choose “Add to brief”. You can also create a brief without any.</p>'}</div>
        <div class="actions"><button class="btn primary" id="gen">Create brief</button><button class="btn" id="dl" disabled>Download .md</button></div>
      </div>
      <div class="md" id="md"><p class="muted">The brief will appear here.</p></div>
    </div>`);
  root.querySelector("#pins").addEventListener("click", (e) => {
    const b = e.target.closest("[data-un]");
    if (b) { store.togglePin(store.pins[+b.dataset.un]); renderBrief(root); }
  });
  root.querySelector("#gen").addEventListener("click", async () => {
    try {
      markdown = await api.brief(store.pins, root.querySelector("#analyst").value || "Analyst");
    } catch (e) { toast(`Brief not created: ${e.message}`); return; }
    root.querySelector("#md").innerHTML = md(markdown);
    root.querySelector("#dl").disabled = false;
    toast("Brief created and added to the activity log");
  });
  root.querySelector("#dl").addEventListener("click", () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([markdown], { type: "text/markdown" }));
    a.download = `${meta.case_id}_case_brief.md`;
    a.click();
  });
}
