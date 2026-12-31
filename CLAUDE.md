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

The site's pages are generated from records and the importer's library (phase 3 of the plan in `~/.claude/plans/immutable-percolating-newell.md`):

- **Records** in `data/`, markdown with frontmatter whose body is the page's description, read and checked by `lib/build/records.ts` (schemas in `lib/schemas/records.ts`):
  - `data/makes/{make}.md`: `name`, `aliases` (other names the importer recognises it by; no two makes may share one)
  - `data/products/{make}/{model}.md`: `model`, `productType` (a slug from `taxonomy/product-types.json`), the optional specs `styles`, `film`, `mounts` (lists of slugs from `taxonomy/styles.json`, `film.json` and `mounts.json`), `focalLength` (`min` and `max` in mm) and `maxAperture`, `specsChecked` (why a spec that was looked up is still blank, by field: `none: …` or `unsure: …`, or for a camera's mounts `fixed` or `board`; pages don't show it), `aliases`, `relatedLinks`, `troubleshooting`. Its id is `{make}/{model}`
  - `data/series/{slug}.md`: periodicals and courses: `title`, `hint`, `docTypes`, `kind`, the importer's fields and an optional `cover`. A periodical gets a page at `/publications/{slug}/`; a course has none yet
- **Documents**: the published rows of `importer/library.json`. A row's `Products` column lists the ids of the products it covers, the headline first, and `RelatedProducts` those it's useful for without covering (a motor drive's bodies). The importer writes every value; the site only reads them (`lib/documents.ts`). Covers (the first page, 600px wide, made by the importer's `process --covers`) are `site/_data/covers/{id}.jpg`, where `{id}` is the archive.org identifier without `repaircameras-`. They're copied as they are to `/img/covers/` for the document's own page (`lib/covers.ts`), and the build shrinks them for its thumbnail everywhere else. A document with no cover yet uses the Internet Archive's small picture, `site/_data/ia/{id}.jpg`
- **Pages** (`lib/catalog.ts` works out which and holds the URL rules, `site/_data/catalog.js` builds it):
  - `/products/{make}/{model}/`: a product, the documents that cover it, those related to it and, beside them, the products it goes with and similar ones of its make (`lib/productPage.ts`, `components/ProductSections.tsx`). The documents are in two groups, each alphabetical by title: "From {Make}" when the document's Author is the make's name or one of its aliases, otherwise "Independent", as is one with no Author. The URL is the product's id, so reclassifying it never moves the page; its breadcrumbs still show the type (Home › Film cameras › Nikon › F2) from the page's `trail` data (`site/products.11ty.tsx`)
  - `/products/{make}/`: a make and its products (`makes.11ty.tsx`, laid out by `lib/makePage.ts` and drawn by `components/MakeProducts.tsx`). With 12 or fewer, each is shown with its documents; with more, there's a section for each type, split by style, showing the 12 most documented of each and linking to a search for the rest, with a filter (`lib/makeFilter/`). `/products/` lists the makes (`makesIndex.11ty.tsx`)
  - `/{product-type}/` leads to the type's styles, lens mounts and film (each a search with that filter, `/search/?type=film-cameras&style=tlr`; they have no pages of their own) and makes, from `lib/browse.ts` as `catalog.browse`, and `/{product-type}/{make}/` shows that make's products of the type, laid out like the make's page (`layOutMakeType()`) (`productTypes.11ty.tsx`, `makeTypes.11ty.tsx`)
  - `/files/{id}/` for each document (`iaFiles.11ty.tsx`, from `lib/filePage.ts` and `components/FileDetails.tsx`): its cover, which opens the Internet Archive's reader in its place (`static/js/ia-embed.js`), download and read buttons, its details and other documents for its first product. Its breadcrumbs go through that product, its publication or the Library
  - `/library/`: the Library, documents about no product (general books, articles, guides and tables), grouped by doc type (`site/library.11ty.tsx`, from `lib/library.ts` via `site/_data/library.js`). A document is in it when its Products is empty and it isn't an issue or a course lesson, the importer's rule too (`site_records.is_library`)
  - `/search/`: the search results (`site/search.11ty.tsx`), found and filtered in the browser
- Static assets: `site/static/`. `style.scss` has the site's colours and font as variables at the top; use those, not new colours. `$accent` is the colour of links and buttons (the header's are black), and the shade for the mouse over one is worked out from it. The backgrounds and the site's name (🛠️ 📷 Repair Cameras, in Courier New) are the original site's; the rest of the text is in Inter, copied from `@fontsource-variable/inter` to `/static/fonts/` by `eleventy.config.js`

