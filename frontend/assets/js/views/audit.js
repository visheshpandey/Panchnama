// Activity log: every question, upload and export, SHA-256 hash-chained.
import { api } from "../api.js";
import { esc, mount, plural, toast } from "../ui.js";

const ACTIONS = { ASK: "Question asked", VERIFY_INTEGRITY: "Records checked", UPLOAD: "Files added", EXPORT_BRIEF: "Brief created" };
const actionName = (a) => ACTIONS[a] || a[0] + a.slice(1).toLowerCase().replace(/_/g, " ");

function detail(d) {
  return Object.entries(d || {}).map(([k, v]) => `<span class="muted">${esc(k.replace(/_/g, " "))}</span> ${esc(Array.isArray(v) ? v.join(", ") : typeof v === "string" && v.length > 60 && !v.includes(" ") ? v.slice(0, 16) + "…" : v)}`).join("<br/>");
}

export async function renderAudit(root) {
  const { entries, verify } = await api.audit();
  mount(root, `
    <div class="page-head"><div><h1>Activity log</h1>
    <p>Every entry carries the fingerprint of the one before it, so changing or deleting a past entry shows up here.</p></div>
    <button class="btn" id="re">Check again</button></div>
    <p class="verdict ${verify.valid ? "green" : "red"}">${verify.valid ? "No entries have been altered" : `The log was altered at entry ${verify.broken_at}`}</p>
    <p class="muted">${plural(verify.entries, "entry", "entries")} checked</p>
    ${entries.length ? `<div class="scroll"><table class="tbl">
      <thead><tr><th>No.</th><th>Time</th><th>Action</th><th>Details</th><th>Fingerprint</th></tr></thead>
      <tbody>${entries.map((e) => `<tr>
        <td class="num">${e.seq}</td><td class="num">${esc((e.ts || "").replace("T", " ").slice(0, 19))}</td>
        <td>${esc(actionName(e.action || "Unknown"))}</td><td>${detail(e.detail)}</td>
        <td class="hash" title="Previous: ${esc(e.prev_hash)}">${esc((e.hash || "").slice(0, 12))}</td></tr>`).join("")}</tbody>
    </table></div>` : '<p class="empty">Nothing logged yet. Questions, uploads and briefs are recorded here.</p>'}`);
  root.querySelector("#re").addEventListener("click", async () => { await renderAudit(root); toast("Log checked"); });
}
