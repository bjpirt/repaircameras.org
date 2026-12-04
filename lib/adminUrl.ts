import type { Page } from "./types/PageMetadata";

// The admin's routes mirror the site's, so /cameras/nikon/fe/ is edited at
// /admin/cameras/nikon/fe
export const adminUrlFor = (page: Page): string => `/admin${page.url.replace(/\/$/, "")}`;
