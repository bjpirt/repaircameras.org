import { useState } from "react";
import { Link } from "react-router";
import { useContentIndex } from "../content/ContentIndexContext";
import ContentTabs from "../components/ContentTabs";
import "./ContentList.css";

const MAX_SHOWN = 200;

const KINDS = {
  files: { title: "files", hint: "Search files by title..." },
  links: { title: "links", hint: "Search links by title..." },
  publications: { title: "publications", hint: "Search publications by title..." },
};

// A searchable list of the site's Internet Archive files, external links or
// publications
export default function ResourceList({ kind }: { kind: keyof typeof KINDS }) {
  const contentIndex = useContentIndex();
  const [query, setQuery] = useState("");
  const { title, hint } = KINDS[kind];

  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const matching =
    contentIndex.status === "ready"
      ? contentIndex.index[kind].filter((resource) =>
          words.every((word) => `${resource.title} ${resource.id}`.toLowerCase().includes(word)),
        )
      : [];

  return (
    <div className="content-list">
      <div className="content-list-header">
        <ContentTabs />
        {kind === "files" && (
          <p className="content-list-note">Files come from the library: new ones arrive as they're published.</p>
        )}
        {kind === "publications" && (
          <div className="content-list-actions">
            <Link to="/publications/new" className="btn-primary">
              New publication
            </Link>
          </div>
        )}
      </div>

      <input
        type="search"
        className="content-filter"
        aria-label={`Search ${title}`}
        placeholder={hint}
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />

      {contentIndex.status === "loading" && <div className="loading">Loading {title}...</div>}
      {contentIndex.status === "error" && <div className="save-error">{contentIndex.message}</div>}
      {contentIndex.status === "ready" &&
        (matching.length === 0 ? (
          <p className="content-empty">Nothing matches your search.</p>
        ) : (
          <>
            <ul className="resource-list">
              {matching.slice(0, MAX_SHOWN).map((resource) => (
                <li key={resource.id}>
                  <Link to={`/${kind}/${resource.id}`}>{resource.title}</Link>
                </li>
              ))}
            </ul>
            {matching.length > MAX_SHOWN && (
              <p className="content-empty">
                Showing {MAX_SHOWN} of {matching.length}; search to narrow them down.
              </p>
            )}
          </>
        ))}
    </div>
  );
}
