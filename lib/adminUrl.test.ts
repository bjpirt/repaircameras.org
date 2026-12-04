import { describe, it, expect } from "vitest";
import { adminUrlFor } from "./adminUrl";

describe("adminUrlFor", () => {
  it("maps a site page to the matching admin route", () => {
    expect(adminUrlFor({ url: "/cameras/nikon/fe/" })).toBe("/admin/cameras/nikon/fe");
    expect(adminUrlFor({ url: "/lenses/canon/" })).toBe("/admin/lenses/canon");
  });
});
