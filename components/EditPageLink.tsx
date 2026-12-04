import { Page } from "../lib/types/PageMetadata";
import { adminUrlFor } from "../lib/adminUrl";

export function EditPageLink({ page }: { page: Page }) {
  return (
    <a href={adminUrlFor(page)} class="edit-page-link">
      &#x270E; Edit this page
    </a>
  );
}
