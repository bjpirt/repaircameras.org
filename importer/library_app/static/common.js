// Shared by the table and edit pages: the filter (kept in the URL so it survives
// navigation), applying it to the records, and small helpers.
//
// URL shape:  ?q=nikon&f.State=guessed&f.Model=f3&sort=Model&dir=desc
//   q        matches any shown column (case-insensitive substring)
//   f.<Col>  exact match for the dropdown columns, yes/no for "has a value"
//            columns, substring for the rest
//   sort/dir which column orders the list

"use strict";

const COLUMNS = [
  { key: "File", label: "File", value: (r) => r.RawPath || "" },
  { key: "State", label: "State" },
  { key: "ProductType", label: "Product type" },
  { key: "DocType", label: "Doc type" },
  { key: "Source", label: "Source" },
  { key: "Manufacturer", label: "Make" },
  { key: "Model", label: "Model" },
  { key: "Pages", label: "Pages" },
  { key: "Title", label: "Title" },
  { key: "ArchiveId", label: "Archive id" },
  { key: "DuplicateOf", label: "Duplicate of?" },
];
// Columns filtered with a dropdown (exact match) rather than free text.
const EXACT_COLUMNS = ["State", "ProductType", "DocType", "Source"];
// Columns filtered by whether they have a value at all ("yes" / "no").
const PRESENCE_COLUMNS = ["DuplicateOf"];

// How sure a suspected duplicate is (duplicates.LEVELS), most certain first.
// The DuplicateOf filter takes one of these as well as yes / no.
const DUP_LEVELS = ["certain", "probable", "possible"];

// A row's suspects, most certain first: [[FileID, level], ...].
function ratedSuspects(row) {
  const levels = row.DuplicateLevels || {};
  return idList(row.DuplicateOf)
    .map((id) => [id, levels[id] || "possible"])
    .sort((a, b) => DUP_LEVELS.indexOf(a[1]) - DUP_LEVELS.indexOf(b[1]));
}

// The FileIDs in a DuplicateOf cell ("id1, id2").
function idList(value) {
  return (value || "").split(",").map((s) => s.trim()).filter(Boolean);
}

function compareUrl(a, b, filter) {
  return `/compare/${encodeURIComponent(a)}/${encodeURIComponent(b)}${filterQuery(filter)}`;
}

function basename(path) {
  return (path || "").split("/").pop();
}

function cellValue(row, col) {
  return col.value ? col.value(row) : row[col.key] || "";
}

function readFilter(search) {
  const params = new URLSearchParams(search);
  const columns = {};
  for (const [key, value] of params) {
    if (key.startsWith("f.") && value) columns[key.slice(2)] = value;
  }
  return {
    q: params.get("q") || "",
    columns,
    sort: params.get("sort") || "File",
    dir: params.get("dir") === "desc" ? "desc" : "asc",
  };
}

function filterQuery(filter) {
  const params = new URLSearchParams();
  if (filter.q) params.set("q", filter.q);
  for (const [col, value] of Object.entries(filter.columns)) {
    if (value) params.set("f." + col, value);
  }
  if (filter.sort && filter.sort !== "File") params.set("sort", filter.sort);
  if (filter.dir === "desc") params.set("dir", "desc");
  const s = params.toString();
  return s ? "?" + s : "";
}

function matches(row, filter) {
  for (const [key, wanted] of Object.entries(filter.columns)) {
    if (!wanted) continue;                 // "all" / an emptied box: no filter
    const col = COLUMNS.find((c) => c.key === key) || { key };
    const value = cellValue(row, col);
    if (PRESENCE_COLUMNS.includes(key)) {
      if (DUP_LEVELS.includes(wanted)) {
        if (!ratedSuspects(row).some(([, level]) => level === wanted)) return false;
      } else if ((wanted === "yes") !== (value !== "")) return false;
    } else if (EXACT_COLUMNS.includes(key)) {
      if (value !== wanted) return false;
    } else if (!value.toLowerCase().includes(wanted.toLowerCase())) {
      return false;
    }
  }
  if (filter.q) {
    const q = filter.q.toLowerCase();
    const hay = COLUMNS.map((c) => cellValue(row, c)).concat(row.Notes || "");
    if (!hay.some((v) => v.toLowerCase().includes(q))) return false;
  }
  return true;
}

function applyFilter(rows, filter) {
  const col = COLUMNS.find((c) => c.key === filter.sort) || COLUMNS[0];
  const sign = filter.dir === "desc" ? -1 : 1;
  return rows
    .filter((r) => matches(r, filter))
    .sort((a, b) => {
      const d = cellValue(a, col).localeCompare(cellValue(b, col), undefined,
                                                { numeric: true, sensitivity: "base" });
      return d !== 0 ? sign * d : a.FileID.localeCompare(b.FileID);
    });
}

// The FileIDs the table showed for a filter, in its order, kept for the tab's
// session so the edit page can step through them without fetching every record.
function listKey(filter) {
  return "list" + filterQuery(filter);
}

function storeList(filter, ids) {
  try {
    sessionStorage.setItem(listKey(filter), JSON.stringify(ids));
  } catch (e) {
    // Storage full or blocked: the edit page fetches the list instead.
  }
}

function storedList(filter) {
  try {
    const ids = JSON.parse(sessionStorage.getItem(listKey(filter)));
    return Array.isArray(ids) ? ids : null;
  } catch (e) {
    return null;
  }
}

async function api(path, body) {
  const options = body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || response.statusText);
  return data;
}

function escapeHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);
}
