// Edit page: one record's PDF beside its fields. Prev/next walk the list the
// table page was showing (its filter arrives in the URL, its FileIDs in
// sessionStorage; opened any other way, the page fetches the records and filters
// them itself). Confirming, or marking
// a record later/out-of-scope/error/duplicate/multifile, saves and moves on to the next record still
// in that list — so with "State = guessed" filtered, the list empties as you go.

"use strict";

const fileId = decodeURIComponent(location.pathname.split("/").pop());
const filter = readFilter(location.search);
let meta, view, list = [], dirty = false, previewTimer = null;
// Reopened but not yet saved: the form is unlocked in the page only. Saving sends
// the edits with the "correct" action; nothing reaches the server before that.
let correcting = false;
// The Title, Description and Filename fields show the current value. Until you
// type in one it isn't an override: it follows the generated value, and saving
// leaves its override as it was. `generated` is each value without any override
// (from the preview). The filename is generated from the title.
const SHOWN = { TitleOverride: "Title", DescriptionOverride: "Description",
                NewFilename: "Filename" };
let touched = new Set(), generated = {};

// -- the form ------------------------------------------------------------------

function fieldDefinitions() {
  return [
    { key: "DocType", label: "Doc type",
      options: meta.doc_types.map(([slug, display]) => [slug, `${display} (${slug})`]) },
    { key: "Series", label: "Series",
      options: meta.series.map(([slug, display]) => [slug, `${display} (${slug})`]),
      onlyFor: meta.series_doc_types },
    { key: "Source", label: "Source", options: meta.sources },
    { key: "IssueDate", label: "Issue date", placeholder: "1975-0910",
      onlyFor: meta.issue_doc_types },
    { key: "Lesson", label: "Lesson", placeholder: "13, or 16-17",
      onlyFor: meta.lesson_doc_types },
    { key: "LessonPart", label: "Lesson part", placeholder: "Study Procedures",
      onlyFor: meta.lesson_doc_types },
    { key: "LessonTitle", label: "Lesson title", placeholder: "35mm Disassembly Technique",
      onlyFor: meta.lesson_doc_types },
    { key: "Products", label: "Products it covers (the main one first: it names the document)",
      placeholder: "nikon/f2, (Nikon, F2AS, film-cameras)" },
    { key: "RelatedProducts", label: "Related products (useful for, not covered)",
      placeholder: "e.g. a motor drive's bodies: nikon/f2" },
    { key: "TitleOverride", label: "Title (edit to override the generated one)",
      placeholder: "blank = generated from the fields above" },
    { key: "AuthorOverride", label: "Author (overrides the generated one)",
      placeholder: "blank = manufacturer / journal" },
    { key: "DescriptionOverride", label: "Description (edit to override the generated one)",
      placeholder: "blank = generated from the fields above", textarea: true },
    { key: "NewFilename", label: "Filename (from the title; edit to override it)" },
    { key: "Notes", label: "Notes", textarea: true },
    // uploaded/archived/processed/corrected are set by process or a correction,
    // never picked by hand (the current one stays listed so the form shows it).
    { key: "State", label: "State", noBlank: true,
      options: meta.states.filter((s) => !meta.pipeline_states.includes(s) || s === view.row.State) },
  ];
}

function selectHtml(def, value) {
  const options = def.options.map((o) => (Array.isArray(o) ? o : [o, o]));
  if (value && !options.some(([v]) => v === value)) options.push([value, `${value} (not in list)`]);
  const blank = def.noBlank ? "" : '<option value=""></option>';
  return `<select name="${def.key}" id="f-${def.key}">${blank}` + options.map(([v, label]) =>
    `<option value="${escapeHtml(v)}"${v === value ? " selected" : ""}>${escapeHtml(label)}</option>`
  ).join("") + "</select>";
}

