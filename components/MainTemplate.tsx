import Breadcrumbs from "./Breadcrumbs";
import { BetaBanner } from "./BetaBanner";
import { isBeta } from "../lib/build/siteEnv";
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
        <link rel="stylesheet" href="/static/style.css" />
      </head>
      <body>
        {beta ? <BetaBanner /> : undefined}
        <header>
          <a href="/">
            <h1>🛠️ 📷 Repair Cameras</h1>
          </a>
        </header>
        <div id="breadcrumbs">
          {page.url !== "/" ? (
            <Breadcrumbs page={page} allPages={allPages} />
          ) : undefined}
        </div>
        {preMain ? preMain : undefined}
        <main>{children}</main>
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
