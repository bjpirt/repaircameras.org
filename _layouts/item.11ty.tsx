import Link from "../lib/types/Link";
import type IaFile from "../lib/types/IaFile";
import { MainTemplate } from "@components/MainTemplate";
import PageMetadata, { Page } from "../lib/types/PageMetadata";
import { ResourceLink } from "@components/ResourceLink";
import { ProductAside, ProductDocumentGroups } from "@components/ProductSections";
import type { ProductPage } from "../lib/catalog";
import type { ProductDocuments } from "../lib/productPage";
import type { SpecLine } from "../lib/browse";
import { alsoKnownAs } from "../lib/aliases";
import { EditPageLink } from "@components/EditPageLink";

type TroubleshootingEntry = {
  symptom: string;
  cause: string;
  solution: string;
};

type ViewProps = {
  content: string;
  title: string;
  productPage: ProductPage;
  links: Record<string, Link>;
  relatedLinks: string[];
  documents: ProductDocuments;
  // Documents useful for it that don't cover it (a motor drive's manual on a body's page)
  relatedDocuments: IaFile[];
  // Doc type labels by slug
  docTypes: Record<string, string>;
  similar: ProductPage[];
  goesWith: ProductPage[];
  aliases?: string[];
  // Its style, film, mount and so on
  specs?: SpecLine[];
  troubleshooting?: TroubleshootingEntry[];
  page: Page;
  collections: {
    all: PageMetadata[];
  };
};

const linksSection = (relatedLinks: string[], links: Record<string, Link>) => {
  return (
    <div class="files">
      <h2>Other Resources</h2>
      <div class="fileList">
        {relatedLinks.map((link) => {
          if (links[link]) {
            return (
              <ResourceLink
                url={links[link].url}
                file={links[link]}
              />
            );
          }
          throw new Error(`File not found: ${link}`);
        })}
      </div>
    </div>
  );
};

const troubleshootingSection = (entries: TroubleshootingEntry[]) => {
  return (
    <div class="troubleshooting">
      <h2>Troubleshooting</h2>
      <table>
        <thead>
          <tr>
            <th>Symptom</th>
            <th>Cause</th>
            <th>Solution</th>
          </tr>
        </thead>
        <tbody>
          {entries.map((entry) => (
            <tr>
              <td class="symptom">{entry.symptom}</td>
              <td class="cause">{entry.cause}</td>
              <td class="solution">{entry.solution}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};

export function item({
  content,
  title,
  productPage,
  links,
  relatedLinks,
  documents,
  relatedDocuments,
  docTypes,
  similar,
  goesWith,
  aliases,
  specs = [],
  troubleshooting,
  page,
  collections: { all: allPages },
}: ViewProps): JSX.Element {
  const knownAs = alsoKnownAs(aliases);

  return (
    <MainTemplate title={title} page={page} allPages={allPages}>
      <div id="content">
        <div class="page-title-row">
          <h1>{title}</h1>
          <EditPageLink page={page} />
        </div>
        {knownAs ? <p class="also-known-as">{knownAs}</p> : undefined}
        {specs.length > 0 ? (
          <dl class="specs">
            {specs.map(({ label, values }) => (
              <div>
                <dt>{label}</dt>
                <dd>
                  {values.map(({ text, url }, i) => (
                    <>
                      {i > 0 ? ", " : ""}
                      {url ? <a href={url}>{text}</a> : text}
                    </>
                  ))}
                </dd>
              </div>
            ))}
          </dl>
        ) : undefined}
        {content}

        {troubleshooting?.length > 0
          ? troubleshootingSection(troubleshooting)
          : undefined}
      </div>

      <div class="productLayout">
        <div class="productMain">
          <ProductDocumentGroups
            make={productPage.make.name}
            documents={documents}
            related={relatedDocuments}
            docTypes={docTypes}
          />
          {relatedLinks?.length > 0 ? linksSection(relatedLinks, links) : undefined}
        </div>
        <ProductAside page={productPage} similar={similar} goesWith={goesWith} />
      </div>
    </MainTemplate>
  );
}

export const render = item;
