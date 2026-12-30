import Breadcrumbs from "./Breadcrumbs";
import { BetaBanner } from "./BetaBanner";
import { SiteHeader } from "./SiteHeader";
import { isBeta } from "../lib/build/siteEnv";
import { SEARCH_SCRIPT_URL } from "../lib/search/searchIndex";
import { canonicalUrl } from "../lib/siteUrl";

type Props = {
  title: string;
  page: any;
  allPages: any[];
  preMain?: JSX.Element;
  pageScripts?: JSX.Element;
  children?: JSX.Children;
};

export function MainTemplate({
  children,
  title,
  page,
  allPages,
  preMain,
  pageScripts,
}: Props): JSX.Element {
  const beta = isBeta();

  return (
    <html lang="en">
      <head>
        <meta charset="UTF-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1.0" />
        <meta http-equiv="X-UA-Compatible" content="ie=edge" />
        <meta
          name="description"
          content="A repository of useful manuals and resources to help you repair your camera"
        />
        <title>{title ? `Repair Cameras | ${title}` : "Repair Cameras"}</title>
        {beta ? <meta name="robots" content="noindex" /> : undefined}
        <link rel="canonical" href={canonicalUrl(page.url)} />
        <link rel="preload" href="/static/fonts/inter-latin.woff2" as="font" type="font/woff2" crossorigin="" />
        <link rel="stylesheet" href="/static/style.css" />
      </head>
      <body>
        {beta ? <BetaBanner /> : undefined}
        <SiteHeader url={page.url} />
        {page.url !== "/" ? (
          <nav id="breadcrumbs" aria-label="Breadcrumbs">
            <Breadcrumbs page={page} allPages={allPages} />
          </nav>
        ) : undefined}
        {preMain ? preMain : undefined}
        <main>{children}</main>
        <script src={SEARCH_SCRIPT_URL} defer></script>
        {pageScripts}
        <footer>
          <ul>
            <li>
              <a href="/about/">About</a>
            </li>
            <li>
              <a href="/contributing/">Contributing</a>
            </li>
            <li>
              <a href="https://github.com/bjpirt/repaircameras.org/">Github</a>
            </li>
            <li>
              <a href="/open-source/">Open Source</a>
            </li>
          </ul>
        </footer>
      </body>
    </html>
  );
}
