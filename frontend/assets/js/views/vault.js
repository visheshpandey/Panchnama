// Evidence vault: documents, SHA-256 integrity verification and uploads.
import { api } from "../api.js";
import { esc, mount, plural, toast } from "../ui.js";

export async function renderVault(root, _params, refreshShell) {
  const rows = await api.integrity();
  const intact = rows.filter((r) => r.intact).length;
  mount(root, `
    <div class="page-head">
      <div><h1>Records</h1>
      <p class="verdict">${intact === rows.length ? `<span class="green">All ${rows.length} files are unchanged</span>` : `<span class="red">${plural(rows.length - intact, "record has", "records have")} changed since loading</span>`}</p>
      <p>Each file is fingerprinted with SHA-256 when it is loaded and checked again whenever this page opens.</p></div>
      <button class="btn" id="reverify">Check again</button>
    </div>
    <label class="drop" id="drop">
      <input type="file" class="sr" id="file" multiple accept=".txt,.md,.csv,.json,.log" />
      <span>Choose files to add</span> or drop them here. Text, Markdown, CSV, JSON or log, up to 2 MB each. Use fictional or authorised data only.
    </label>
    <div class="scroll"><table class="tbl">
        <thead><tr><th>Record</th><th>Type</th><th>Size</th><th>SHA-256</th><th>Check</th></tr></thead>
        <tbody>${rows.map((r) => `
          <tr data-doc="${r.doc_id}">
            <td><button class="linkish">${esc(r.filename)}</button></td>
            <td>${esc(r.kind)}${r.uploaded ? ", added by you" : ""}</td>
            <td class="num">${(r.size / 1024).toFixed(1)} KB</td>
            <td class="hash" title="${r.sha256}">${r.sha256.slice(0, 16)}</td>
            <td>${r.intact ? '<span class="green">Unchanged</span>' : '<b class="red">Changed</b>'}</td>
          </tr>`).join("")}</tbody>
      </table></div>`);

  const drop = root.querySelector("#drop");
  const input = root.querySelector("#file");
  async function upload(files) {
    if (!files.length) return;
    toast(`Adding ${plural(files.length, "file")}`);
    try {
      const res = await api.upload(files);
      api.clearCache();
      toast(`Added ${plural(res.uploaded.length, "file")}. The case now has ${plural(res.stats.contradictions, "contradiction")}.`);
      await refreshShell();
      renderVault(root, _params, refreshShell);
    } catch (e) { toast(`Files not added: ${e.message}`); }
  }
  input.addEventListener("change", () => upload(input.files));
  ["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", (e) => upload(e.dataTransfer.files));
  root.querySelector("#reverify").addEventListener("click", () => { renderVault(root, _params, refreshShell); toast("All records checked"); });
}