function buildForm(row) {
  const html = fieldDefinitions().map((def) => {
    const value = row[def.key] || "";
    let control;
    if (def.options) control = selectHtml(def, value);
    else if (def.textarea) control = `<textarea name="${def.key}" id="f-${def.key}" rows="3">${escapeHtml(value)}</textarea>`;
    else control = `<input name="${def.key}" id="f-${def.key}" value="${escapeHtml(value)}"` +
      (def.list ? ` list="${def.list}"` : "") +
      (def.placeholder ? ` placeholder="${escapeHtml(def.placeholder)}"` : "") + ">";
    return `<label for="f-${def.key}">${escapeHtml(def.label)}</label>${control}`;
  }).join("");
  form_only = fieldDefinitions().filter((d) => d.onlyFor);
  const makes = meta.makes.map((m) => `<option value="${escapeHtml(m)}">`).join("");
  const form = document.getElementById("form");
  form.innerHTML = html + `<datalist id="makes">${makes}</datalist>`;
  showTypeFields();
  form.addEventListener("input", (e) => {
    dirty = true;
    if (e.target.name === "DocType") showTypeFields();
    if (e.target.name in SHOWN) touched.add(e.target.name);
    schedulePreview();
  });
  form.addEventListener("submit", (e) => e.preventDefault());
  buildAddProduct();
}

// -- adding a product while reviewing ------------------------------------------

let addSpecs;                 // the panel's styles, film… (specs.js)

function buildAddProduct() {
  const types = meta.product_types.map((t) => `<option value="${escapeHtml(t)}">${escapeHtml(t)}</option>`).join("");
  document.getElementById("add-product").innerHTML = `
    <summary>Add a product</summary>
    <div class="add-product-fields">
      <input id="ap-make" list="makes" placeholder="Make">
      <input id="ap-model" placeholder="Model">
      <select id="ap-type">${types}</select>
      <input id="ap-aliases" placeholder="Other names, comma-separated">
      <div id="ap-specs" class="spec-fields"></div>
      <button type="button" id="ap-covered">Add to Products</button>
      <button type="button" id="ap-related">Add to Related</button>
    </div>`;
  // Start from the row's make, and the type its filename suggests
  document.getElementById("ap-make").value = view.product.Manufacturer || "";
  document.getElementById("ap-type").value = view.product.ProductType || view.identified_type || "film-cameras";
  addSpecs = specEditor(document.getElementById("ap-specs"), meta.product_specs);
  const type = document.getElementById("ap-type");
  addSpecs.show(type.value);
  type.addEventListener("change", () => addSpecs.show(type.value, addSpecs.values()));
  document.getElementById("ap-covered").addEventListener("click", () => addProduct("Products"));
  document.getElementById("ap-related").addEventListener("click", () => addProduct("RelatedProducts"));
}

// Make the product now (or find the one the name means) and list it.
async function addProduct(column) {
  const specs = addSpecs.values();
  try {
    const result = await api("/api/products", {
      make: document.getElementById("ap-make").value,
      model: document.getElementById("ap-model").value,
      productType: document.getElementById("ap-type").value,
      aliases: document.getElementById("ap-aliases").value,
      specs,
    });
    const field = document.getElementById(`f-${column}`);
    const ids = field.value.split(",").map((v) => v.trim()).filter(Boolean);
    if (!ids.includes(result.id)) ids.push(result.id);
    field.value = ids.join(", ");
    dirty = true;
    document.getElementById("ap-model").value = "";
    document.getElementById("ap-aliases").value = "";
    addSpecs.show(document.getElementById("ap-type").value);
    await refreshPreview();
    showMessages(result.made.length ? result.made.map((p) => `made ${p}`)
      : [`${result.id} already has a record, so it was listed as it is`]);
  } catch (e) {
    showMessages([], { kind: "error", text: e.message });
  }
}

// Reclassify a product (every row it heads follows).
async function retypeProduct(id, productType) {
  const lost = lostSpecs(meta.product_specs, productType, shownProduct(id));
  if (!confirm(`Make ${id} a ${productType} product? Every document it heads moves with it.` +
      (lost.length ? ` It will lose what that type doesn't have: ${lost.join(", ")}.` : ""))) {
    schedulePreview();
    return;
  }
  try {
    await api("/api/product-type", { id, productType });
    await refreshPreview();
  } catch (e) {
    showMessages([], { kind: "error", text: e.message });
  }
}

// Change a product's styles, film, mounts, focal length and aperture, in a dialog.
let shownProducts = {};       // the lists last previewed
function shownProduct(id) {
  return Object.values(shownProducts).flat().find((p) => p.id === id);
}

