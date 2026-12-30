import type { HomePage } from "../lib/homePage";

const number = (n: number) => n.toLocaleString("en");
const count = (n: number, one: string) => `${number(n)} ${one}${n === 1 ? "" : "s"}`;

type Props = {
  home: HomePage;
  // The titles of the publications there are issues of
  publications: string[];
  // The Library's page, if it has any documents
  libraryUrl?: string;
};

// The home page under its banner: ways in for someone with nothing to search for
export function HomeSections({ home, publications, libraryUrl }: Props) {
  return (
    <div class="browsePage homePage">
      <section id="browse">
        <h2>Or browse: what are you repairing?</h2>
        <div class="typeCards">
          {home.types.map(({ label, url, count: products, links }) => (
            <div class="typeCard">
              <h3>
                <a href={url}>{label}</a>
              </h3>
              <p class="searchCount">{count(products, "product")}</p>
              <ul class="pills">
                {links.map((link) => (
                  <li>
                    <a href={link.url}>{link.label}</a>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>

      {home.makes.length > 0 ? (
        <section>
          <div class="makeHeading">
            <h2>Most documented makes</h2>
            <a class="makeAll" href={home.allMakes.url}>
              All {number(home.allMakes.count)} makes A–Z
            </a>
          </div>
          <div class="makeCards">
            {home.makes.map((make) => (
              <a class="homeCard" href={make.url}>
                <b>{make.label}</b>
                <span class="searchCount">{count(make.count, "document")}</span>
              </a>
            ))}
          </div>
        </section>
      ) : undefined}

      {home.mostDocumented.length > 0 ? (
        <section>
          <h2>Most documented models</h2>
          <ul class="pills pills-large">
            {home.mostDocumented.map((product) => (
              <li>
                <a href={product.url}>
                  {product.label}{" "}
                  <span class="searchCount" title={count(product.count, "document")}>
                    {String(product.count)}
                  </span>
                </a>
              </li>
            ))}
          </ul>
        </section>
      ) : undefined}

      <section class="homeMore">
        {publications.length > 0 ? (
          <a class="homeCard" href="/publications/">
            <b>Publications</b>
            <span class="searchDetail">{publications.join(", ")}</span>
          </a>
        ) : undefined}
        {libraryUrl ? (
          <a class="homeCard" href={libraryUrl}>
            <b>Library</b>
            <span class="searchDetail">
              Books, articles and notes on how cameras work and how to look after them, not tied to any one camera
            </span>
          </a>
        ) : undefined}
      </section>
    </div>
  );
}
