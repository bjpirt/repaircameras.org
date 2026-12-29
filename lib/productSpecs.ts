import { PRODUCT_SPECS, type ProductRecord, type ProductSpecs } from "./schemas/records";
import type { Taxonomy } from "./schemas/taxonomy";

// Checks a product's specs (styles, film, mounts, focal length, aperture)
// against the vocabularies and its product type

const MOUNT_TYPES = ["lenses", "film-cameras", "digital-cameras", "cine-cameras"];

type Vocabularies = Pick<Taxonomy, "styles" | "film" | "mounts">;

// The specs a product has, leaving out the fields it doesn't
export const pickSpecs = (product: ProductSpecs): ProductSpecs =>
  Object.fromEntries(PRODUCT_SPECS.filter((f) => product[f] !== undefined).map((f) => [f, product[f]]));

export function specProblems(
  product: Pick<ProductRecord, "productType"> & ProductSpecs,
  { styles, film, mounts }: Vocabularies,
): string[] {
  const { productType } = product;
  const listProblems = (field: "styles" | "film" | "mounts", allowed: string[]) => {
    const values = product[field] ?? [];
    return [
      ...values.filter((v) => !allowed.includes(v)).map((v) => `${field}: ${v} isn't one for ${productType}`),
      ...values.filter((v, i) => values.indexOf(v) !== i).map((v) => `${field}: ${v} is listed twice`),
    ];
  };
  const lensOnly = (["focalLength", "maxAperture"] as const).filter(
    (field) => productType !== "lenses" && product[field] !== undefined,
  );
  return [
    ...listProblems("styles", styles.find((s) => s.productType === productType)?.styles.map((s) => s.slug) ?? []),
    ...listProblems("film", film.filter((f) => f.productTypes.includes(productType)).map((f) => f.slug)),
    ...listProblems("mounts", MOUNT_TYPES.includes(productType) ? mounts.map((m) => m.slug) : []),
    ...lensOnly.map((field) => `${field}: only lenses have one`),
  ];
}
