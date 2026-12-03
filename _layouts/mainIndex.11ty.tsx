import { MainTemplate } from "@components/MainTemplate";
import PageMetadata, { Page } from "../lib/types/PageMetadata";
import Link from "../lib/types/Link";
import IaFile from "../lib/types/IaFile";
import Publication from "../lib/types/Publication";
import { PublicationLink } from "@components/PublicationLink";
import { manufacturersUnder, sortManufacturers } from "../lib/manufacturers";

type ViewProps = {
  collections: {
    cameras: PageMetadata[];
    lenses?: PageMetadata[];
    manufacturers: PageMetadata[];
    all: PageMetadata[];
  };
  page: Page;
  files: Record<string, File>;
  links: Record<string, Link>;
  ia: Record<string, IaFile>;
  publications: Record<string, Publication>;
};

export function index({
  collections,
  page,
  files,
  links,
  ia,
  publications,
}: ViewProps): JSX.Element {
  // Camera and lens manufacturers share one collection, told apart by URL.
  // Eleventy orders collections by file date, so sort explicitly
  const cameraManufacturers = sortManufacturers(
    manufacturersUnder(collections.manufacturers, "/cameras/"),
  );
  const lensManufacturers = sortManufacturers(
    manufacturersUnder(collections.manufacturers, "/lenses/"),
  );
  const lensCount = collections.lenses?.length ?? 0;
  // A maker of both cameras and lenses counts once
  const manufacturerCount = new Set(
    collections.manufacturers.map((man) => man.data.manufacturer),
  ).size;
  const resourceCount =
    Object.keys(files).length +
    Object.keys(links).length +
    Object.keys(ia).length;
  const preMain =
    page.url === "/" ? (
      <div id="banner">
        <h2>Helping to keep cameras alive</h2>
        <h2 class="sub">
          An open archive of {resourceCount} resources covering{" "}
          {collections.cameras.length + lensCount}{" "}
          {lensCount > 0 ? "cameras and lenses" : "cameras"} from{" "}
          {manufacturerCount} manufacturers
        </h2>
      </div>
    ) : undefined;

  return (
    <MainTemplate
      title={""}
      page={page}
      allPages={collections.all}
      preMain={preMain}
    >
      <h3>
        <a href="/cameras/">Camera Manufacturers</a>
      </h3>
      <ul class="linkList">
        {cameraManufacturers.map((man) => (
          <li>
            <a href={man.url}>{man.data.manufacturer}</a>
          </li>
        ))}
      </ul>

      {lensManufacturers.length > 0 ? (
        <>
          <h3>
            <a href="/lenses/">Lens Manufacturers</a>
          </h3>
          <ul class="linkList">
            {lensManufacturers.map((man) => (
              <li>
                <a href={man.url}>{man.data.manufacturer}</a>
              </li>
            ))}
          </ul>
        </>
      ) : undefined}

      {Object.keys(publications).length > 0 ? (
        <div class="files publications">
          <h3>
            <a href="/publications/">Publications</a>
          </h3>
          <div class="fileList">
            {Object.values(publications).map((publication) => (
              <PublicationLink publication={publication} ia={ia} />
            ))}
          </div>
        </div>
      ) : undefined}
    </MainTemplate>
  );
}

export const render = index;
