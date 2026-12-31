import { afterEach, describe, it, expect, vi } from "vitest";
import { jsxToString } from "jsx-async-runtime";
import { EditPageLink } from "./EditPageLink";
import { MainTemplate } from "./MainTemplate";

const page = { url: "/products/nikon/f2/" };

const renderPage = () =>
  jsxToString(
    <MainTemplate title="Nikon F2" page={page} allPages={[]}>
      <EditPageLink page={page} />
    </MainTemplate>,
  );

const NOINDEX = '<meta name="robots" content="noindex"';

describe("a page's SITE_ENV", () => {
  afterEach(() => vi.unstubAllEnvs());

  it("leaves the live site indexable, editable and without a banner", async () => {
    vi.stubEnv("SITE_ENV", "");
    const html = await renderPage();
    expect(html).not.toContain(NOINDEX);
    expect(html).not.toContain("beta-banner");
    expect(html).toContain('href="/admin/products/nikon/f2"');
  });

  it("gives the beta noindex and a banner to the live site, and no link to the admin", async () => {
    vi.stubEnv("SITE_ENV", "beta");
    const html = await renderPage();
    expect(html).toContain(NOINDEX);
    expect(html).toContain('class="beta-banner"');
    expect(html).toContain('<a href="https://repaircameras.org">');
    expect(html).not.toContain("/admin");
  });
});
