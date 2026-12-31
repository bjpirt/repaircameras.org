import { describe, it, expect } from "vitest";
import { jsxToString } from "jsx-async-runtime";
import { NOT_FOUND_URL } from "../lib/notFound";
import { MainTemplate } from "./MainTemplate";

const renderPage = (url: string) =>
  jsxToString(
    <MainTemplate title="A page" page={{ url }} allPages={[]}>
      <p>Hello</p>
    </MainTemplate>,
  );

describe("the 404 page", () => {
  it("has no address of its own to name, or breadcrumbs", async () => {
    const html = await renderPage(NOT_FOUND_URL);
    expect(html).not.toContain('rel="canonical"');
    expect(html).not.toContain('id="breadcrumbs"');
  });

  it("is the only one without them, besides the home page's breadcrumbs", async () => {
    const html = await renderPage("/library/");
    expect(html).toContain('rel="canonical"');
    expect(html).toContain('id="breadcrumbs"');
  });
});
