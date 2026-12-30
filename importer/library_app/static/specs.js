// A product's styles, film, lens mounts, focal length and aperture, as fields.
// The edit page shows them for a product being added and for one it lists.
// `vocabulary` is /api/meta's product_specs: what each product type can have
// ({styles: [[slug, label]…], film, mounts, lens}).

"use strict";

const SPEC_LISTS = [["styles", "style"], ["film", "film"], ["mounts", "lens mount"]];

function hasSpecs(vocabulary, type) {
  const can = vocabulary[type];
  return Boolean(can) && (can.lens || SPEC_LISTS.some(([field]) => can[field].length > 0));
}

// The labels of what a product has that another type can't (site_records.set_product_type
// takes them off)
function lostSpecs(vocabulary, type, product) {
  if (!product || !product.specs) return [];
  const had = vocabulary[product.productType], can = vocabulary[type];
  const lost = SPEC_LISTS.flatMap(([field]) => product.specs[field]
    .filter((slug) => !can[field].some(([s]) => s === slug))
    .map((slug) => (((had || {})[field] || []).find(([s]) => s === slug) || [slug, slug])[1]));
  if (!can.lens && product.specs.focalLength) lost.push("focal length");
  if (!can.lens && product.specs.maxAperture) lost.push("aperture");
  return lost;
}

// Why specs are blank though they've been looked up (a record's specsChecked)
const SPEC_NAMES = { styles: "Style", film: "Film", mounts: "Lens mount",
  focalLength: "Focal length", maxAperture: "Aperture" };
const checkedNotes = (checked) => Object.entries(checked || {})
  .map(([field, note]) => `${SPEC_NAMES[field]} is blank after checking (${note})`);

// Fills `container` with the fields a type has. show(type, values) redraws them,
// leaving out values the type can't have; values() reads them.
function specEditor(container, vocabulary) {
  let can, chosen = {};

  const chips = (field) => chosen[field].map((slug) => {
    const label = can[field].find(([s]) => s === slug)[1];
    return `<button type="button" class="chip" data-slug="${escapeHtml(slug)}"` +
      ` title="Remove ${escapeHtml(label)}">${escapeHtml(label)} ×</button>`;
  }).join("");

  const options = (field, name) => `<option value="">Add a ${name}…</option>` + can[field]
    .filter(([slug]) => !chosen[field].includes(slug))
    .map(([slug, label]) => `<option value="${escapeHtml(slug)}">${escapeHtml(label)}</option>`).join("");

  function drawList(field, name) {
    const row = container.querySelector(`[data-field="${field}"]`);
    row.innerHTML = `${chips(field)}<select aria-label="Add a ${name}">${options(field, name)}</select>`;
    const change = (slugs) => {
      chosen[field] = slugs;
      drawList(field, name);
      container.querySelector(`[data-field="${field}"] select`).focus();
    };
    row.querySelector("select").addEventListener("change", (e) => change([...chosen[field], e.target.value]));
    for (const chip of row.querySelectorAll(".chip")) {
      chip.addEventListener("click", () => change(chosen[field].filter((s) => s !== chip.dataset.slug)));
    }
  }

  return {
    show(type, values = {}) {
      can = vocabulary[type];
      const lists = SPEC_LISTS.filter(([field]) => can[field].length > 0);
      for (const [field] of SPEC_LISTS) {
        chosen[field] = (values[field] || []).filter((slug) => can[field].some(([s]) => s === slug));
      }
      container.innerHTML = lists.map(([field]) => `<div class="spec-list" data-field="${field}"></div>`).join("") +
        (can.lens ? `<input data-spec="focalLength" aria-label="Focal length" placeholder="Focal length: 50, or 70-210">
          <input data-spec="maxAperture" aria-label="Maximum aperture" placeholder="Maximum aperture: 2.8">` : "");
      for (const [field, name] of lists) drawList(field, name);
      for (const input of container.querySelectorAll("[data-spec]")) {
        input.value = values[input.dataset.spec] || "";
      }
    },
    values() {
      const typed = [...container.querySelectorAll("[data-spec]")].map((i) => [i.dataset.spec, i.value]);
      return { ...chosen, ...Object.fromEntries(typed) };
    },
  };
}
