import { MainTemplate } from "@components/MainTemplate";
import PageMetadata, { Page } from "../lib/types/PageMetadata";
import { manufacturersUnder, sortManufacturers } from "../lib/manufacturers";

type ViewProps = {
  title: string;
  content: string;
  collections: {
    manufacturers?: PageMetadata[];
    all: PageMetadata[];
  };
  page: Page;
};

export function lensIndex({
  title,
  content,
  collections,
  page,
}: ViewProps): JSX.Element {
  const manufacturers = sortManufacturers(
    manufacturersUnder(collections.manufacturers ?? [], "/lenses/"),
  );

  return (
    <MainTemplate title={title} page={page} allPages={collections.all}>
      <h3>Lens Manufacturers</h3>
      {content}
      {manufacturers.length === 0 ? (
        <p>No lenses have been added yet. Check back soon!</p>
      ) : (
        <ul class="linkList">
          {manufacturers.map((man) => (
            <li>
              <a href={man.url}>{man.data.manufacturer}</a>
            </li>
          ))}
        </ul>
      )}
    </MainTemplate>
  );
}

export const render = lensIndex;
