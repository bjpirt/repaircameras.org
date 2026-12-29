import type { BrowseFilter } from "../lib/browse";

// The filters and sort order of a page's ProductSections. They need the script
// (lib/listFilter/), so they're hidden until it shows them
export function ListFilters({ filters }: { filters: BrowseFilter[] }) {
  if (filters.length === 0) return <></>;
  return (
    <details class="searchFilters" data-list-filters hidden>
      <summary>Filters</summary>
      {filters.map(({ key, heading, options }) => (
        <fieldset>
          <legend>{heading}</legend>
          <div class="searchChoices">
            {options.map((o) => (
              <label>
                <input type="checkbox" name={key} value={o.value} autocomplete="off" />
                <span>{o.label}</span>
                <span class="searchCount">{String(o.count)}</span>
              </label>
            ))}
          </div>
        </fieldset>
      ))}
    </details>
  );
}

export function ListSort({ orders }: { orders: [string, string] }) {
  return (
    <div class="listSort" role="group" aria-label="Sort" data-list-sort hidden>
      {orders.map((label, i) => (
        <button type="button" aria-pressed={i === 0 ? "true" : "false"}>
          {label}
        </button>
      ))}
    </div>
  );
}
