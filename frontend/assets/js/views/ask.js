// Ask: a question, a cited answer, and the source record open beside it.
import { api } from "../api.js";
import { store } from "../store.js";
import { esc, flagTitle, highlight, mount, openDoc, opens, paneDocks, plural, recordText, toast, where } from "../ui.js";

export async function renderAsk(root, params) {
  const [{ meta, stats }, flags] = await Promise.all([api.case(), api.contradictions()]);
  mount(root, `
    <h1><label for="ask-input">What do you want to know about this case?</label></h1>
    <form class="ask-box" id="ask-form" autocomplete="off">
      <input type="text" id="ask-input" name="question" placeholder="Ask about a person, place, time or item" />
      <button class="btn primary" type="submit">Ask</button>
    </form>
    ${stats.llm_enabled ? '<label class="toggle"><input type="checkbox" id="use-llm" checked /> Let the AI model word the answer</label>' : ""}
    <div id="thread" aria-live="polite"></div>
    <div class="start">
      <section><h2 class="sub">Questions to start with</h2>
        <ul id="suggest">${meta.suggested_questions.map((q) => `<li><button class="linkish" data-q="${esc(q)}">${esc(q)}</button></li>`).join("")}</ul></section>
      <section><h2 class="sub">Where the records disagree</h2>
        <ul>${flags.slice(0, 6).map((f) => `<li><a href="#/contradictions?focus=${f.id}">${esc(flagTitle(f.title))}</a></li>`).join("")}
        ${flags.length > 6 ? `<li><a href="#/contradictions">All ${flags.length} contradictions</a></li>` : ""}</ul></section>
    </div>`);
  const input = root.querySelector("#ask-input");
  root.querySelector("#ask-form").addEventListener("submit", (e) => { e.preventDefault(); ask(input.value); });
  root.querySelector("#suggest").addEventListener("click", (e) => {
    const b = e.target.closest("[data-q]");
    if (b) ask(b.dataset.q);
  });
  const thread = root.querySelector("#thread");
  store.history.forEach((r) => thread.append(card(r)));
  // #/ask?q=... comes from the overview and search. Going back to it must not ask (and log) it twice.
  const q = params.get("q")?.trim();
  if (!q) { input.focus({ preventScroll: true }); return; }
  const before = store.history.findIndex((r) => r.question === q);
  if (before < 0) { ask(q); return; }
  store.history.unshift(...store.history.splice(before, 1));
  thread.prepend(thread.children[before]);
  input.value = q;
}

async function ask(q) {
  q = (q || "").trim();
  if (q.length < 2) return;
  document.getElementById("ask-input").value = q;
  const thread = document.getElementById("thread");
  const ph = document.createElement("article");
  ph.className = "qa";
  ph.innerHTML = `<h2>${esc(q)}</h2><p class="answer muted">Searching the records…</p>`;
  thread.prepend(ph);
  window.scrollTo({ top: 0 });
  try {
    const r = await api.ask(q, document.getElementById("use-llm")?.checked ?? true);
    store.history.unshift(r);
    ph.replaceWith(card(r));
    const top = r.evidence?.[0];
    if (top && r.status === "answered" && paneDocks() && thread.isConnected) openDoc(top.doc_id, top.line, top.end_line);
  } catch (e) {
    ph.querySelector("p").textContent = `No answer: ${e.message}. Check that the server is running, then ask again.`;
  }
}

function answerHTML(text) {
  const cite = (s) => esc(recordText(s)).replace(/\[(E\d+)\]/g, (_, ref) => `<button class="cite" data-ref="${ref}" aria-label="Open source ${ref}">${ref}</button>`);
  // The first cited sentence is the answer; the rest supports it.
  const parts = text.match(/[^\]]+?\[E\d+\](?:\s*\[E\d+\])*/g) || [text];
  const rest = parts.slice(1).map((p) => cite(p.trim())).join(" ");
  return `<p class="answer">${cite(parts[0].trim())}</p>${rest ? `<p class="answer-more">${rest}</p>` : ""}`;
}

function card(r) {
  const el = document.createElement("article");
  el.className = "qa";
  const ok = r.status === "answered";
  const terms = [...(r.matched_terms || []), ...(r.question.match(/\b[A-Z][a-z]{2,}\b|\b\d{1,2}:\d{2}\b/g) || [])]
    .filter((t) => !/^(Who|What|When|Where|Why|How|Was|Were|Did|Which|Is|Are)$/.test(t));
  const list = (ts) => ts.map(esc).join(", ");
  // Several record pairs can raise the same point; say it once.
  const conflicts = [...new Map((r.conflicts || []).map((c) => [c.title + c.explanation, c])).values()], evidence = r.evidence || [];
  const pinLabel = (on) => (on ? "Remove from brief" : "Add to brief");

  el.innerHTML = `
    <h2>${esc(r.question)}</h2>
    ${ok ? answerHTML(r.answer) : `<p class="abstain">The records don’t answer this.</p><p>${esc(r.reason)}</p>`}
    <div class="trust">
      ${ok ? `<p><span class="level">${esc(r.confidence_label)} confidence</span>, ${r.confidence} of 100, from ${plural((r.corroborating_docs || []).length, "independent record")}.</p>` : ""}
      <p class="muted">${[r.matched_terms?.length && `Found in the records: ${list(r.matched_terms)}.`, ok && r.missing_terms?.length && `Not found: ${list(r.missing_terms)}.`].filter(Boolean).join(" ")}</p>
    </div>
    ${conflicts.length ? `<section class="conflict"><h3>The records disagree on part of this</h3>
      <ul>${conflicts.map((c) => `<li><a href="#/contradictions?focus=${c.id}">${esc(flagTitle(c.title))}</a>. ${esc(c.explanation)}</li>`).join("")}</ul></section>` : ""}
    <section class="evidence"><h3 class="sub">${ok ? "Quoted from" : "Closest records, for context only"}</h3>
      ${evidence.map((e) => `<div class="ev" data-ev="${e.ref}" ${opens(e)}><span class="ev-ref">${e.ref}</span>
        <div><p class="quote">${highlight(recordText(e.sentence), terms)}</p>${where(e)}</div></div>`).join("") || '<p class="muted">No related records.</p>'}
    </section>
    <div class="qa-foot">
      <button class="btn" data-pin>${pinLabel(store.isPinned(r.question))}</button>
      ${(r.follow_ups || []).map((f) => `<button class="linkish" data-follow="${esc(f)}">${esc(f)}</button>`).join("")}
      <span class="muted">Log entry ${r.audit_seq}, ${r.latency_ms} ms</span>
    </div>`;

  el.querySelector("[data-pin]").addEventListener("click", (e) => {
    const added = store.togglePin(r);
    e.currentTarget.textContent = pinLabel(added);
    toast(added ? "Added to brief" : "Removed from brief");
  });
  el.querySelectorAll("[data-follow]").forEach((b) => b.addEventListener("click", () => ask(b.dataset.follow)));
  el.querySelectorAll(".cite").forEach((b) => b.addEventListener("click", () => el.querySelector(`[data-ev="${b.dataset.ref}"]`)?.click()));
  return el;
}
