# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

repaircameras.org is a static site built with Eleventy (11ty) that hosts camera repair manuals and resources. The site uses TypeScript, JSX/TSX for templates, and SCSS for styling.

## Common Commands

```bash
# Start site development server with live reload
npm start

# Build the site for production
npx @11ty/eleventy

# Admin UI development
npm run admin:dev       # Start admin dev server + OAuth proxy
npm run admin:build     # Type-check and build admin app
npm run admin:test      # Run admin unit tests (vitest)

# Admin commands (from admin/ directory)
cd admin
npx vitest run          # Run unit tests once
npx vitest              # Run unit tests in watch mode
npx tsc --noEmit        # TypeScript check only
```

## Architecture

### Content Structure

- **Site content**: `site/` directory
  - Camera pages: `site/cameras/{manufacturer}/{model}.md` - Markdown files with frontmatter
  - Manufacturer indexes: `site/cameras/{manufacturer}/index.md`
  - Lens pages: `site/lenses/{manufacturer}/{model}.md`
  - Files (service manuals, repair guides, parts lists) are hosted on the Internet Archive, each described by `site/_data/ia/{id}.json` with an optional `{id}.jpg` thumbnail. Ids follow `{manufacturer}-{model}-{document-type}` in kebab-case
    - Use kebab-case for all components
  - Static assets: `site/static/`

### Camera Page Frontmatter

Camera markdown files use this structure:
```yaml
---
layout: item.11ty.tsx
tags:
  - cameras
manufacturer: Pentax
model: MX
relatedArchives:
  - pentax-mx-service-manual  # ID from site/_data/ia/
relatedLinks:
  - pentax-k1000-youtube      # ID from site/_data/links/
aliases:                      # Other names it was sold under, shown as "Also known as …"
  - Asahi Pentax MX
troubleshooting:
  - symptom: Shutter stuck
    cause: Old lubricant
    solution: CLA needed
---
```

### Templates and Components

- **Layouts**: `_layouts/` - TSX templates using `.11ty.tsx` extension
  - `item.11ty.tsx` - Individual camera pages
  - `manufacturerIndex.11ty.tsx` - Manufacturer listing pages
  - `mainIndex.11ty.tsx` - Main cameras index
  - `content.11ty.tsx` - Generic content pages

- **Components**: `components/` - Reusable TSX components
  - `MainTemplate.tsx` - Base HTML template with header/footer/breadcrumbs
  - `ResourceLink.tsx` - Displays file/link thumbnails
  - `EditPageLink.tsx` - The "Edit this page" link to the matching admin route
  - `Breadcrumbs.tsx` - Navigation breadcrumbs

- **Component imports**: Use `@components/*` path alias (configured in tsconfig.json)

### Data Pipeline

The site uses Eleventy's global data system (`site/_data/`) to load files and external links. Each JSON data file is validated against its schema in `lib/schemas/`, and an invalid file fails the build with an error naming it.

- **`ia.js`**: Reads the published rows of `importer/library.json` (State `processed` or `corrected`, validated by `LibraryRowSchema`) through `lib/documents.ts`, which only reads the values the importer stored, with an optional `site/_data/ia/{id}.jpg` thumbnail. The `site/_data/ia/{id}.json` descriptors are no longer read; they're retired with the rest of phase 3
- **`links.js`**: Reads JSON files from `site/_data/links/` (validated by `LinkEntrySchema`), pairs with corresponding JPG thumbnails, processes images for display
- **`publications.js`**: Reads JSON files from `site/_data/publications/` (validated by `PublicationEntrySchema`), one per publication (e.g. a journal). Issues are not listed here — they are `site/_data/ia/` entries tagged with `publication` and `date`, joined at render time by `lib/publications.ts`

These data files are available globally in all templates as `ia`, `links` and `publications` objects, each keyed by its JSON file name.

**Shared vocabularies**: `taxonomy/*.json` holds the vocabularies the site and the importer share: product types (with their site section), doc types, series, makes with their aliases, topics, and the importer's rules for guessing a product type and doc type from a filename. `lib/schemas/taxonomy.ts` defines their format with Zod and checks the files against each other. `site/_data/taxonomy.js` validates them at build time, so a bad file fails the build. After changing a schema, run `npx tsx bin/export-taxonomy-schemas.ts` to rewrite `taxonomy/schemas/*.schema.json`, which the importer (Python) validates against. A test fails while those files are out of date.

`npx tsx bin/check-links.ts` (run in CI) checks every camera and lens page only lists files and links that exist, and warns about files no page lists.

A missing thumbnail doesn't fail the build: it logs a warning and the page shows `site/static/img/file-placeholder.svg` (see `lib/thumbnails.ts`).

**Redirects**: when a page moves, add its old and new URL to `site/_data/redirects.json`. `site/redirects.11ty.js` writes a page at the old URL that refreshes to the new one (`lib/redirects.ts`). The sitemap leaves these pages out.

**Content index**: `site/contentIndex.11ty.js` publishes `/admin/content-index.json`, a summary of every manufacturer, camera, lens, IA file, link and publication built by `lib/contentIndex.ts`. The admin uses it to search content without reading hundreds of files from GitHub.

