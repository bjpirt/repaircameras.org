import { readTaxonomy } from "../../lib/build/taxonomy.ts";

// The shared vocabularies in taxonomy/ (product types, doc types, series, makes,
// topics, styles, film, mounts). An invalid or inconsistent file fails the build.
const taxonomy = () => readTaxonomy();

export default taxonomy;
