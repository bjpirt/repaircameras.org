import { describe, it, expect, beforeEach, vi } from "vitest";
import { rememberReturnRoute, routeOf, takeReturnRoute } from "./returnRoute";

beforeEach(() => {
  sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("routeOf", () => {
  it("gives the admin route of an address, keeping its query and fragment", () => {
    expect(routeOf({ pathname: "/admin/cameras/nikon/fe", search: "", hash: "" })).toBe("/cameras/nikon/fe");
    expect(routeOf({ pathname: "/admin/cameras/new", search: "?manufacturer=nikon", hash: "#files" })).toBe(
      "/cameras/new?manufacturer=nikon#files",
    );
    expect(routeOf({ pathname: "/admin", search: "", hash: "" })).toBe("/");
  });
});

describe("remembering the route through sign-in", () => {
  it("gives the remembered route back once", () => {
    rememberReturnRoute("/lenses/canon/ef-24mm-f2-8");
    expect(takeReturnRoute()).toBe("/lenses/canon/ef-24mm-f2-8");
    expect(takeReturnRoute()).toBeNull();
  });

  it("doesn't bother remembering the start page", () => {
    rememberReturnRoute("/");
    expect(takeReturnRoute()).toBeNull();
  });

  it("ignores anything that isn't an admin path", () => {
    sessionStorage.setItem("rc_admin_return_to", "//evil.example.com");
    expect(takeReturnRoute()).toBeNull();
    sessionStorage.setItem("rc_admin_return_to", "https://evil.example.com");
    expect(takeReturnRoute()).toBeNull();
  });

  it("carries on when storage is unavailable", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    expect(() => rememberReturnRoute("/cameras/nikon/fe")).not.toThrow();
    expect(takeReturnRoute()).toBeNull();
  });
});