let dialogSpecs, dialogId;
function editSpecs(id) {
  const product = shownProduct(id);
  dialogId = id;
  dialogSpecs = specEditor(document.getElementById("specs-fields"), meta.product_specs);
  dialogSpecs.show(product.productType, product.specs);
  document.getElementById("specs-title").textContent = `${id} (${product.productType})`;
  document.getElementById("specs-notes").innerHTML = checkedNotes(product.checked)
    .map((line) => `<p>${escapeHtml(line)}</p>`).join("");
  document.getElementById("specs-error").textContent = "";
  document.getElementById("specs-dialog").showModal();
}

async function saveSpecs() {
  try {
    await api("/api/product-specs", { id: dialogId, specs: dialogSpecs.values() });
  } catch (e) {
    document.getElementById("specs-error").textContent = "Not saved: " + e.message;
    return;
  }
  document.getElementById("specs-dialog").close();
  await refreshPreview();
}

// Fields that only mean something for one kind of document (a journal issue's
// date, a course lesson's number…) show only for that DocType — or when they
// already hold a value, so a changed DocType never hides something to clear.
let form_only = [];
function showTypeFields() {
  const docType = document.getElementById("f-DocType").value;
  for (const def of form_only) {
    const input = document.getElementById(`f-${def.key}`);
    const show = def.onlyFor.includes(docType) || input.value.trim() !== "";
    input.hidden = !show;
    document.querySelector(`label[for="f-${def.key}"]`).hidden = !show;
  }
}

function formValues() {
  const values = {};
  for (const el of document.getElementById("form").elements) {
    if (el.name) values[el.name] = el.value;
  }
  for (const key in SHOWN) values[key] = overrideValue(key, values[key]);
  return values;
}

// What to save as an override: unchanged unless you edited the field, and no
// override at all if you edited it back to the value it would have anyway.
function overrideValue(key, shown) {
  const saved = view.row[key] || "";
  if (!touched.has(key)) return saved;
  const typed = shown.trim();
  const plain = generated[SHOWN[key]];
  if (plain !== undefined && comparable(key, typed) === comparable(key, plain)) return "";
  return typed;
}

// A filename is stored lowercase with ".pdf", so "Nikon-F3.pdf" typed over the
// generated nikon-f3 isn't a change.
function comparable(key, value) {
  const v = value.trim();
  return key === "NewFilename" ? v.toLowerCase().replace(/\.pdf$/, "") : v;
}

// A shown column's current value; the filename is the last part of OutputPath.
function currentValue(values, col) {
  if (col === "Filename") return (values.OutputPath || "").split("/").pop().replace(/\.pdf$/i, "");
  return values[col] || "";
}

// Fill the shown fields: an override as saved, else the current value.
function showCurrent(values) {
  for (const [key, col] of Object.entries(SHOWN)) {
    if (touched.has(key)) continue;
    document.getElementById(`f-${key}`).value = view.row[key] || currentValue(values, col);
  }
}

// -- showing the record --------------------------------------------------------

