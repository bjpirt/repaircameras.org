import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { vi } from "vitest";
import { createMemoryRouter, RouterProvider, type RouteObject } from "react-router";
import type { ContentIndex, IndexedItem } from "@shared/contentIndex";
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

export const indexedItem = (overrides: Partial<IndexedItem> & Pick<IndexedItem, "manufacturerSlug" | "slug">): IndexedItem => ({
  section: "cameras",
  manufacturer: overrides.manufacturerSlug,
  model: overrides.slug,
  aliases: [],
  relatedArchives: [],
  relatedLinks: [],
  ...overrides,
});

export const testIndex = (overrides: Partial<ContentIndex> = {}): ContentIndex => ({
  manufacturers: [
    { section: "cameras", slug: "nikon", name: "Nikon" },
    { section: "cameras", slug: "pentax", name: "Pentax" },
    { section: "lenses", slug: "canon", name: "Canon" },
  ],
  items: [
    indexedItem({ manufacturerSlug: "nikon", slug: "fe", manufacturer: "Nikon", model: "FE" }),
    indexedItem({ manufacturerSlug: "nikon", slug: "f55", manufacturer: "Nikon", model: "F55", aliases: ["N55"] }),
    indexedItem({ manufacturerSlug: "pentax", slug: "mx", manufacturer: "Pentax", model: "MX" }),
    indexedItem({
      section: "lenses",
      manufacturerSlug: "canon",
      slug: "ef-24mm-f2-8",
      manufacturer: "Canon",
      model: "EF 24mm f/2.8",
    }),
  ],
  files: [],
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
