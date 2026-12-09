// Compare page: two suspected duplicates side by side. Paging moves both PDFs
// together (with an offset for a scan that has an extra cover). "Keep this one"
// sets the other record to duplicate; "Not duplicates" stops the pair being
// suggested. Either way it moves on to the next suspected pair in the list the
// table was showing (its filter arrives in the URL).

"use strict";

const [aId, bId] = location.pathname.split("/").slice(-2).map(decodeURIComponent);
const filter = readFilter(location.search);
const INFO = [["File", (r) => r.RawPath], ["State", (r) => r.State],
              ["Pages", (r) => r.Pages], ["Doc type", (r) => r.DocType],
              ["Title", (r) => r.Title], ["Published", (r) => r.PublishedPath],
              ["Archive", (r) => r.ArchiveId], ["Notes", (r) => r.Notes]];
let view;

function showSide(key, side) {
  document.getElementById("info-" + key).innerHTML = INFO.map(([label, get]) =>
    `<dt>${label}</dt><dd>${escapeHtml(get(side.row)) || "—"}</dd>`).join("");
  document.getElementById("edit-" + key).href =
    `/edit/${encodeURIComponent(side.row.FileID)}${filterQuery(filter)}`;
}

// How sure this suggestion is, and why (duplicates.confidence).
function showConfidence() {
  const c = view.confidence;
  document.getElementById("confidence").innerHTML =
    `<span class="level ${escapeHtml(c.level)}">${escapeHtml(c.level)}</span> ` +
    escapeHtml(c.reason);
}

// What find_duplicates.py found, if it has looked at this pair.
function showRelation() {
  const rel = view.pages;
  const el = document.getElementById("relation");
  el.hidden = !rel;
  if (!rel) return;
  const runs = rel.runs.map((r) => `${r.from}–${r.to} = ${r.other_from}–${r.other_to}`);
  el.textContent = `Same scan, page by page: ${rel.verdict}, ${rel.matched} pages match ` +
    `(left ${rel.pages} pp, right ${rel.other_pages} pp). Pages ${runs.join(", ")}.`;
}

// Start at the first matching page, with the offset that lines the two up.
function firstPage() {
  const run = view.pages?.runs?.[0];
  if (!run) return 1;
  document.getElementById("offset").value = run.other_from - run.from;
  return run.from;
}

function show() {
  showSide("a", view.a);
  showSide("b", view.b);
  // Keeping one sets the *other* aside, which a record on the Internet Archive can't be.
  document.getElementById("keep-a").disabled = !view.b.can_set_aside;
  document.getElementById("keep-b").disabled = !view.a.can_set_aside;
  document.getElementById("distinct").disabled = !view.a.can_set_aside && !view.b.can_set_aside;
  for (const key of ["a", "b"]) {
    const other = key === "a" ? view.b : view.a;
    document.getElementById("keep-" + key).title = other.can_set_aside ? ""
      : "The other record is on the Internet Archive, so it can't be set aside";
  }
}

// -- paging both PDFs together --------------------------------------------------

function pageNumber(id) {
  return parseInt(document.getElementById(id).value, 10) || 0;
}

function setPage(page) {
  page = Math.max(1, page);
  document.getElementById("page").value = page;
  const right = Math.max(1, page + pageNumber("offset"));
  document.getElementById("pdf-a").src = `/pdf/${encodeURIComponent(aId)}#page=${page}`;
  document.getElementById("pdf-b").src = `/pdf/${encodeURIComponent(bId)}#page=${right}`;
}

// -- deciding and moving on ------------------------------------------------------

async function decide(decision) {
  let before;
  try {
    before = applyFilter(await api("/api/rows"), filter);
    view = await api(`/api/compare/${encodeURIComponent(aId)}/${encodeURIComponent(bId)}`,
                     { decision });
  } catch (e) {
    showError(e.message);
    return;
  }
  await moveOn(before);
}

// The next pair to decide: the most certain one left, taking records from here
// on in the list (this one included, as it may have more suspects); otherwise
// back to the table. Filtered to one level, only pairs at that level count.
async function moveOn(before) {
  const now = new Map((await api("/api/rows")).map((r) => [r.FileID, r]));
  const start = Math.max(0, before.findIndex((r) => r.FileID === aId));
  const order = before.slice(start).concat(before.slice(0, start));
  const wanted = filter.columns.DuplicateOf;
  const levels = DUP_LEVELS.includes(wanted) ? [wanted] : DUP_LEVELS;
  for (const level of levels) {
    for (const r of order) {
      const current = now.get(r.FileID);
      const pair = current && ratedSuspects(current).find(([, l]) => l === level);
      if (pair) {
        location.href = compareUrl(r.FileID, pair[0], filter);
        return;
      }
    }
  }
  location.href = "/" + filterQuery(filter);
}

function showError(text) {
  document.getElementById("messages").innerHTML = `<div class="error">${escapeHtml(text)}</div>`;
}

// -- wiring ----------------------------------------------------------------------

function bindControls() {
  document.getElementById("back").href = "/" + filterQuery(filter);
  document.getElementById("keep-a").addEventListener("click", () => decide("keep-a"));
  document.getElementById("keep-b").addEventListener("click", () => decide("keep-b"));
  document.getElementById("distinct").addEventListener("click", () => decide("distinct"));
  document.getElementById("page-prev").addEventListener("click", () => setPage(pageNumber("page") - 1));
  document.getElementById("page-next").addEventListener("click", () => setPage(pageNumber("page") + 1));
  document.getElementById("page").addEventListener("change", () => setPage(pageNumber("page")));
  document.getElementById("offset").addEventListener("change", () => setPage(pageNumber("page")));
  document.addEventListener("keydown", (e) => {
    if (e.target.tagName === "INPUT") return;
    if (e.key === "ArrowLeft") setPage(pageNumber("page") - 1);
    else if (e.key === "ArrowRight") setPage(pageNumber("page") + 1);
  });
}

async function init() {
  view = await api(`/api/compare/${encodeURIComponent(aId)}/${encodeURIComponent(bId)}`);
  bindControls();
  show();
  showConfidence();
  showRelation();
  setPage(firstPage());
  document.body.dataset.ready = "1";      // for tests: everything has loaded
}

init().catch((e) => showError("Failed to load: " + e.message));
