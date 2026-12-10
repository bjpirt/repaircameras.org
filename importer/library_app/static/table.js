// Table page: every record, filtered and sorted in the browser. The filter
// lives in the URL, and each row links to its edit page carrying the same
// filter, so next/prev there walk this exact list (kept in sessionStorage).

"use strict";

let allRows = [];
let filter = readFilter(location.search);

async function init() {
  const [meta, rows] = await Promise.all([api("/api/meta"), api("/api/rows")]);
  allRows = rows;
  buildHeader(meta);
  document.getElementById("search").value = filter.q;
  document.getElementById("search").addEventListener("input", (e) => {
    filter.q = e.target.value;
    update();
  });
  render();
}

function dropdownOptions(meta, key) {
  const known = {
    State: meta.states,
    ProductType: meta.product_types,
    DocType: meta.doc_types.map(([slug]) => slug),
    Source: meta.sources,
  }[key];
  if (key === "DuplicateOf") return ["yes", ...DUP_LEVELS, "no"];
  if (!known) return undefined;
  // Values still in the library but no longer in the vocabulary (a retired
  // ProductType like "accessories") stay filterable until they're reclassified.
  const extra = [...new Set(allRows.map((r) => r[key]).filter((v) => v && !known.includes(v)))];
  return [...known, ...extra.sort()];
}

function buildHeader(meta) {
  const labels = document.getElementById("labels");
  const filters = document.getElementById("filters");
  for (const col of COLUMNS) {
    const th = document.createElement("th");
    th.dataset.col = col.key;
    th.addEventListener("click", () => {
      filter.dir = filter.sort === col.key && filter.dir === "asc" ? "desc" : "asc";
      filter.sort = col.key;
      update();
    });
    labels.appendChild(th);

    const cell = document.createElement("th");
    const options = dropdownOptions(meta, col.key);
    let input;
    if (options) {
      input = document.createElement("select");
      input.innerHTML = '<option value="">all</option>' +
        options.map((o) => `<option>${escapeHtml(o)}</option>`).join("");
    } else {
      input = document.createElement("input");
      input.type = "search";
      input.placeholder = "filter";
    }
    input.name = "f." + col.key;
    input.value = filter.columns[col.key] || "";
    input.addEventListener("input", () => {
      if (input.value) filter.columns[col.key] = input.value;
      else delete filter.columns[col.key];
      update();
    });
    cell.appendChild(input);
    filters.appendChild(cell);
  }
}

function update() {
  history.replaceState(null, "", location.pathname + filterQuery(filter));
  render();
}

function render() {
  for (const th of document.querySelectorAll("#labels th")) {
    const col = COLUMNS.find((c) => c.key === th.dataset.col);
    const arrow = filter.sort === col.key ? (filter.dir === "asc" ? " ▲" : " ▼") : "";
    th.innerHTML = escapeHtml(col.label) + `<span class="arrow">${arrow}</span>`;
  }
  const shown = applyFilter(allRows, filter);
  storeList(filter, shown.map((r) => r.FileID));
  const query = filterQuery(filter);
  const byId = new Map(allRows.map((r) => [r.FileID, r]));
  const dupLinks = (r) => ratedSuspects(r).map(([id, level]) =>
    `<a class="dup" href="${compareUrl(r.FileID, id, filter)}">` +
    `${escapeHtml(byId.get(id)?.RawPath || id)}</a>` +
    `<span class="level ${level}">${level}</span>`).join(" ");
  document.getElementById("rows").innerHTML = shown.map((r) => `
    <tr data-id="${escapeHtml(r.FileID)}">
      <td><a href="/edit/${encodeURIComponent(r.FileID)}${query}">${escapeHtml(r.RawPath)}</a></td>
      <td><span class="state">${escapeHtml(r.State)}</span></td>
      <td>${escapeHtml(r.ProductType)}</td>
      <td>${escapeHtml(r.DocType)}</td>
      <td>${escapeHtml(r.Source)}</td>
      <td>${escapeHtml(r.Manufacturer)}</td>
      <td>${escapeHtml(r.Model)}</td>
      <td>${escapeHtml(r.Pages)}</td>
      <td class="wrap">${escapeHtml(r.Title)}</td>
      <td>${escapeHtml(r.ArchiveId)}</td>
      <td class="wrap">${dupLinks(r)}</td>
    </tr>`).join("");
  document.getElementById("count").textContent =
    `${shown.length} of ${allRows.length} records`;
}

init().catch((e) => {
  document.getElementById("count").textContent = "Failed to load: " + e.message;
});
