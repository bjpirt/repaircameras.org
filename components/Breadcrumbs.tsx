import PageMetadata, { Page } from "../lib/types/PageMetadata";

type Props = {
  page: any;
  allPages: any[];
};

type Breadcrumb = {
  title: string;
  url: string;
};

const breadcrumbForPage = (page: PageMetadata): Breadcrumb => {
  return {
    // A page can name itself more briefly in the trail (a product's model, not
    // "Nikon F2")
    title: String(page.data.breadcrumb ?? page.data.title ?? page.data.model ?? page.data.manufacturer),
    url: page.page.url,
  };
};

// Every page by its URL, worked out once for each list of pages: every page has
// breadcrumbs, and searching the list for each took a quarter of the build
const indexes = new WeakMap<PageMetadata[], Map<string, PageMetadata>>();

const findFullPage = (
  url: string,
  allPages: PageMetadata[]
): PageMetadata | undefined => {
  let index = indexes.get(allPages);
  if (!index) {
    index = new Map();
    for (const page of allPages) {
      // The first, if two have the same URL
      if (!index.has(page.page.url)) index.set(page.page.url, page);
    }
    indexes.set(allPages, index);
  }
  return index.get(url);
};

const getParentUrl = (url: string): string => {
  return `${url.split("/").slice(0, -2).join("/")}/`;
};

const getBreadcrumbPages = (
  url: string,
  allPages: PageMetadata[],
  breadcrumbs: Breadcrumb[]
): Breadcrumb[] => {
  const fullPage = findFullPage(url, allPages);
  if (!fullPage) {
    return breadcrumbs;
  }

  breadcrumbs.push(breadcrumbForPage(fullPage));

  if (url === "/") {
    return breadcrumbs;
  }
  const nextUrl = getParentUrl(url);

  getBreadcrumbPages(nextUrl, allPages, breadcrumbs);

  return breadcrumbs;
};

const getBreadcrumbs = (page: Page, allPages: PageMetadata[]): Breadcrumb[] => {
  // A page can give its trail outright, when its URL doesn't follow it
  const self = findFullPage(page.url, allPages);
  const trail = self?.data.trail as Breadcrumb[] | undefined;
  if (self && trail) {
    const home = findFullPage("/", allPages);
    return [...(home ? [breadcrumbForPage(home)] : []), ...trail, breadcrumbForPage(self)];
  }

  const breadcrumbs: Breadcrumb[] = getBreadcrumbPages(
    page.url,
    allPages,
    []
  ).reverse();

  // Pages with no parent page in the tree (e.g. /files/{id}/, which has no
  // /files/ index) would otherwise lose their route back to the home page
  const home = findFullPage("/", allPages);
  if (home && breadcrumbs.length > 0 && breadcrumbs[0].url !== "/") {
    breadcrumbs.unshift(breadcrumbForPage(home));
  }

  return breadcrumbs;
};

const Breadcrumbs = ({ page, allPages }: Props) => {
  const breadcrumbs = getBreadcrumbs(page, allPages);

  return (
    <ul>
      {breadcrumbs.map(({ title, url }, i) => (
        <li>
          {i < breadcrumbs.length - 1 ? <a href={url}>{title}</a> : <span aria-current="page">{title}</span>}
        </li>
      ))}
    </ul>
  );
};

export default Breadcrumbs;
