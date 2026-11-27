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
npx playwright test     # Run e2e tests
```

## Architecture

### Content Structure

- **Site content**: `site/` directory
  - Camera pages: `site/cameras/{manufacturer}/{model}.md` - Markdown files with frontmatter
  - Manufacturer indexes: `site/cameras/{manufacturer}/index.md`
  - PDF manuals: `site/files/{manufacturer}/{filename}.pdf` - Service manuals, repair guides, parts catalogs
    - Organised in manufacturer subfolders (e.g., `site/files/pentax/pentax-mx-service-manual.pdf`)
    - Naming convention: `{manufacturer}-{model}-{document-type}.pdf`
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
relatedFiles:
  - pentax/pentax-mx-service-manual  # {manufacturer}/{filename} without .pdf
relatedLinks:
  - pentax-k1000-youtube      # ID from site/_data/links/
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
  - `ResourceLink.tsx` - Displays PDF/link thumbnails
  - `Breadcrumbs.tsx` - Navigation breadcrumbs

- **Component imports**: Use `@components/*` path alias (configured in tsconfig.json)

### Data Pipeline

The site uses Eleventy's global data system (`site/_data/`) to process PDFs and external links:

- **`files.js`**: Recursively scans `site/files/{manufacturer}/` subdirectories, extracts metadata (title, description) from PDF properties, generates thumbnails at build time, stores in `_site/img/thumbnails/`
- **`links.js`**: Reads JSON files from `site/_data/links/`, pairs with corresponding JPG thumbnails, processes images for display
- **`publications.js`**: Reads JSON files from `site/_data/publications/`, one per publication (e.g. a journal). Issues are not listed here — they are `site/_data/ia/` entries tagged with `publication` and `date`, joined at render time by `lib/publications.ts`

These data files are available globally in all templates as `files` and `links` objects. Files are keyed by `{manufacturer}/{filename}` (e.g., `pentax/pentax-mx-service-manual`). Links are keyed by filename without extension.

### Build Configuration

- **`eleventy.config.js`**: Custom extensions for TSX/SCSS compilation using tsx and sass packages
- **`tsconfig.json`**: JSX configuration with `jsx-async-runtime` for async component rendering
- Output directory: `_site/` (default Eleventy output)

### Shared Library (`lib/`)

- Type definitions: `lib/types/` — `File.ts`, `Link.ts`, `PageMetadata.ts`, `ImageMetadata.ts`, `cameraPage.ts`
- `lib/frontmatter.ts` — YAML frontmatter parse/stringify for camera markdown files
- Shared between site (via tsx at runtime) and admin (via `@shared/*` path alias)

### TypeScript

- No compilation step needed for site — tsx handles TypeScript at runtime
- Admin uses Vite with `tsc -b` type-checking before build

### Admin UI (`admin/`)

A React single-page app for managing site content via GitHub's API. Built with Vite, deployed to `/admin/`.

#### Architecture

- **React 19** with **React Router 7** for client-side routing
- **GitHub OAuth** authentication via Cloudflare Worker (`cloudflare-worker/`)
- Fork/PR workflow: changes are saved to a fork branch, then submitted as a pull request

#### Key Patterns

- **State management**: `useReducer` with dedicated reducer files (`editorReducer.ts`, `cameraEditorReducer.ts`). Each reducer has a companion `buildAndValidate()` function using Zod schemas
- **Data loading hooks**: `useTutorialLoader.ts`, `useCameraLoader.ts` — handle auto-resume from existing fork branches
- **GitHub service layer**: `github.ts` (shared Git tree API utilities), `github-camera.ts` (camera-specific operations)
- **Path alias**: `@shared/*` maps to `../lib/*` (configured in both `tsconfig.json` and `vite.config.ts`)

#### Structure

```
admin/src/
├── components/       # Reusable UI (PdfPicker, TroubleshootingEditor, LinkCreator, AnnotationEditor, PhotoManager)
├── hooks/            # useAuth
├── pages/            # Route components (TutorialList/Editor, CameraList/Editor, StepEditor) + reducers + loaders
├── services/         # GitHub API clients, image resize, frontmatter
├── App.tsx           # Routing & auth gate
├── config.ts         # Environment config (repo owner/name/branch, OAuth endpoints)
└── test-setup.ts     # Vitest setup (@testing-library/jest-dom)
```

#### Routes

- `/tutorials` — Tutorial list
- `/tutorials/new` — New tutorial editor
- `/tutorials/:id` — Edit existing tutorial
- `/cameras` — Camera page list
- `/cameras/new` — New camera page editor
- `/cameras/:manufacturer/:model` — Edit existing camera page

## Adding New Content

### Adding a camera page

1. Create `site/cameras/{manufacturer}/{model}.md` with proper frontmatter
2. Add any related PDF files to `site/files/{manufacturer}/` with descriptive filename (e.g., `site/files/pentax/pentax-mx-service-manual.pdf`)
3. Reference PDFs in frontmatter `relatedFiles` array using `{manufacturer}/{filename}` without extension (e.g., `pentax/pentax-mx-service-manual`)
4. PDF metadata (title/description) should be embedded in the PDF itself

### Adding a lens page

Lenses mirror cameras under `site/lenses/`, using the same `item.11ty.tsx` layout.

1. Create `site/lenses/{manufacturer}/{model}.md` with `tags: [lenses]`, `manufacturer`, `model` and `relatedArchives` etc.
2. If the manufacturer is new to lenses, add `site/lenses/{manufacturer}/index.md` with `tags: manufacturers`, `layout: manufacturerIndex.11ty.tsx`, `itemCollection: lenses` and `itemLabel: Lens`
3. Camera and lens manufacturer indexes share the `manufacturers` collection. Use `manufacturersUnder()` from `lib/manufacturers.ts` to separate them by URL prefix

### Adding PDF files

1. Place PDF in `site/files/{manufacturer}/` directory with a descriptive kebab-case filename
2. **Set PDF metadata properties** - the site reads and displays these:
   - **Title**: Displayed as the file title in the UI
   - **Subject**: Displayed as the file description
   - Use a PDF editor to set these properties (e.g., Preview on Mac: Tools → Show Inspector → Description tab)
3. Reference the PDF in camera pages using `relatedFiles` array with `{manufacturer}/{filename}` (no extension)
4. The build process automatically:
   - Extracts title/subject metadata from the PDF
   - Generates a thumbnail from the first page
   - Creates responsive thumbnail images
   - Makes the file available in templates via the global `files` object

### Adding a publication issue

Publications (e.g. SPT Journal) are runs of issues hosted on the Internet Archive. `site/publications/index.md` lists them all at `/publications/`, and `site/publications/publications.11ty.tsx` renders each one at `/publications/{id}/` with its issues grouped by year.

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

## Testing

- **Every feature must have tests.** Write unit tests for all new functionality — reducers, services, components, and utilities.
- Admin unit tests use **Vitest** with **@testing-library/react** and **@testing-library/user-event**
- Test files live alongside source files with `.test.ts` / `.test.tsx` suffix
- Mock external services (GitHub API, config) using `vi.mock()`
- Run tests with `npm run admin:test` or `cd admin && npx vitest run`
- Run the TypeScript check (`cd admin && npx tsc --noEmit`) and ensure the site builds (`npm run build`) after changes

## Notes

- The site uses GFDL license
- PDFs are passed through to output without processing
- Thumbnails are generated automatically on first build
- Static images in `site/static/img/` are copied to output
