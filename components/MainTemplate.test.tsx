import { describe, it, expect } from "vitest";
import { jsxToString } from "jsx-async-runtime";
import { EditPageLink } from "./EditPageLink";
import { MainTemplate } from "./MainTemplate";

const page = { url: "/products/nikon/f2/" };

describe("MainTemplate", () => {
  it("makes a page search engines can index, with its link to the admin", async () => {
    const html = await jsxToString(
      <MainTemplate title="Nikon F2" page={page} allPages={[]}>
        <EditPageLink page={page} />
      </MainTemplate>,
    );
    expect(html).not.toContain("noindex");
    expect(html).toContain('<link rel="canonical" href="https://repaircameras.org/products/nikon/f2/"');
    expect(html).toContain('href="/admin/products/nikon/f2"');
  });
});
