import { Page } from "../lib/types/PageMetadata";
import { adminUrlFor } from "../lib/adminUrl";
import { isBeta } from "../lib/build/siteEnv";

export function EditPageLink({ page }: { page: Page }) {
  // The beta has no admin to link to
  if (isBeta()) return undefined;

  return (
    // nofollow: the admin is for editors, so search engines needn't crawl it
    <a href={adminUrlFor(page)} class="edit-page-link" rel="nofollow">
      &#x270E; Edit this page
    </a>
  );
}