function showRecord() {
  const row = view.row;
  document.title = basename(row.RawPath);
  document.getElementById("filename").textContent = row.RawPath;
  document.getElementById("state").textContent = row.State;
  const archiveLink = document.getElementById("archive-link");
  archiveLink.hidden = !view.archive_url;
  archiveLink.href = view.archive_url || "#";
  document.getElementById("pdf").src = `/pdf/${encodeURIComponent(fileId)}`;

  const banner = document.getElementById("banner");
  banner.hidden = !view.claude_note;
  document.getElementById("banner-text").textContent = "Claude: " + view.claude_note;
  document.getElementById("banner-mark-error").hidden = !/suggests error/i.test(view.claude_note);
  document.getElementById("banner-mark-out-of-scope").hidden =
    !/suggests out-of-scope/i.test(view.claude_note);

  // The State options depend on the record's state (see fieldDefinitions).
  const stateDef = fieldDefinitions().find((d) => d.key === "State");
  document.getElementById("f-State").outerHTML = selectHtml(stateDef, row.State);

  touched = new Set();
  showCurrent(row);

  const locked = view.read_only && !correcting;
  document.getElementById("readonly").hidden = !locked || view.withdrawn;
  document.getElementById("withdrawn").hidden = !view.withdrawn;
  document.getElementById("reopen").hidden = !view.correctable;
  document.getElementById("withdraw").hidden = !view.withdrawable;
  document.getElementById("readonly-state").textContent = row.State;
  document.getElementById("correcting").hidden = !correcting;
  document.getElementById("corrected").hidden = !view.returns_to || correcting;
  document.getElementById("returns-to").textContent = view.returns_to;
  for (const el of document.querySelectorAll("#form [name], .actions button, #banner button")) {
    el.disabled = locked;
  }
  document.getElementById("withdraw").disabled = false;
  document.getElementById("restore").disabled = false;
  // A record on the Internet Archive can only be saved as a correction: its State
  // is the server's to set, and it can't be confirmed or set aside.
  if (correcting || view.returns_to) {
    for (const el of document.querySelectorAll(".actions button, #banner button, #f-State")) {
      el.disabled = el.dataset.action !== "save";
    }
  }
  document.getElementById("frozen").hidden = view.derives;
  showDuplicates();
  showPublished();
}

// Records already on the Archive for the same camera, each a page-1 thumbnail
// that opens the compare page: this record on the left, the published one right.
function showPublished() {
  const published = view.published || [];
  document.getElementById("published-none").hidden = published.length > 0;
  document.getElementById("published-list").innerHTML = published.map((p) => `
    <a class="thumb" href="${compareUrl(fileId, p.FileID, filter)}"
       title="Compare with ${escapeHtml(p.RawPath)}">
      <img src="/thumb/${encodeURIComponent(p.FileID)}" alt="" loading="lazy"
           onerror="this.replaceWith(Object.assign(document.createElement('div'),
             {className: 'nothumb', textContent: 'no preview'}))">
      <span class="caption">${escapeHtml(p.Title || basename(p.RawPath))}</span>
      <span class="muted">${escapeHtml(p.DocType)} · ${escapeHtml(p.Pages)} pp · ${escapeHtml(p.State)}</span>
    </a>`).join("");
}

function showDuplicates() {
  const dups = view.duplicates || [];
  document.getElementById("dups").hidden = dups.length === 0;
  document.getElementById("dup-list").innerHTML = dups.map((d) => `
    <li><a href="${compareUrl(fileId, d.FileID, filter)}">Compare</a>
      ${escapeHtml(d.RawPath)}
      <span class="level ${escapeHtml(d.level)}" title="${escapeHtml(d.reason)}">${escapeHtml(d.level)}</span>
      <span class="muted">· ${escapeHtml(d.Pages)} pp · ${escapeHtml(d.State)}
      ${d.Title ? "· " + escapeHtml(d.Title) : ""}</span></li>`).join("");
}

function showNav() {
  const i = list.indexOf(fileId);
  document.getElementById("position").textContent = i >= 0 ? `${i + 1} of ${list.length}` : "not in list";
  document.getElementById("remaining").textContent = String(list.length);
  document.getElementById("prev").disabled = i <= 0;
  document.getElementById("next").disabled = i < 0 || i >= list.length - 1;
  document.getElementById("back").href = "/" + filterQuery(filter);
}

function showPreview(result) {
  shownProducts = result.products || {};
  if (result.generated) generated = result.generated;
  showCurrent(result.derived);
  document.getElementById("preview").innerHTML = productHtml(result.product, result.library) +
    meta.derived.map((col) =>
      `<dt>${escapeHtml(col)}</dt><dd data-col="${col}">${escapeHtml(result.derived[col]) || "—"}</dd>`
    ).join("") + (result.products ? productsHtml(result.products) : "");
  for (const select of document.querySelectorAll("#preview select.retype")) {
    select.addEventListener("change", () => retypeProduct(select.dataset.id, select.value));
  }
  for (const button of document.querySelectorAll("#preview button.edit-specs")) {
    button.addEventListener("click", () => editSpecs(button.dataset.id));
  }
  showMessages(result.warnings);
}

