// Filters and sorts the products on a style or mount page (ProductSections and
// ListFilters). The page arrives with them all, in its first order; the choices
// are kept in its address: /film-cameras/styles/slr/?film=120&sort=2

export const LIST_FILTER_SCRIPT_URL = "/static/js/list-filter.js";

const KEYS = ["make", "film", "mount"] as const;
type Key = (typeof KEYS)[number];

const values = (item: HTMLElement, key: Key) => (item.dataset[key] ?? "").split(" ");

export function startListFilter(): void {
  const list = document.querySelector<HTMLElement>("[data-list]");
  if (!list) return;
  const filters = document.querySelector<HTMLDetailsElement>("[data-list-filters]");
  const sort = document.querySelector<HTMLElement>("[data-list-sort]");
  const status = document.querySelector<HTMLElement>("[data-list-status]");
  const boxes = [...(filters?.querySelectorAll<HTMLInputElement>("input[type=checkbox]") ?? [])];
  const buttons = [...(sort?.querySelectorAll("button") ?? [])];

  const sections = [...list.querySelectorAll<HTMLElement>("section")].map((element) => ({
    element,
    items: [...element.querySelectorAll<HTMLElement>("li")],
  }));
  const items = sections.flatMap((s) => s.items);

  const params = new URLSearchParams(window.location.search);
  for (const box of boxes) box.checked = params.getAll(box.name).includes(box.value);
  let second = params.get("sort") === "2" && buttons.length > 1;

  const chosen = (key: Key) => boxes.filter((b) => b.name === key && b.checked).map((b) => b.value);
  const passes = (item: HTMLElement, except?: Key) =>
    KEYS.every((key) => {
      const wanted = chosen(key);
      return key === except || wanted.length === 0 || wanted.some((v) => values(item, key).includes(v));
    });
  // A lens under two headings is one lens
  const countOf = (found: HTMLElement[]) => new Set(found.map((item) => item.dataset.id)).size;

  const filter = () => {
    for (const { element, items } of sections) {
      for (const item of items) item.hidden = !passes(item);
      const shown = items.filter((item) => !item.hidden).length;
      element.hidden = shown === 0;
      element.querySelector("[data-count]")!.textContent = String(shown);
    }
    // How many each value would show, whatever else its filter has chosen
    for (const box of boxes) {
      const key = box.name as Key;
      const count = countOf(items.filter((i) => passes(i, key) && values(i, key).includes(box.value)));
      const label = box.closest("label")!;
      label.querySelector(".searchCount")!.textContent = String(count);
      label.hidden = count === 0 && !box.checked;
    }
    if (status) {
      const some = boxes.some((b) => b.checked);
      status.textContent = some ? `Showing ${countOf(items.filter((i) => !i.hidden))} of ${countOf(items)}` : "";
    }
  };

  const order = () => {
    const place = <T,>(all: T[], element: (item: T) => HTMLElement) =>
      second ? [...all].sort((a, b) => Number(element(a).dataset.second) - Number(element(b).dataset.second)) : all;
    list.append(...place(sections, (s) => s.element).map((s) => s.element));
    for (const { element, items } of sections) element.querySelector("ul")!.append(...place(items, (i) => i));
    buttons.forEach((button, i) => button.setAttribute("aria-pressed", String(i === Number(second))));
  };

  const remember = () => {
    const next = new URLSearchParams();
    for (const box of boxes) if (box.checked) next.append(box.name, box.value);
    if (second) next.set("sort", "2");
    const text = next.toString();
    window.history.replaceState(null, "", window.location.pathname + (text ? `?${text}` : ""));
  };

  filters?.addEventListener("change", () => {
    filter();
    remember();
  });
  buttons.forEach((button, i) =>
    button.addEventListener("click", () => {
      second = i === 1;
      order();
      remember();
    }),
  );

  filter();
  if (second) order();
  if (filters) {
    // Folded away on a phone, where they'd push the products off the screen
    filters.open = !(window.matchMedia?.("(max-width: 800px)").matches ?? false);
    filters.hidden = false;
  }
  if (sort) sort.hidden = false;
}
