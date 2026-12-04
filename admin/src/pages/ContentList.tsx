import { useState } from "react";
import { Link, NavLink } from "react-router";
import { SECTION_LABELS, SECTIONS, type Section } from "@shared/sections";
import { useContentIndex } from "../content/ContentIndexContext";
import { searchSection } from "../content/search";
import "./ContentList.css";

// Every manufacturer and model in a section, searchable, with links to edit
// them or add new ones. Built from the content index, so it reflects the last
// deploy; changes in the draft show in the draft bar.
export default function ContentList({ section }: { section: Section }) {
  const contentIndex = useContentIndex();
  const [query, setQuery] = useState("");
  const labels = SECTION_LABELS[section];

  return (
    <div className="content-list">
      <div className="content-list-header">
        <nav className="content-tabs" aria-label="Sections">
          {SECTIONS.map((s) => (
            <NavLink key={s} to={`/${s}`} className="content-tab">
              {SECTION_LABELS[s].pluralTitle}
            </NavLink>
          ))}
        </nav>
        <div className="content-list-actions">
          <Link to={`/${section}/new`} className="btn-primary">
            New {labels.singular}
          </Link>
          <Link to={`/manufacturers/new?section=${section}`} className="btn-secondary">
            New manufacturer
          </Link>
        </div>
      </div>

      <input
        type="search"
        className="content-filter"
        aria-label={`Search ${labels.pluralTitle.toLowerCase()}`}
        placeholder={`Search ${labels.pluralTitle.toLowerCase()} by manufacturer, model or other name...`}
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />

      {contentIndex.status === "loading" && <div className="loading">Loading {labels.pluralTitle.toLowerCase()}...</div>}
      {contentIndex.status === "error" && <div className="save-error">{contentIndex.message}</div>}
      {contentIndex.status === "ready" && (
        <Results
          groups={searchSection(contentIndex.index.manufacturers, contentIndex.index.items, section, query)}
          section={section}
        />
      )}
    </div>
  );
}

function Results({ groups, section }: { groups: ReturnType<typeof searchSection>; section: Section }) {
  if (groups.length === 0) return <p className="content-empty">Nothing matches your search.</p>;

  return (
    <>
      {groups.map(({ manufacturer, items }) => (
        <section key={manufacturer.slug} className="content-group">
          <h3 className="content-group-name">
            <Link to={`/${section}/${manufacturer.slug}`}>{manufacturer.name}</Link>
          </h3>
          <div className="content-cards">
            {items.map((item) => (
              <Link key={item.slug} to={`/${section}/${item.manufacturerSlug}/${item.slug}`} className="content-card">
                <span className="content-card-title">{item.model}</span>
                {item.aliases.length > 0 && <span className="content-card-aliases">{item.aliases.join(", ")}</span>}
              </Link>
            ))}
          </div>
        </section>
      ))}
    </>
  );
}
