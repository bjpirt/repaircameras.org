import { Page } from "../lib/types/PageMetadata";
import { adminUrlFor } from "../lib/adminUrl";

export function EditPageLink({ page }: { page: Page }) {
  return (
    // nofollow: the admin is for editors, so search engines needn't crawl it
    <a href={adminUrlFor(page)} class="edit-page-link" rel="nofollow">
      &#x270E; Edit this page
    </a>
  );
}
