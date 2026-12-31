import { matchWord, prepare, queryWords } from "../search/match";

// Narrows every list on a make's page as you type (components/MakeProducts.tsx).
// The lists start with their most documented products, the rest hidden; a
// filter finds those too

export const MAKE_FILTER_SCRIPT_URL = "/static/js/make-filter.js";

export function startMakeFilter(): void {
  const form = document.querySelector<HTMLFormElement>("[data-make-filter]");
  if (!form) return;
  const input = form.querySelector("input")!;
  const status = form.querySelector<HTMLElement>("[role=status]")!;

  const items = [...document.querySelectorAll<HTMLElement>("[data-names]")].map((element) => ({
    element,
    // A product with two styles is listed twice, and counts once
    id: element.querySelector("a")!.getAttribute("href"),
    names: prepare(element.dataset.names!),
    extra: element.hidden,
  }));
  const total = new Set(items.map((i) => i.id)).size;
  const sections = [...document.querySelectorAll<HTMLElement>("[data-make-section]")];
  const alls = document.querySelectorAll<HTMLElement>("[data-make-all]");
  const notes = document.querySelectorAll<HTMLElement>("[data-make-nav], .makeHeading .searchCount");

  const filter = () => {
    const words = queryWords(input.value);
    const filtering = words.length > 0;
    for (const { element, names, extra } of items) {
      element.hidden = filtering ? !words.every((word) => matchWord(names, word) > 0) : extra;
    }
    // Headings with nothing under them, their counts, and links to them all
    for (const section of sections) section.hidden = !section.querySelector("[data-names]:not([hidden])");
    for (const element of [...alls, ...notes]) element.hidden = filtering;
    const found = new Set(items.filter((i) => !i.element.hidden).map((i) => i.id)).size;
    status.textContent = filtering ? `${found} of ${total} products` : "";
  };

  input.addEventListener("input", filter);
  form.addEventListener("submit", (event) => event.preventDefault());
  form.hidden = false;
  // The browser may have kept what was typed when coming back to the page
  filter();
}
