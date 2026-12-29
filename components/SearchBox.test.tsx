import { describe, expect, it } from "vitest";
import { jsxToString } from "jsx-async-runtime";
import { MainTemplate } from "./MainTemplate";
import { SearchBox } from "./SearchBox";

const renderPage = (url: string) =>
  jsxToString(
    <MainTemplate title="A page" page={{ url }} allPages={[]}>
      <p>Hello</p>
    </MainTemplate>,
  );

describe("SearchBox", () => {
  it("goes to the results page without its script", async () => {
    const html = await jsxToString(<SearchBox />);
    expect(html).toContain('action="/search/"');
    expect(html).toContain('name="q"');
  });

  it("is in every page's header but the home page's, which has its own", async () => {
    expect(await renderPage("/products/nikon/f2/")).toContain('role="search"');
    const home = await renderPage("/");
    expect(home).not.toContain('role="search"');
    expect(home).toContain('<script src="/static/js/search.js" defer');
  });
});
