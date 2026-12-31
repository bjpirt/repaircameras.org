import { MAKES_URL } from "../lib/catalog";
import { LIBRARY_URL } from "../lib/library";
import { NOT_FOUND_URL } from "../lib/notFound";
import { SearchBox } from "./SearchBox";

const LINKS = [
  // The product types on the home page (HomeSections.tsx)
  { label: "Browse", url: "/#browse" },
  { label: "Makes A–Z", url: MAKES_URL },
  { label: "Publications", url: "/publications/" },
  { label: "Library", url: LIBRARY_URL },
  { label: "Contribute", url: "/contributing/" },
];

// These have a larger search box of their own
const OWN_SEARCH = ["/", NOT_FOUND_URL];

// The top of every page
export function SiteHeader({ url }: { url: string }) {
  return (
    <header>
      <a class="siteName" href="/">
        🛠️ 📷 Repair Cameras
      </a>
      <nav aria-label="Main">
        <ul>
          {LINKS.map((link) => (
            <li>
              <a href={link.url} aria-current={link.url === url ? "page" : undefined}>
                {link.label}
              </a>
            </li>
          ))}
        </ul>
      </nav>
      {OWN_SEARCH.includes(url) ? undefined : <SearchBox />}
    </header>
  );
}
