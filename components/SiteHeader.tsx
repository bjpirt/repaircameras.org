import { MAKES_URL } from "../lib/catalog";
import { LIBRARY_URL } from "../lib/library";
import { SearchBox } from "./SearchBox";

const LINKS = [
  // The product types on the home page (HomeSections.tsx)
  { label: "Browse", url: "/#browse" },
  { label: "Makes A–Z", url: MAKES_URL },
  { label: "Publications", url: "/publications/" },
  { label: "Library", url: LIBRARY_URL },
  { label: "Contribute", url: "/contributing/" },
];

// The top of every page. The home page has a larger search box in its banner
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
      {url === "/" ? undefined : <SearchBox />}
    </header>
  );
}
