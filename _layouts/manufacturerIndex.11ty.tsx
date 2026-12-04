import { MainTemplate } from "@components/MainTemplate";
import { EditPageLink } from "@components/EditPageLink";
import PageMetadata, { Page } from "../lib/types/PageMetadata";
import { modelsForManufacturer } from "../lib/manufacturers";

type ViewProps = {
  content: string;
  manufacturer: string;
  // Which collection holds this manufacturer's models, so the same layout
  // serves cameras and lenses
  itemCollection?: string;
  itemLabel?: string;
  collections: Record<string, PageMetadata[]> & { all: PageMetadata[] };
  page: Page;
};

export function index({
  content,
  manufacturer,
  itemCollection = "cameras",
  itemLabel = "Camera",
  collections,
  page,
}: ViewProps): JSX.Element {
  const models = modelsForManufacturer(
    collections[itemCollection] ?? [],
    manufacturer,
  );

  return (
    <MainTemplate title={manufacturer} page={page} allPages={collections.all}>
      <div class="page-title-row">
        <h3>
          {manufacturer} {itemLabel} Models
        </h3>
        <EditPageLink page={page} />
      </div>
      {content}
      <ul class="linkList">
        {models.map((model) => (
          <li>
            <a href={model.url}>{model.data.model}</a>
          </li>
        ))}
      </ul>
    </MainTemplate>
  );
}

export const render = index;
