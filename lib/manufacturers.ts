import PageMetadata from "./types/PageMetadata";

// YAML reads purely numeric models (e.g. `model: 139`) as numbers, so coerce
// before comparing
const modelName = (item: PageMetadata): string => String(item.data.model ?? "");

// Models (cameras or lenses) made by one manufacturer, alphabetically by model,
// with numbers in natural order (so "35" sorts before "139")
export const modelsForManufacturer = (
  items: PageMetadata[],
  manufacturer: string,
): PageMetadata[] =>
  items
    .filter((item) => item.data.manufacturer === manufacturer)
    .sort((a, b) =>
      modelName(a).localeCompare(modelName(b), undefined, { numeric: true }),
    );

// Manufacturer index pages, alphabetically by name
export const sortManufacturers = (
  manufacturers: PageMetadata[],
): PageMetadata[] =>
  [...manufacturers].sort((a, b) =>
    (a.data.manufacturer ?? "").localeCompare(b.data.manufacturer ?? ""),
  );

// The manufacturers collection holds both camera and lens manufacturers, told
// apart by where their index page lives (e.g. "/cameras/" or "/lenses/")
export const manufacturersUnder = (
  manufacturers: PageMetadata[],
  section: string,
): PageMetadata[] =>
  manufacturers.filter((manufacturer) => manufacturer.url.startsWith(section));
