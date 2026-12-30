import { describe, expect, it } from "vitest";
import { jsxToString } from "jsx-async-runtime";
import type { ProductPage } from "../lib/catalog";
import { startMakeFilter } from "../lib/makeFilter/makeFilter";
import type { MakeLayout, MakeList } from "../lib/makePage";
import { NO_THUMBNAIL } from "../lib/thumbnails";
import type IaFile from "../lib/types/IaFile";
import { FewProducts, ManyProducts } from "./MakeProducts";

const product = (model: string, extra: { aliases?: string[]; styles?: string[]; documents?: string[]; related?: string[] } = {}) =>
  ({
    url: `/products/nikon/${model.toLowerCase()}/`,
    product: { model, aliases: extra.aliases ?? [], styles: extra.styles },
    documents: extra.documents ?? [],
    related: extra.related ?? [],
  }) as unknown as ProductPage;
const layout = (lists: MakeList[]): MakeLayout => ({
  few: false,
  products: 15,
  documents: 3,
  sections: [{ id: "film-cameras", title: "Film cameras", url: "/film-cameras/nikon/", count: 15, lists }],
});
const slrs = [...Array.from({ length: 13 }, (_, i) => product(`F${i + 1}`)), product("Nikkormat FT", { aliases: ["Nikomat"] })];

const visible = () =>
  [...document.querySelectorAll("[data-names]")]
    .filter((e) => !e.closest("[hidden]"))
    .map((e) => e.querySelector("a")!.textContent);

describe("ManyProducts", () => {
  const show = async () => {
    document.body.innerHTML = await jsxToString(
      <ManyProducts
        make="Nikon"
        layout={layout([
          { id: "film-cameras-slr", style: "SLR", all: "/search/?style=slr", products: slrs },
          { id: "film-cameras-half-frame", style: "Half-frame", products: [product("F13"), product("S3M")] },
        ])}
      />,
    );
  };
  const type = (text: string) => {
    const input = document.querySelector("input")!;
    input.value = text;
    input.dispatchEvent(new Event("input"));
  };

  it("lists the first 12 of each style, linking to them all", async () => {
    await show();
    expect(visible()).toHaveLength(14);
    expect(document.querySelector("[data-make-all]")!.textContent).toBe("All 14");
    expect([...document.querySelectorAll("nav a")].map((a) => a.getAttribute("href"))).toEqual([
      "#film-cameras",
      "#film-cameras-slr",
      "#film-cameras-half-frame",
    ]);
    // Of no use until its script runs
    expect(document.querySelector("form")!.hidden).toBe(true);
  });

  it("filters every product by model or other name, including those not listed", async () => {
    await show();
    startMakeFilter();
    expect(document.querySelector("form")!.hidden).toBe(false);
    type("nikomat");
    expect(visible()).toEqual(["Nikkormat FT"]);
    expect(document.querySelector("#film-cameras-half-frame")!.hasAttribute("hidden")).toBe(true);
    expect(document.querySelector<HTMLElement>("[data-make-all]")!.hidden).toBe(true);
    expect(document.querySelector("[role=status]")!.textContent).toBe("1 of 15 products");

    // Listed under two styles, and counted once
    type("f13");
    expect(visible()).toEqual(["F13", "F13"]);
    expect(document.querySelector("[role=status]")!.textContent).toBe("1 of 15 products");

    type("zzz");
    expect(visible()).toEqual([]);
    type("");
    expect(visible()).toHaveLength(14);
    expect(document.querySelector("[role=status]")!.textContent).toBe("");
  });
});

describe("on a page about one type", () => {
  const show = async (lists: MakeList[]) => {
    const all = layout(lists);
    const alone = { ...all, sections: all.sections.map((s) => ({ ...s, url: undefined })) };
    document.body.innerHTML = await jsxToString(<ManyProducts make="Nikon" layout={alone} />);
  };

  it("leaves out the type's heading, and links to its styles", async () => {
    await show([
      { id: "film-cameras-slr", style: "SLR", products: slrs },
      { id: "film-cameras-tlr", style: "TLR", products: [product("T")] },
    ]);
    expect(document.querySelector("h3")).toBeNull();
    expect([...document.querySelectorAll("nav a")].map((a) => a.getAttribute("href"))).toEqual([
      "#film-cameras-slr",
      "#film-cameras-tlr",
    ]);
  });

  it("has no side links when the type isn't split, but still links to them all", async () => {
    await show([{ id: "film-cameras", all: "/search/?type=film-cameras", products: slrs }]);
    expect(document.querySelector("nav")).toBeNull();
    expect(document.querySelector("[data-make-all]")!.textContent).toBe("All 14");
  });
});

describe("FewProducts", () => {
  it("shows each product with its style and documents", async () => {
    const ia = {
      "f-manual": { url: "/files/f-manual/", title: "Nikon F Manual", docType: "repair-manual", thumbnail: NO_THUMBNAIL } as unknown as IaFile,
    };
    document.body.innerHTML = await jsxToString(
      <div>
        <FewProducts
          layout={layout([
            {
              id: "film-cameras",
              products: [product("F", { styles: ["slr"], documents: ["f-manual"] }), product("S", { related: ["x"] }), product("SP")],
            },
          ])}
          ia={ia}
          styles={{ slr: "SLR" }}
          docTypes={{ "repair-manual": "Repair Manual" }}
        />
      </div>,
    );
    const [f, s, sp] = document.querySelectorAll(".makeProduct");
    expect(f.querySelector("h4")!.textContent).toBe("F SLR");
    expect(f.querySelector(".makeDocument")!.getAttribute("href")).toBe("/files/f-manual/");
    expect(f.querySelector(".makeDocument")!.textContent).toBe("Nikon F ManualRepair Manual");
    expect(s.textContent).toContain("1 related document");
    expect(sp.textContent).toContain("0 documents");
  });
});
