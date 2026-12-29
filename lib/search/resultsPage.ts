import { el, plural } from "./dom";
import {
  applyFilters,
  describeSearch,
  hasFilters,
  noFilters,
  readState,
  writeState,
  type FilterGroup,
  type Show,
  type Sort,
} from "./filters";
import type { DocumentResult, MakeResult, ProductResult, Searcher } from "./search";
import type { SearchIndex } from "./searchIndex";
import { PLACEHOLDER_THUMBNAIL_URL } from "../thumbnails";

// Fewer when searching, so the documents aren't far below
const productsAtFirst = (query: string) => (query ? 10 : 50);
const DOCUMENTS_AT_FIRST = 12;
const MORE = 50;

const SHOW: [Show, string][] = [
  ["all", "Everything"],
  ["products", "Products only"],
  ["documents", "Documents only"],
];

// The results page (/search/): results for the address's query, narrowed in the
// page by filters that are kept in the address
export function showResults(root: HTMLElement, index: SearchIndex, searcher: Searcher): void {
  let state = readState(window.location.search);
  const results = searcher.search(state.query);
  let productsShown = productsAtFirst(state.query);
  let documentsShown = DOCUMENTS_AT_FIRST;
  // Folded away on a phone, where they'd push the results off the screen
  const narrow = window.matchMedia?.("(max-width: 800px)").matches ?? false;

  const change = (next: typeof state) => {
    state = next;
    productsShown = productsAtFirst(state.query);
    documentsShown = DOCUMENTS_AT_FIRST;
    window.history.replaceState(null, "", window.location.pathname + writeState(state));
    render();
  };

  const choice = (type: string, name: string, value: string, checked: boolean, label: string, count?: number) => {
    const input = el("input", { type, name, value });
    input.checked = checked;
    return el(
      "label",
      {},
      input,
      el("span", {}, label),
      count !== undefined && el("span", { class: "searchCount" }, count.toLocaleString("en")),
    );
  };
  const fieldset = (heading: string, ...choices: HTMLElement[]) =>
    el("fieldset", {}, el("legend", {}, heading), el("div", { class: "searchChoices" }, ...choices));

  const filterGroup = ({ key, heading, options }: FilterGroup) =>
    fieldset(heading, ...options.map((o) => choice("checkbox", key, o.value, o.chosen, o.label, o.count)));

  const sortMenu = (lenses: boolean) => {
    const orders: [Sort | "", string][] = [
      ["", state.query ? "Best match" : "Most documented"],
      ["name", "A–Z"],
      ...(lenses || state.sort === "focal-length" ? [["focal-length", "Focal length"] as [Sort, string]] : []),
    ];
    const select = el("select", { name: "sort" }, ...orders.map(([value, label]) => el("option", { value }, label)));
    select.value = state.sort ?? "";
    return el("label", { class: "searchSort" }, "Sort ", select);
  };

  const makeRow = (m: MakeResult) =>
    el(
      "a",
      { class: "searchRow", href: m.url },
      el("b", {}, m.name),
      el("span", { class: "searchCount" }, plural(m.products, "product")),
    );
  const productRow = (p: ProductResult) =>
    el(
      "a",
      { class: "searchRow", href: p.url },
      el("span", {}, el("b", {}, `${p.make} ${p.model}`), " ", el("span", { class: "searchDetail" }, index.types[p.type])),
      el("span", { class: "searchCount" }, plural(p.documents, "document")),
    );
  const documentCard = (d: DocumentResult) =>
    el(
      "a",
      { class: "searchCard", href: d.url },
      el("span", { class: "searchCover" }, el("img", { src: d.thumbnail ?? PLACEHOLDER_THUMBNAIL_URL, alt: "", loading: "lazy" })),
      el("span", {}, d.title),
      el("span", { class: "searchCount" }, [index.docTypes[d.docType], d.author].filter(Boolean).join(" · ")),
    );

  const more = (kind: "products" | "documents", left: number) =>
    left > 0 && el("button", { type: "button", class: "searchMore", "data-more": kind }, `Show ${Math.min(left, MORE)} more`);

  const section = (heading: string, count: number, ...contents: (HTMLElement | false)[]) =>
    count > 0 &&
    el("section", { "data-kind": heading.toLowerCase() }, el("h3", {}, heading, " ", el("span", { class: "searchCount" }, count.toLocaleString("en"))), ...contents);

  function render() {
    const { makes, products, documents, groups, lenses } = applyFilters(results, state, index);
    const total = makes.length + products.length + documents.length;
    const { title, description } = describeSearch(state, index);
    document.title = `Repair Cameras | ${title}`;

    const open = root.querySelector("details")?.open ?? !narrow;
    const filters = el(
      "details",
      { class: "searchFilters", open: open ? "" : undefined },
      el("summary", {}, "Filters"),
      fieldset("Show", ...SHOW.map(([value, label]) => choice("radio", "show", value, state.show === value, label))),
      ...groups.map(filterGroup),
      hasFilters(state) && el("button", { type: "button", class: "searchMore", "data-clear": "" }, "Clear filters"),
    );
    const found = el(
      "div",
      { class: "searchResults" },
      results.misspelled && total > 0 && el("p", {}, "Nothing matches exactly, so these are for similar names."),
      total === 0 &&
        el(
          "p",
          {},
          hasFilters(state)
            ? "Nothing matches with these filters."
            : "Nothing found. Try fewer words, or only the make or the model. ",
          !hasFilters(state) && el("a", { href: "/products/" }, "Browse all the makes"),
        ),
      section("Makes", makes.length, el("div", { class: "searchList" }, ...makes.map(makeRow))),
      section(
        "Products",
        products.length,
        el("div", { class: "searchList" }, ...products.slice(0, productsShown).map(productRow)),
        more("products", products.length - productsShown),
      ),
      section(
        "Documents",
        documents.length,
        el("div", { class: "searchCards" }, ...documents.slice(0, documentsShown).map(documentCard)),
        more("documents", documents.length - documentsShown),
      ),
    );

    // Drawing the page again mustn't lose the reader's place in the filters
    const focused = root.contains(document.activeElement) ? (document.activeElement as HTMLInputElement | HTMLSelectElement) : undefined;
    const scrolled = new Map(
      [...root.querySelectorAll("fieldset")].map((f) => [
        f.querySelector("legend")!.textContent,
        f.querySelector(".searchChoices")!.scrollTop,
      ]),
    );
    const page = [
      el("h2", {}, title),
      description && el("p", {}, description),
      el(
        "div",
        { class: "searchSummary" },
        el("p", { class: "searchCount", role: "status" }, plural(total, "result")),
        total > 1 && sortMenu(lenses),
      ),
      el("div", { class: "searchLayout" }, filters, found),
    ];
    root.replaceChildren(...page.filter((part) => part !== undefined && part !== ""));
    for (const f of root.querySelectorAll("fieldset")) {
      f.querySelector(".searchChoices")!.scrollTop = scrolled.get(f.querySelector("legend")!.textContent) ?? 0;
    }
    if (focused instanceof HTMLSelectElement) root.querySelector("select")?.focus();
    else if (focused?.name) {
      [...root.querySelectorAll<HTMLInputElement>("input")]
        .find((i) => i.name === focused.name && i.value === focused.value)
        ?.focus();
    }
  }

  root.addEventListener("change", (event) => {
    const input = event.target as HTMLInputElement;
    if (input.name === "sort") return change({ ...state, sort: (input.value as Sort) || undefined });
    if (input.name === "show") return change({ ...state, show: input.value as Show });
    const key = input.name as FilterGroup["key"];
    const others = state.chosen[key].filter((v) => v !== input.value);
    change({ ...state, chosen: { ...state.chosen, [key]: input.checked ? [...others, input.value] : others } });
  });
  root.addEventListener("click", (event) => {
    const button = (event.target as HTMLElement).closest("button");
    if (!button) return;
    if (button.dataset.clear !== undefined) {
      return change({ ...state, chosen: noFilters() });
    }
    const kind = button.dataset.more;
    // Focus goes to the first of the results that appear
    const from = kind === "products" ? productsShown : documentsShown;
    if (kind === "products") productsShown += MORE;
    else documentsShown += MORE;
    render();
    root.querySelectorAll<HTMLElement>(`[data-kind=${kind}] a`)[from]?.focus();
  });

  render();
}