Old URLs (`/cameras/…` and the old lens pages) redirect through `site/_data/redirects.json`, which the product migration wrote.

### Templates and Components

- **Layouts**: `_layouts/` - TSX templates using `.11ty.tsx` extension
  - `item.11ty.tsx` - Renders a product page (called by `site/products.11ty.tsx`)
  - `mainIndex.11ty.tsx` - The home page: the search box, then a card for each product type linking to its commonest styles (film or makes for types with no styles; four lines of them in the first row of cards, one in the rest), the most documented makes, publications and the Library, each beside a colourful cover (chosen by `lib/homePage.ts`, drawn by `components/HomeSections.tsx`)
  - `content.11ty.tsx` - Generic content pages

- **Components**: `components/` - Reusable TSX components
  - `MainTemplate.tsx` - Base HTML template with header/footer/breadcrumbs. A page's title is its `<h1>`, its sections `<h2>`
  - `SiteHeader.tsx` - The top of every page: the site's name, menu and search box
  - `ResourceLink.tsx` - Displays file/link thumbnails
  - `EditPageLink.tsx` - The "Edit this page" link to the matching admin route
  - `Breadcrumbs.tsx` - Navigation breadcrumbs

- **Component imports**: Use `@components/*` path alias (configured in tsconfig.json)

### Data Pipeline

The site uses Eleventy's global data system (`site/_data/`) to load files and external links. Each JSON data file is validated against its schema in `lib/schemas/`, and an invalid file fails the build with an error naming it.

- **`ia.js`**: Reads the published rows of `importer/library.json` (State `processed` or `corrected`, validated by `LibraryRowSchema`) through `lib/documents.ts`, which only reads the values the importer stored, with a thumbnail made from its cover. The old `site/_data/ia/{id}.json` descriptors have been removed
- **`links.js`**: Reads JSON files from `site/_data/links/` (validated by `LinkEntrySchema`), pairs with corresponding JPG thumbnails, processes images for display
- **`publications.js`**: The periodical series records in `data/series/` (`publicationsFromSeries` in `lib/publications.ts`): title, description (the body) and cover. Issues are not listed here — they are documents whose library row has a Series and IssueMonth, joined at render time by `lib/publications.ts`

These data files are available globally in all templates as `ia`, `links` and `publications` objects, each keyed by its JSON file name.