// What the document is about: its main product's make, model and type, which
// the title, folder and Internet Archive fields are built from. With no product
// (and not an issue or lesson), confirming makes it a Library document.
function productHtml(product, library) {
  if (!product) return "";
  const text = [product.Manufacturer, product.Model].filter(Boolean).join(" ");
  const shown = text ? `${text}${product.ProductType ? ` (${product.ProductType})` : ""}`
    : library ? "No product: the Library (give it a title and description)" : "—";
  return `<dt>About</dt><dd data-col="product">${escapeHtml(shown)}</dd>`;
}

// The products the row lists: a known product's type can be changed here,
// which reclassifies it, and so can its specs, when its type has any.
function productsHtml(lists) {
  const types = meta.product_types;
  return [["Products", "Products"], ["RelatedProducts", "Related"]].map(([col, label]) => {
    const items = (lists[col] || []).map((p) => {
      if (p.known) {
        const options = types.map((t) =>
          `<option${t === p.productType ? " selected" : ""}>${escapeHtml(t)}</option>`).join("");
        return `<div>${escapeHtml(p.id)} <select class="retype" data-id="${escapeHtml(p.id)}"` +
          ` title="Change this product's type">${options}</select>${specsHtml(p)}</div>`;
      }
      const note = p.new ? " (new: made when you confirm)" : " (no record)";
      return `<div>${escapeHtml(p.id)}<span class="muted">${escapeHtml(note)}</span></div>`;
    });
    return `<dt>${label}</dt><dd data-col="${col}">${items.join("") || "—"}</dd>`;
  }).join("");
}

function specsHtml(p) {
  if (!p.specs || !hasSpecs(meta.product_specs, p.productType)) return "";
  return ` <span class="muted">${escapeHtml(p.summary || "no style, film or mount yet")}</span>` +
    ` <button type="button" class="edit-specs" data-id="${escapeHtml(p.id)}">Edit</button>`;
}

function showMessages(warnings, extra) {
  const parts = (warnings || []).map((w) => `<div class="warning">${escapeHtml(w)}</div>`);
  if (extra) parts.unshift(`<div class="${extra.kind}">${escapeHtml(extra.text)}</div>`);
  document.getElementById("messages").innerHTML = parts.join("");
}

function schedulePreview() {
  clearTimeout(previewTimer);
  previewTimer = setTimeout(refreshPreview, 250);
}

async function refreshPreview() {
  if (view.read_only && !correcting) {
    showPreview({ derived: view.row, product: view.product, library: view.library, warnings: [] });
    return;
  }
  try {
    showPreview(await api(`/api/preview/${encodeURIComponent(fileId)}`, { fields: formValues() }));
  } catch (e) {
    showMessages([], { kind: "error", text: e.message });
  }
}

// -- saving and moving on ------------------------------------------------------

// The list's FileIDs: the table's, or worked out here when there isn't one.
async function loadList() {
  list = storedList(filter);
  if (!list) {
    list = applyFilter(await api("/api/rows"), filter).map((r) => r.FileID);
    storeList(filter, list);
  }
}

// After a save: this record leaves the list if it no longer matches the filter.
// Other records are only re-checked when the table is next loaded.
function updateList() {
  if (view.table_row && !matches(view.table_row, filter) && list.includes(fileId)) {
    list = list.filter((id) => id !== fileId);
    storeList(filter, list);
  }
}

function go(id) {
  location.href = `/edit/${encodeURIComponent(id)}${filterQuery(filter)}`;
}

function goTable() {
  location.href = "/" + filterQuery(filter);
}

function step(offset) {
  if (dirty && !confirm("Discard unsaved changes?")) return;
  const i = list.indexOf(fileId);
  const target = list[i + offset];
  if (i >= 0 && target) go(target);
}

async function save(action) {
  if (view.read_only && !correcting) return;
  if (correcting) action = action === "save" ? "correct" : action;
  let result;
  try {
    result = await api(`/api/row/${encodeURIComponent(fileId)}`, { fields: formValues(), action });
  } catch (e) {
    showMessages([], { kind: "error", text: "Not saved: " + e.message });
    return;
  }
  dirty = false;
  if (action === "save" || action === "correct") {
    correcting = false;
    view = result;
    showRecord();
    updateList();
    showNav();
    await refreshPreview();
    showMessages(result.warnings, { kind: "saved", text: "Saved." });
    return;
  }
  view = result;
  moveOn();
}

