import { readSeriesRecords } from "../../lib/build/records.ts";
import { publicationsFromSeries } from "../../lib/publications.ts";

// The periodicals' pages, from their records in data/series. The issues
// themselves are library rows, joined on the publication id at render time
// (see lib/publications.ts)
const publications = () => publicationsFromSeries(readSeriesRecords());

export default publications;
