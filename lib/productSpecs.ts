import { PRODUCT_SPECS, type ProductRecord, type ProductSpecs } from "./schemas/records";

// Checks a product's specs (styles, film, mounts, focal length, aperture)
// against the vocabularies and its product type. The importer has a port of these
// rules (importer/pipeline/product_specs.py): keep the two the same

const MOUNT_TYPES = ["lenses", "film-cameras", "digital-cameras", "cine-cameras"];

export type SpecChoice = { slug: string; label: string; note?: string };

// The parts of the taxonomy specs are chosen from (the admin gets them from
// the content index)
export type SpecVocabularies = {
  styles: { productType: string; styles: SpecChoice[] }[];
  film: (SpecChoice & { productTypes: string[] })[];
  mounts: SpecChoice[];
};

export const LIST_SPECS = ["styles", "film", "mounts"] as const;
export type ListSpec = (typeof LIST_SPECS)[number];

export const isLens = (productType: string) => productType === "lenses";

// The styles, film and mounts a product of a type can have
export const specChoices = (
  productType: string,
  { styles, film, mounts }: SpecVocabularies,
): Record<ListSpec, SpecChoice[]> => ({
  styles: styles.find((s) => s.productType === productType)?.styles ?? [],
  film: film.filter((f) => f.productTypes.includes(productType)),
  mounts: MOUNT_TYPES.includes(productType) ? mounts : [],
});

// The specs a product has, leaving out the fields it doesn't
export const pickSpecs = (product: ProductSpecs): ProductSpecs =>
  Object.fromEntries(PRODUCT_SPECS.filter((f) => product[f] !== undefined).map((f) => [f, product[f]]));

export function specProblems(
  product: Pick<ProductRecord, "productType"> & ProductSpecs,
  vocabularies: SpecVocabularies,
): string[] {
  const { productType } = product;
  const choices = specChoices(productType, vocabularies);
  const listProblems = (field: ListSpec) => {
    const allowed = choices[field].map((c) => c.slug);
    const values = product[field] ?? [];
    return [
      ...values.filter((v) => !allowed.includes(v)).map((v) => `${field}: ${v} isn't one for ${productType}`),
      ...values.filter((v, i) => values.indexOf(v) !== i).map((v) => `${field}: ${v} is listed twice`),
    ];
  };
  const lensOnly = (["focalLength", "maxAperture"] as const).filter(
    (field) => !isLens(productType) && product[field] !== undefined,
  );
  return [
    ...LIST_SPECS.flatMap(listProblems),
    ...lensOnly.map((field) => `${field}: only lenses have one`),
  ];
}

// The styles, film and mounts that still apply when a product becomes another
// type, and the labels of those that don't. A value in no vocabulary is kept:
// it may be newer than the admin's copy, and the build checks it
export function fitListSpecs(
  productType: string,
  specs: Record<ListSpec, string[]>,
  vocabularies: SpecVocabularies,
): { specs: Record<ListSpec, string[]>; removed: string[] } {
  const choices = specChoices(productType, vocabularies);
  const known: Record<ListSpec, SpecChoice[]> = {
    styles: vocabularies.styles.flatMap((s) => s.styles),
    film: vocabularies.film,
    mounts: vocabularies.mounts,
  };
  const fits = (field: ListSpec, slug: string) =>
    choices[field].some((c) => c.slug === slug) || !known[field].some((c) => c.slug === slug);
  const kept = (field: ListSpec) => specs[field].filter((slug) => fits(field, slug));
  return {
    specs: { styles: kept("styles"), film: kept("film"), mounts: kept("mounts") },
    removed: LIST_SPECS.flatMap((field) =>
      known[field].filter((c) => specs[field].includes(c.slug) && !fits(field, c.slug)).map((c) => c.label),
    ),
  };
}
