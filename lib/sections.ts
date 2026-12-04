// The site sections that hold manufacturers and their item pages
export type Section = "cameras" | "lenses";

export const SECTIONS: readonly Section[] = ["cameras", "lenses"];

export const isSection = (value: unknown): value is Section =>
  SECTIONS.includes(value as Section);

type SectionLabels = {
  // "camera" / "lens", for use mid-sentence
  singular: string;
  // "Camera" / "Lens", for headings and buttons
  title: string;
  // "Cameras" / "Lenses"
  pluralTitle: string;
};

export const SECTION_LABELS: Record<Section, SectionLabels> = {
  cameras: { singular: "camera", title: "Camera", pluralTitle: "Cameras" },
  lenses: { singular: "lens", title: "Lens", pluralTitle: "Lenses" },
};

// Where content lives in the repo

export const manufacturerDir = (section: Section, manufacturerSlug: string) =>
  `site/${section}/${manufacturerSlug}`;

export const manufacturerPath = (section: Section, manufacturerSlug: string) =>
  `${manufacturerDir(section, manufacturerSlug)}/index.md`;

export const itemPath = (section: Section, manufacturerSlug: string, slug: string) =>
  `${manufacturerDir(section, manufacturerSlug)}/${slug}.md`;
