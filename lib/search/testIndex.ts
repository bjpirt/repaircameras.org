import type { SearchIndex } from "./searchIndex";

// A small index for the search's tests
export const testIndex = (): SearchIndex => ({
  types: { "film-cameras": "Film cameras", lenses: "Lenses", "light-meters": "Light meters" },
  styles: { "film-cameras/slr": "SLR", "film-cameras/tlr": "TLR", "lenses/standard": "Standard" },
  film: { "35mm": "35mm / 135", "120": "120" },
  mounts: { "nikon-f": "Nikon F", "canon-fd": "Canon FD" },
  docTypes: { "service-manual": "Service Manual", "parts-list": "Parts List", article: "Article" },
  makes: [
    { id: "nikon", name: "Nikon", aliases: ["Nippon Kogaku"] },
    { id: "canon", name: "Canon" },
    { id: "voigtlander", name: "Voigtländer" },
    { id: "gossen", name: "Gossen" },
  ],
  products: [
    { id: "nikon/f", make: 0, model: "F", type: "film-cameras", styles: ["film-cameras/slr"], film: ["35mm"], mounts: ["nikon-f"] },
    { id: "nikon/f3", make: 0, model: "F3", type: "film-cameras", styles: ["film-cameras/slr"], film: ["35mm"], mounts: ["nikon-f"] },
    { id: "nikon/nikkor-50mm-f-1-4", make: 0, model: "Nikkor 50mm f/1.4", type: "lenses", styles: ["lenses/standard"], mounts: ["nikon-f"] },
    { id: "nikon/nikkor-105mm-f-3-5", make: 0, model: "Nikkor 105mm f/3.5", type: "lenses", mounts: ["nikon-f"] },
    { id: "canon/ae-1", make: 1, model: "AE-1", type: "film-cameras", styles: ["film-cameras/slr"], film: ["35mm"], mounts: ["canon-fd"] },
    { id: "voigtlander/brillant", make: 2, model: "Brillant", type: "film-cameras", styles: ["film-cameras/tlr"], film: ["120"] },
    { id: "gossen/lunasix", make: 3, model: "Lunasix", aliases: ["Luna-Pro"], type: "light-meters" },
  ],
  documents: [
    { id: "nikon-f3-service-manual", title: "Nikon F3 Service Manual", type: "service-manual", products: [1], thumbnail: "/img/f3.webp" },
    { id: "nikon-f3-parts-list", title: "Nikon F3 Parts List", type: "parts-list", products: [1] },
    { id: "canon-ae-1-service-manual", title: "Canon AE-1 Service Manual", type: "service-manual", products: [4] },
    { id: "slr-repairs", title: "Repairing SLRs", type: "article", author: "Ed Romney", products: [0, 4] },
    { id: "lunasix", title: "Gossen Lunasix Article", type: "article", products: [6] },
    { id: "bellows", title: "Making Bellows", type: "article" },
  ],
});
