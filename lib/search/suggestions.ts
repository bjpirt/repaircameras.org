import { el, plural } from "./dom";
import type { Searcher } from "./search";
import { SEARCH_URL, type SearchIndex } from "./searchIndex";

const MAKES = 2;
const PRODUCTS = 6;
const DOCUMENTS = 4;

type Loaded = { index: SearchIndex; searcher: Searcher };

// Suggestions under a search box as it's typed in, following the ARIA combobox
// pattern: the arrow keys move through them while the box keeps the focus.
// Without this script the box is a plain form that goes to the results page.
export function addSuggestions(form: HTMLFormElement, load: () => Promise<Loaded>): void {
  const input = form.querySelector<HTMLInputElement>("input[name=q]")!;
  const listId = `${input.id}-suggestions`;
  const panel = el("div", { class: "searchSuggestions", id: listId, role: "listbox", "aria-label": "Suggestions" });
  panel.hidden = true;
  form.append(panel);
  input.setAttribute("role", "combobox");
  input.setAttribute("aria-autocomplete", "list");
  input.setAttribute("aria-expanded", "false");
  input.setAttribute("aria-controls", listId);

  let options: HTMLAnchorElement[] = [];
  let active = -1;

  const setActive = (at: number) => {
    active = at;
    options.forEach((option, i) => option.setAttribute("aria-selected", String(i === at)));
    if (at >= 0) {
      input.setAttribute("aria-activedescendant", options[at].id);
      options[at].scrollIntoView?.({ block: "nearest" });
    } else input.removeAttribute("aria-activedescendant");
  };
  const close = () => {
    panel.hidden = true;
    input.setAttribute("aria-expanded", "false");
    setActive(-1);
  };

  const option = (url: string, name: string, detail: string) => {
    const link = el(
      "a",
      { href: url, role: "option", tabindex: "-1", id: `${listId}-${options.length}`, "aria-selected": "false" },
      el("span", { class: "searchName" }, name),
      el("span", { class: "searchDetail" }, detail),
    );
    options.push(link);
    return link;
  };
  const group = (heading: string, links: HTMLElement[]) =>
    links.length > 0 &&
    el(
      "div",
      { role: "group", "aria-label": heading },
      el("p", { class: "searchHeading", "aria-hidden": "true" }, heading),
      ...links,
    );

  const show = ({ index, searcher }: Loaded) => {
    const query = input.value.trim();
    if (!query) return close();
    const { makes, products, documents, misspelled } = searcher.search(query);
    options = [];
    const total = makes.length + products.length + documents.length;
    const contents = [
      misspelled && total > 0 && el("p", { class: "searchHeading" }, "Nothing matches exactly. Did you mean:"),
      group("Makes", makes.slice(0, MAKES).map((m) => option(m.url, m.name, plural(m.products, "product")))),
      group(
        "Products",
        products
          .slice(0, PRODUCTS)
          .map((p) => option(p.url, `${p.make} ${p.model}`, plural(p.documents, "document"))),
      ),
      group(
        "Documents",
        documents.slice(0, DOCUMENTS).map((d) => option(d.url, d.title, index.docTypes[d.docType] ?? "")),
      ),
      total > 0
        ? option(`${SEARCH_URL}?q=${encodeURIComponent(query)}`, `See all ${plural(total, "result")}`, "")
        : el("p", { class: "searchHeading" }, "Nothing found"),
    ];
    panel.replaceChildren(...contents.filter((c) => c !== false));
    panel.hidden = false;
    input.setAttribute("aria-expanded", "true");
    setActive(-1);
  };

  const update = async () => {
    try {
      const loaded = await load();
      // The box may have been left while the index loaded
      if (document.activeElement === input) show(loaded);
    } catch {
      // The form still works: the results page explains the problem
      close();
    }
  };

  // Loaded when the box is first used, so other visits don't download it
  input.addEventListener("focus", () => void load().catch(() => undefined));
  input.addEventListener("input", () => void update());
  input.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !panel.hidden) {
      event.preventDefault();
      close();
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (panel.hidden) return void update();
      if (options.length === 0) return;
      const step = event.key === "ArrowDown" ? 1 : -1;
      // From the box, up goes to the last one and down to the first
      setActive(active < 0 && step < 0 ? options.length - 1 : (active + step + options.length) % options.length);
    } else if (event.key === "Enter" && active >= 0) {
      event.preventDefault();
      options[active].click();
    }
  });
  form.addEventListener("focusout", (event) => {
    if (!form.contains(event.relatedTarget as Node | null)) close();
  });
  // Keeps the focus in the box while a suggestion is clicked
  panel.addEventListener("mousedown", (event) => event.preventDefault());

  let opening = false;
  form.addEventListener("submit", (event) => {
    if (!input.value.trim()) return;
    // A product named in full opens its own page
    event.preventDefault();
    if (opening) return;
    opening = true;
    const typed = input.value;
    load()
      .then(({ searcher }) => searcher.exactProduct(typed))
      .catch(() => undefined)
      .then((url) => {
        opening = false;
        window.location.assign(url ?? `${SEARCH_URL}?q=${encodeURIComponent(typed.trim())}`);
      });
  });
}
