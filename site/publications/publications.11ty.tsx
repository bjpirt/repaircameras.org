import { MainTemplate } from "@components/MainTemplate";
import { ResourceLink } from "@components/ResourceLink";
import { EditPageLink } from "@components/EditPageLink";
import PageMetadata, { Page } from "../../lib/types/PageMetadata";
import IaFile from "../../lib/types/IaFile";
import Publication from "../../lib/types/Publication";
import {
  groupIssuesByYear,
  issueLabel,
  issuesForPublication,
  PublicationIssue,
} from "../../lib/publications";

type ViewProps = {
  publication: Publication;
  ia: Record<string, IaFile>;
  page: Page;
  collections: { all: PageMetadata[] };
};

export const data = {
  pagination: {
    data: "publications",
    size: 1,
    alias: "publication",
    // Every publication in collections.all, for breadcrumbs and the sitemap
    addAllPagesToCollections: true,
    resolve: "values",
  },
  eleventyComputed: {
    permalink: ({ publication }: { publication: Publication }) =>
      publication.url,
    title: ({ publication }: { publication: Publication }) => publication.title,
  },
};

const issueLink = (issue: PublicationIssue) => (
  <ResourceLink
    url={issue.url}
    file={{ ...issue, title: issueLabel(issue) }}
    pages={issue.pages}
    size={issue.size}
    newTab={false}
  />
);

export function publications({
  publication,
  ia,
  page,
  collections: { all: allPages },
}: ViewProps): JSX.Element {
  const years = groupIssuesByYear(issuesForPublication(ia, publication.id));

  return (
    <MainTemplate title={publication.title} page={page} allPages={allPages}>
      <div id="content">
        <div class="page-title-row">
          <h1>{publication.title}</h1>
          <EditPageLink page={page} />
        </div>
        <p>{publication.description}</p>
      </div>

      {years.length === 0 ? (
        <p>No issues have been archived yet. Check back soon!</p>
      ) : (
        years.map((year) => (
          <div class="files publicationYear">
            <h2>{year.year}</h2>
            <div class="fileList">{year.issues.map(issueLink)}</div>
          </div>
        ))
      )}
    </MainTemplate>
  );
}

export const render = publications;
