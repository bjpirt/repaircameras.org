import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { vi } from "vitest";
import { createMemoryRouter, RouterProvider, type RouteObject } from "react-router";
import type { ContentIndex, IndexedFile, IndexedProduct } from "@shared/contentIndex";
import { StaticContentIndex } from "./content/ContentIndexContext";
import type { DraftContextValue } from "./drafts/DraftContext";
import { SessionProvider } from "./session";

// Helpers for page tests. Pages read the draft through useDraft(), which
// tests mock to return fakeDraft() so they can check what was saved.

export const TEST_SESSION = { token: "test-token", username: "contributor" };

export function fakeDraft(overrides: Partial<DraftContextValue> = {}): DraftContextValue {
  return {
    draft: null,
    source: { owner: "test-owner", ref: "main" },
    commitMessages: [],
    progress: null,
    hasUnsavedEdits: false,
    setHasUnsavedEdits: vi.fn(),
    submitted: null,
    dismissSubmitted: vi.fn(),
    saveChanges: vi.fn().mockResolvedValue(undefined),
    submit: vi.fn(),
    discard: vi.fn(),
    ...overrides,
  };
}

export const indexedProduct = (
  overrides: Partial<IndexedProduct> & Pick<IndexedProduct, "id" | "model">,
): IndexedProduct => {
  const make = overrides.id.split("/")[0];
  return {
    make,
    makeName: make[0].toUpperCase() + make.slice(1),
    productType: "film-cameras",
    aliases: [],
    relatedLinks: [],
    documents: [],
    related: [],
    ...overrides,
  };
};

export const indexedFile = (overrides: Partial<IndexedFile> & Pick<IndexedFile, "id" | "title">): IndexedFile => ({
  identifier: `repaircameras-${overrides.id}`,
  file: `${overrides.id}.pdf`,
  hasThumbnail: true,
  products: [],
  related: [],
  ...overrides,
});

export const testIndex = (overrides: Partial<ContentIndex> = {}): ContentIndex => ({
  productTypes: [
    { slug: "film-cameras", label: "Film cameras" },
    { slug: "lenses", label: "Lenses" },
    { slug: "camera-accessories", label: "Camera accessories" },
  ],
  specs: {
    styles: [
      { productType: "film-cameras", styles: [{ slug: "slr", label: "SLR" }, { slug: "folding", label: "Folding" }] },
      { productType: "lenses", styles: [{ slug: "zoom", label: "Zoom" }] },
    ],
    film: [
      { slug: "35mm", label: "35mm / 135", productTypes: ["film-cameras"] },
      { slug: "120", label: "120", productTypes: ["film-cameras"] },
    ],
    mounts: [
      { slug: "nikon-f", label: "Nikon F" },
      { slug: "canon-fd", label: "Canon FD", note: "Canon FL and R lenses and bodies too" },
    ],
  },
  makes: [
    { id: "canon", name: "Canon", aliases: [] },
    { id: "nikon", name: "Nikon", aliases: ["Nikkormat"] },
    { id: "pentax", name: "Pentax", aliases: [] },
  ],
  products: [
    indexedProduct({ id: "canon/ef-24mm-f2-8", model: "EF 24mm f/2.8", productType: "lenses" }),
    indexedProduct({ id: "nikon/f55", model: "F55", aliases: ["N55"] }),
    indexedProduct({ id: "nikon/fe", model: "FE", documents: ["nikon-fe-manual"] }),
    indexedProduct({ id: "pentax/mx", model: "MX" }),
  ],
  files: [indexedFile({ id: "nikon-fe-manual", title: "Nikon FE Service Manual", products: ["nikon/fe"] })],
  links: [{ id: "nikon-fe-video", title: "Nikon FE teardown", url: "https://example.com/fe" }],
  publications: [],
  ...overrides,
});

// Renders routes at a path, with a session and content index. Extra routes
// let a test see where a page navigates to.
export function renderRoutes(
  routes: RouteObject[],
  path: string,
  { index = testIndex() }: { index?: ContentIndex } = {},
) {
  const router = createMemoryRouter(
    routes.map((route) => ({
      ...route,
      element: (
        <SessionProvider session={TEST_SESSION}>
          <StaticContentIndex index={index}>{route.element as ReactElement}</StaticContentIndex>
        </SessionProvider>
      ),
    })),
    { initialEntries: [path] },
  );
  return { router, ...render(<RouterProvider router={router} />) };
}