### Build Configuration

- **`eleventy.config.js`**: Custom extensions for TSX/SCSS compilation using tsx and sass packages
- **`tsconfig.json`**: JSX configuration with `jsx-async-runtime` for async component rendering
- Output directory: `_site/` (default Eleventy output)

### Shared Library (`lib/`)

- Type definitions: `lib/types/` — `File.ts`, `Link.ts`, `PageMetadata.ts`, `ImageMetadata.ts`, `itemPage.ts`
- Data file schemas: `lib/schemas/` — `iaEntry.ts`, `link.ts`, `publication.ts`, plus `parseEntry.ts` for validating a file with a helpful error
- `lib/frontmatter.ts` — generic YAML frontmatter parse/stringify
- `lib/itemPage.ts` — reads and writes camera and lens pages, keeping any frontmatter the editor doesn't manage (layout, tags, custom fields)
- `lib/manufacturerPage.ts` — reads and writes manufacturer index pages
- `lib/sections.ts` — the `cameras` and `lenses` sections, their labels and repo paths; `lib/slug.ts` — slugs for new pages
- `lib/build/` — Node-only helpers for the Eleventy data files (reading JSON entries, generating thumbnails); never imported by the admin
- Shared between site (via tsx at runtime) and admin (via `@shared/*` path alias). Site data files import from `lib/` with the `.ts` extension

### TypeScript

- No compilation step needed for site — tsx handles TypeScript at runtime
- Admin uses Vite with `tsc -b` type-checking before build

### Admin UI (`admin/`)

A React single-page app for managing site content via GitHub's API. Built with Vite, deployed to `/admin/`.

#### Architecture

- **React 19** with **React Router 7** for client-side routing
- **GitHub OAuth** authentication via Cloudflare Worker (`cloudflare-worker/`)
- **Drafts**: a contributor's changes across any number of pages are saved as commits on one `draft/{date}-{suffix}` branch (on their fork, or the repo itself for the owner) and submitted together as one pull request. The pull request description is built from the draft's commit messages, and a commit message body is passed on as a note for the reviewer
- **Content index**: lists and pickers search `/admin/content-index.json` (published with each site build). It reflects the last deploy, so editors check GitHub before creating anything. In `npm run admin:dev`, Vite serves the copy from the last local site build (`npm run build` first)

#### Key Patterns

- **Providers** (set up by the auth gate in `App.tsx`): `SessionProvider` (`useSession()` for the token and username), `ContentIndexProvider` (`useContentIndex()`), `DraftProvider` (`useDraft()` to read pages from the draft with `source`, and `saveChanges()` to commit to it)
- **Editors**: `useReducer` with a reducer file per editor (`itemEditorReducer.ts`, `manufacturerEditorReducer.ts`), each with a `buildAndValidate()` using the shared Zod schemas. Editors work out the `FileChange`s a save writes and hand them to `saveChanges()`; `useUnsavedEdits()` guards unsaved changes
- **GitHub service layer**: `github.ts` (Git tree API, reading files from a `ContentSource`, and `commitToBranch()`), `github-content.ts` (reading manufacturer pages, item pages, file entries and links, and the changes a save writes, including renaming a manufacturer's items and listing a file on several pages), `archive.ts` (looking up an archive.org item's details)
- **Path alias**: `@shared/*` maps to `../lib/*` (configured in both `tsconfig.json` and `vite.config.ts`)
- **Page tests** use `renderRoutes()` and `fakeDraft()` from `src/test-utils.tsx`, mocking `useDraft()` to check what was saved

#### Structure

```
admin/src/
├── components/       # Reusable UI (AliasesEditor, ResourcePicker, LinkCreator, NewFileForm, ThumbnailInput, ManufacturerChooser, TroubleshootingEditor, ContentTabs, EditorMessages, LeaveConfirmation)
├── content/          # Content index provider, search, slug checks
├── drafts/           # Draft provider, storage, pull request summary, DraftBar
├── hooks/            # useAuth, useUnsavedEdits
├── pages/            # ContentList, ResourceList, ItemEditor, ManufacturerEditor, FileEditor, LinkEditor, PublicationEditor + reducers + loader
├── services/         # GitHub API clients
├── styles/           # Styles shared by every editor
├── App.tsx           # Routing, providers & auth gate
├── session.tsx       # Signed-in contributor
├── config.ts         # Environment config (repo owner/name/branch, OAuth endpoints)
├── test-utils.tsx    # Helpers for page tests
└── test-setup.ts     # Vitest setup (@testing-library/jest-dom)
```

#### Routes

Routes mirror the site's URLs, so a page's "Edit this page" link is `/admin` + its URL:

- `/cameras`, `/lenses` — Searchable list of a section's manufacturers and models
- `/{section}/new` — New camera or lens page (`?manufacturer={slug}` preselects the manufacturer)
- `/{section}/{manufacturer}` — Edit a manufacturer (renaming it updates its models)
- `/{section}/{manufacturer}/{model}` — Edit a camera or lens page
- `/manufacturers/new` — New manufacturer (`?section=lenses` for a lens maker)
- `/files`, `/files/{id}` — Search and edit Internet Archive files: details, thumbnail, publication issue, where it lives on the archive, and which pages list it
- `/links`, `/links/{id}` — Search and edit links
- `/publications`, `/publications/new`, `/publications/{id}` — Create and edit publications (title, description, cover); issues are set in the file editor

## Adding New Content

### Adding a camera page

The admin editor is the easiest way. By hand:

1. Create `site/cameras/{manufacturer}/{model}.md` with proper frontmatter
2. List its files in `relatedArchives` by their `site/_data/ia/` ids

### Adding a lens page

Lenses mirror cameras under `site/lenses/`, using the same `item.11ty.tsx` layout.

1. Create `site/lenses/{manufacturer}/{model}.md` with `tags: [lenses]`, `manufacturer`, `model` and `relatedArchives` etc.
2. If the manufacturer is new to lenses, add `site/lenses/{manufacturer}/index.md` with `tags: manufacturers`, `layout: manufacturerIndex.11ty.tsx`, `itemCollection: lenses` and `itemLabel: Lens`
3. Camera and lens manufacturer indexes share the `manufacturers` collection. Use `manufacturersUnder()` from `lib/manufacturers.ts` to separate them by URL prefix

### Adding files

Files live on the Internet Archive. In the admin, add one from a camera or lens page, either from its archive.org link (details are filled in automatically) or from a public share link for a maintainer to upload. By hand:

1. Create `site/_data/ia/{id}.json` with `identifier` (the archive.org item), `file` (the PDF's name in the item), `title`, and optionally `description` and `size`
2. Optionally add a `{id}.jpg` thumbnail; without one the site shows a placeholder
3. List the id in the `relatedArchives` of each page it belongs to

### Adding a publication issue

Publications (e.g. SPT Journal) are runs of issues hosted on the Internet Archive. In the admin, set a file's publication, date and issue label in the file editor, and edit the publication itself at `/admin/publications/{id}`. `site/publications/index.md` lists them all at `/publications/`, and `site/publications/publications.11ty.tsx` renders each one at `/publications/{id}/` with its issues grouped by year.

1. Add the issue as an Internet Archive file in `site/_data/ia/` as usual, with these extra fields:
   ```json
   {
     "publication": "spt-journal",
     "date": "1972-05",
     "issue": "May-June"
   }
   ```
   `date` (`YYYY-MM`) sets the year group and the sort order; `issue` is the label shown under the year heading
2. To start a new publication, add `site/_data/publications/{id}.json` with `title`, `description` and optionally `cover` (the id of the issue whose thumbnail represents it). It appears in the home page Publications section automatically

### Files shared by contributors

A contributor can submit a file that isn't on the Internet Archive yet by sharing a public link. Its `site/_data/ia/{id}.json` is created with everything except where the file lives, and the link goes in the pull request description:

```json
{
  "identifier": "",
  "file": "",
  "title": "Pentax MX Service Manual",
  "description": "Service manual for the Pentax MX"
}
```

The build fails while `identifier` or `file` is blank, so the pull request can't go live until the maintainer uploads the file to the Internet Archive and fills them in.

### Adding external resources

1. Create `site/_data/links/{id}.json` with structure:
   ```json
   {
     "title": "Video Title",
     "description": "Description",
     "url": "https://..."
   }
   ```
2. Add matching thumbnail as `site/_data/links/{id}.jpg`
3. Reference in camera frontmatter `relatedLinks` array using the ID

## Importer (`importer/`)

`importer/` is the Python pipeline that ingests camera-repair PDFs, tracks them in
`importer/library.json`, uploads them to the Internet Archive and links them from the
site (`site/_data/ia/`, `relatedArchives`). It's its own uv project with its own
[CLAUDE.md](importer/CLAUDE.md) and [README](importer/README.md): read those before
touching it, and run its commands from `importer/` (`uv sync`, `uv run pytest`).
Its Claude skills, `/identify` and `/quick-identify`, are in `.claude/skills/` here
at the root so they load from a session started at the repo root.

Its PDFs live at the repo root in `raw-files/` and `processed-files/` — 60+ GB,
gitignored, local only. Never commit them, and keep Eleventy's input to `site/` so the
build never walks them.

## Testing

- **Every feature must have tests.** Write unit tests for all new functionality — reducers, services, components, and utilities.
- Admin unit tests use **Vitest** with **@testing-library/react** and **@testing-library/user-event**
- Test files live alongside source files with `.test.ts` / `.test.tsx` suffix
- Mock external services (GitHub API, config) using `vi.mock()`
- Run tests with `npm run admin:test` or `cd admin && npx vitest run`
- Run the TypeScript check (`cd admin && npx tsc --noEmit`) and ensure the site builds (`npm run build`) after changes

## Notes

- The site uses GFDL license
- Thumbnails are resized automatically at build time
- Static images in `site/static/img/` are copied to output
