import { describe, it, expect } from "vitest";
import PageMetadata from "./types/PageMetadata";
import {
  manufacturersUnder,
  modelsForManufacturer,
  sortManufacturers,
} from "./manufacturers";

const page = (data: PageMetadata["data"], url = "/"): PageMetadata => ({
  page: { url },
  url,
  data,
});

describe("modelsForManufacturer", () => {
  it("returns only the given manufacturer's models, sorted by model", () => {
    const items = [
      page({ manufacturer: "Pentax", model: "SMC Takumar 50mm f/1.4" }),
      page({ manufacturer: "Nikon", model: "Nikkor 50mm f/1.4" }),
      page({ manufacturer: "Pentax", model: "SMC Pentax-M 50mm f/1.7" }),
    ];

    expect(
      modelsForManufacturer(items, "Pentax").map((item) => item.data.model),
    ).toEqual(["SMC Pentax-M 50mm f/1.7", "SMC Takumar 50mm f/1.4"]);
  });

  it("sorts numeric models from YAML alongside text models", () => {
    const items = [
      page({ manufacturer: "Contax", model: 139 }),
      page({ manufacturer: "Contax", model: "RTS" }),
      page({ manufacturer: "Contax", model: 35 }),
      page({ manufacturer: "Contax", model: "167MT" }),
    ];

    expect(
      modelsForManufacturer(items, "Contax").map((item) => item.data.model),
    ).toEqual([35, 139, "167MT", "RTS"]);
  });

  it("returns nothing when the collection is empty", () => {
    expect(modelsForManufacturer([], "Pentax")).toEqual([]);
  });
});

describe("sortManufacturers", () => {
  it("sorts by manufacturer name without changing the input", () => {
    const manufacturers = [
      page({ manufacturer: "Pentax" }),
      page({ manufacturer: "Canon" }),
    ];

    expect(
      sortManufacturers(manufacturers).map((m) => m.data.manufacturer),
    ).toEqual(["Canon", "Pentax"]);
    expect(manufacturers[0].data.manufacturer).toBe("Pentax");
  });
});

describe("manufacturersUnder", () => {
  it("keeps only manufacturers whose index sits in the given section", () => {
    const manufacturers = [
      page({ manufacturer: "Pentax" }, "/cameras/pentax/"),
      page({ manufacturer: "Pentax" }, "/lenses/pentax/"),
      page({ manufacturer: "Canon" }, "/cameras/canon/"),
    ];

    expect(
      manufacturersUnder(manufacturers, "/cameras/").map((m) => m.url),
    ).toEqual(["/cameras/pentax/", "/cameras/canon/"]);
    expect(
      manufacturersUnder(manufacturers, "/lenses/").map((m) => m.url),
    ).toEqual(["/lenses/pentax/"]);
  });
});