**Shared vocabularies**: `taxonomy/*.json` holds the vocabularies the site and the importer share: product types, doc types, topics, each product type's styles, film, lens mounts, and the importer's rules for identifying a product type and doc type (and for some, the author) from a filename or folder. The makes (with the aliases the importer identifies them by) and the series are records in `data/makes/` and `data/series/`; `lib/build/taxonomy.ts` adds the series to the taxonomy as `series`. `lib/schemas/taxonomy.ts` defines their format with Zod and checks the files against each other. `site/_data/taxonomy.js` validates them at build time, so a bad file fails the build. After changing a schema, run `npx tsx bin/export-taxonomy-schemas.ts` to rewrite `taxonomy/schemas/*.schema.json`, which the importer (Python) validates against (`make.schema.json` and `series.schema.json` are a make or series record's frontmatter). A test fails while those files are out of date.

`npx tsx bin/check-links.ts` (run in CI) checks that every product's links exist and every redirect goes to a page the site builds, and warns about published documents that no product, publication or the Library lists, and links that no product lists. A document listing a product with no record fails the build.

A missing thumbnail doesn't fail the build: it logs a warning and the page shows `site/static/img/file-placeholder.svg` (see `lib/thumbnails.ts`).

**Redirects**: when a page moves, add its old and new URL to `site/_data/redirects.json`. `site/redirects.11ty.js` writes a page at the old URL that refreshes to the new one (`lib/redirects.ts`). The sitemap leaves these pages out. A redirect from a PDF the site used to host is written with a slash after it (`/files/canon/x.pdf/`): GitHub Pages sends `/files/canon/x.pdf` there. `check-links` fails on a redirect to a page that's gone, so when a document is withdrawn, point its redirects at what replaced it.

**Page not found**: `site/notFound.11ty.tsx` writes `/404.html` (`lib/notFound.ts`), which GitHub Pages shows at any address with nothing at it.

**Content index**: `site/contentIndex.11ty.js` publishes `/admin/content-index.json`, a summary of every product type, the styles, film and mounts products can have, make, product, document (with its products, and `library: true` when the Library lists it), link and publication built by `lib/contentIndex.ts` from the catalog. The admin uses it to search content without reading hundreds of files from GitHub.

**Search** (`lib/search/`): runs in the browser, with no server. `site/searchIndex.11ty.js` publishes `/search/index.json` (`searchIndex.ts`: every make, product and document with the labels the filters show), and `site/searchScript.11ty.js` bundles `main.ts` with esbuild (`lib/build/bundle.ts`) into `/static/js/search.js`, which every page loads; the index is only downloaded once a search box is used. `match.ts` compares typed words with names (ignoring punctuation and accents, with near misspellings only when nothing else matches), `search.ts` ranks makes, products and documents, `filters.ts` holds the results page's filters and sort order (kept in its address, e.g. `/search/?q=nikon&type=lenses`; choosing a style, film or mount shows only products, since a document can cover several; with nothing typed they name the page, and `searchUrl()` makes a link to one), and `suggestions.ts` and `resultsPage.ts` draw them. `components/SearchBox.tsx` is in the header of every page but the home page, which has a larger one in its banner. Add text to the page with `el()` (`dom.ts`), never as HTML, as it includes what the visitor typed.

### Build Configuration

- **`eleventy.config.js`**: Custom extensions for TSX/SCSS compilation using tsx and sass packages
- **`tsconfig.json`**: JSX configuration with `jsx-async-runtime` for async component rendering
- Output directory: `_site/` (default Eleventy output)
- **`SITE_ENV=beta`** builds the beta (`isBeta()` in `lib/build/siteEnv.ts`): robots.txt blocks everything, every page has `noindex` and a Beta banner linking to the live site, and there is no admin, content index or "Edit this page" link. Unset builds the live site; any other value fails the build. Pushing to the `beta` branch deploys it to beta.repaircameras.org (`.github/workflows/deploy-beta.yml`)

### Shared Library (`lib/`)

- Type definitions: `lib/types/` — `File.ts`, `Link.ts`, `PageMetadata.ts`, `ImageMetadata.ts`, `itemPage.ts`
- Data file schemas: `lib/schemas/` — `records.ts`, `taxonomy.ts`, `iaEntry.ts`, `link.ts`, plus `parseEntry.ts` for validating a file with a helpful error
- `lib/frontmatter.ts` — generic YAML frontmatter parse/stringify; `lib/recordFiles.ts` — reads and writes one make, product or series record as text (the admin's saves; every record round-trips unchanged)
- `lib/contentIndex.ts` — the admin's content index (product types, makes, products, files with their products, links, publications), built from the catalog
- `lib/productSpecs.ts` — checks a product's styles, film, mounts, focal length and aperture against the taxonomy and its product type (a bad one fails the build), and that `specsChecked` only explains blank ones
- `lib/slug.ts` — slugs (the importer's `site_records.slugify` ports it)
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
- **Editors**: `useReducer` with a reducer file per editor (`productEditorReducer.ts`, `makeEditorReducer.ts`), each with a `buildAndValidate()` using the record schemas; `useRecordLoader()` loads the record from the draft. Editors work out the `FileChange`s a save writes and hand them to `saveChanges()`; `useUnsavedEdits()` guards unsaved changes
- **GitHub service layer**: `github.ts` (Git tree API, reading files from a `ContentSource`, and `commitToBranch()`), `github-content.ts` (reading make, product and series records and links, and the changes a save writes)
- **Who owns what**: the admin edits make and product records (`data/`), links, and publications (the title, description and cover of a periodical's series record). Makes, products and series are created by the importer or by hand, and documents (their details and which products list them) belong to the library, so the admin only shows them. A record's id is its path and its page's URL, so renaming a make or model never moves anything
- **Path alias**: `@shared/*` maps to `../lib/*` (configured in both `tsconfig.json` and `vite.config.ts`)
- **Page tests** use `renderRoutes()` and `fakeDraft()` from `src/test-utils.tsx`, mocking `useDraft()` to check what was saved

#### Structure

```
admin/src/
├── components/       # Reusable UI (AliasesEditor, ProductSpecsEditor, ResourcePicker, LinkCreator, ThumbnailInput, TroubleshootingEditor, ContentTabs, EditorMessages, LeaveConfirmation)
├── content/          # Content index provider, product search, slug checks
├── drafts/           # Draft provider, storage, pull request summary, DraftBar
├── hooks/            # useAuth, useUnsavedEdits
├── pages/            # ProductList, MakeEditor, ProductEditor, FileEditor (read-only), ResourceList, LinkEditor, PublicationEditor + reducers + loader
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

- `/products` — Searchable list of makes and their products (the home page)
- `/products/{make}` — Edit a make: name, other names, description; lists its products by type
- `/products/{make}/{model}` — Edit a product: model, product type, other names, specs (styles, film, mounts, focal length and aperture, as far as its type has them; changing the type removes the rest on saving; a spec that was looked up and left blank says why), description, links, troubleshooting; lists the documents that cover it and those related to it
- `/files`, `/files/{id}` — Search and view documents: details, where they are on the archive, and the products listing them (corrected in the library app)
- `/cameras/*`, `/lenses/*` — the old addresses, sent to `/products`
- `/links`, `/links/{id}` — Search and edit links
- `/publications`, `/publications/{id}` — Edit publications: the title, description and cover in their series record (`data/series/{id}.md`); issues are set in the library app

## Adding New Content

### Adding a product

The importer creates products. In the library app, a row's `Products` and `RelatedProducts` hold ids, or proposals `(Make, Model, product-type)` for products with no record; confirming the row writes `data/products/{make}/{model}.md` for each proposal (and `data/makes/{make}.md` for a new make) and swaps in its id. The app's "Add a product" panel writes one straight away. Add a description to the new record's body when committing it. A row has no make, model or type of its own: the first product in `Products` names the document (issues and lessons have none), and a product's type lives in its record: the app's type menu on a product reclassifies it, and Edit beside it changes its styles, film, mounts, focal length and aperture (see `importer/README.md`, "Which pages list a document").

### Adding files

Documents come from the importer (`importer/`): it uploads them to the Internet Archive and records them in `importer/library.json`, which the site reads. One about no product (a book on bellows, a table of lens serial numbers) is confirmed with an empty Products and its own title and description, and goes in the Library (`/library/`); its DocType still says what it is (`book`, `reference`, `report` and the rest). Their thumbnails come from their covers, `site/_data/covers/{id}.jpg`, or `site/_data/ia/{id}.jpg` until they have one; without either the site shows a placeholder.

### Adding a publication issue

Publications (e.g. SPT Journal) are the periodical series in `data/series/`, runs of issues hosted on the Internet Archive. An issue is a library row with DocType `issue`, the series as its `Series`, and `IssueMonth` (`YYYY-MM`, which sets the year group and the sort order) and `IssueLabel` (shown under the year heading), set in the library app. `site/publications/index.md` lists the publications at `/publications/`, and `site/publications/publications.11ty.tsx` renders each one at `/publications/{id}/` with its issues grouped by year.

A publication's title, description (its record's body) and `cover` (the id of the issue whose thumbnail represents it; the first issue otherwise) are edited at `/admin/publications/{id}`, which leaves the record's importer fields alone. A new series needs those fields, so it's added as a record by hand, not in the admin.

### Files shared by contributors

*Out of date on this branch: this describes the admin's descriptor-based flow, which phase 3 replaces (issues now come from library rows with IssueMonth/IssueLabel; submissions become a queue of URLs).*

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
3. List its id in a product record's `relatedLinks` (or add the link from the product's page in the admin, which does all three)

## Importer (`importer/`)

`importer/` is the Python pipeline that ingests camera-repair PDFs, tracks them in
`importer/library.json` (which the site reads), uploads them to the Internet Archive
and fetches each one's thumbnail into `site/_data/ia/`. Linking checks a row's
`Products` and `RelatedProducts` against `data/products/`, since a missing record fails the build. It's its own uv project with its own
[CLAUDE.md](importer/CLAUDE.md) and [README](importer/README.md): read those before
touching it, and run its commands from `importer/` (`uv sync`, `uv run pytest`).
Its Claude skills, `/identify`, `/quick-identify` and `/identify-products` (which fills in products' missing specs), are in `.claude/skills/` here
at the root so they load from a session started at the repo root.

Its PDFs live at the repo root in `raw-files/` and `processed-files/` — 60+ GB,
gitignored, local only. Never commit them, and keep Eleventy's input to `site/` so the
build never walks them.

## Testing

- **Every feature must have tests.** Write unit tests for all new functionality — reducers, services, components, and utilities.
- Admin unit tests use **Vitest** with **@testing-library/react** and **@testing-library/user-event**
- Test files live alongside source files with `.test.ts` / `.test.tsx` suffix. `lib/` and `components/` (the site's own TSX, rendered with `jsxToString`) are tested by the admin's Vitest too
- Mock external services (GitHub API, config) using `vi.mock()`
- Run tests with `npm run admin:test` or `cd admin && npx vitest run`
- Run the TypeScript check (`cd admin && npx tsc --noEmit`) and ensure the site builds (`npm run build`) after changes

## Notes

- The site uses GFDL license
- Thumbnails are resized automatically at build time
- Static images in `site/static/img/` are copied to output