// Withdraw keeps a processed record on the Archive but off the site; the reason
// (which copy replaced it) goes in Notes. Restore puts it back.
async function withdrawOrRestore(action) {
  const fields = {};
  if (action === "withdraw") {
    const why = prompt("Withdraw: which copy replaces it, and why?");
    if (!why || !why.trim()) return;
    const notes = view.row.Notes ? `${view.row.Notes} | ` : "";
    fields.Notes = `${notes}withdrawn: ${why.trim()}`;
  }
  try {
    view = await api(`/api/row/${encodeURIComponent(fileId)}`, { fields, action });
  } catch (e) {
    showMessages([], { kind: "error", text: "Not saved: " + e.message });
    return;
  }
  showRecord();
  updateList();
  showNav();
  await refreshPreview();
  showMessages([], { kind: "saved", text: action === "withdraw" ? "Withdrawn." : "Restored." });
}

// Reopen only unlocks the form; the record changes when (if) you save.
async function reopen() {
  correcting = true;
  showRecord();
  await refreshPreview();
  showMessages([]);
}

function cancelCorrection() {
  correcting = false;
  dirty = false;
  for (const el of document.getElementById("form").elements) {
    if (el.name) el.value = view.row[el.name] || "";
  }
  showTypeFields();
  showRecord();
  refreshPreview();
}

// After confirm/error/…: the next record after this one in the list, or the
// first at the end. With nothing left, back to the (now shorter) table.
function moveOn() {
  const after = list.slice(list.indexOf(fileId) + 1);
  updateList();
  const next = after.find((id) => list.includes(id) && id !== fileId)
    || list.find((id) => id !== fileId);
  if (next) go(next);
  else goTable();
}

// -- wiring --------------------------------------------------------------------

function bindControls() {
  for (const button of document.querySelectorAll(".actions button")) {
    button.addEventListener("click", () => save(button.dataset.action));
  }
  document.getElementById("banner-mark-error").addEventListener("click", () => save("error"));
  document.getElementById("banner-mark-out-of-scope").addEventListener("click", () => save("out-of-scope"));
  document.getElementById("reopen").addEventListener("click", reopen);
  document.getElementById("withdraw").addEventListener("click", () => withdrawOrRestore("withdraw"));
  document.getElementById("restore").addEventListener("click", () => withdrawOrRestore("restore"));
  document.getElementById("cancel-correction").addEventListener("click", cancelCorrection);
  document.getElementById("prev").addEventListener("click", () => step(-1));
  document.getElementById("next").addEventListener("click", () => step(1));
  document.getElementById("specs-save").addEventListener("click", saveSpecs);
  const dialog = document.getElementById("specs-dialog");
  document.getElementById("specs-cancel").addEventListener("click", () => dialog.close());
  // The page's shortcuts would save the record behind the dialog
  dialog.addEventListener("keydown", (e) => {
    e.stopPropagation();
    if ((e.ctrlKey || e.metaKey) && (e.key === "Enter" || e.key.toLowerCase() === "s")) {
      e.preventDefault();
      saveSpecs();
    }
  });
  document.addEventListener("keydown", (e) => {
    const mod = e.ctrlKey || e.metaKey;
    if (mod && e.key === "Enter") { e.preventDefault(); save("confirm"); }
    else if (mod && e.key.toLowerCase() === "s") { e.preventDefault(); save("save"); }
    else if (e.altKey && e.key === "ArrowDown") { e.preventDefault(); step(1); }
    else if (e.altKey && e.key === "ArrowUp") { e.preventDefault(); step(-1); }
  });
}

async function init() {
  [meta, view] = await Promise.all([
    api("/api/meta"), api(`/api/row/${encodeURIComponent(fileId)}`),
  ]);
  buildForm(view.row);
  showRecord();
  bindControls();
  await loadList();
  showNav();
  await refreshPreview();
  document.body.dataset.ready = "1";      // for tests: everything has loaded
}

init().catch((e) => showMessages([], { kind: "error", text: "Failed to load: " + e.message }));
