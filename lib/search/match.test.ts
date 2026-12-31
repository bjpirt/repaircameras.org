import { describe, expect, it } from "vitest";
import { compact, isMisspelling, matchMisspelled, matchWord, prepare, queryWords } from "./match";

const match = (text: string, word: string) => matchWord(prepare(text), word);

describe("queryWords", () => {
  it("drops punctuation, case and accents", () => {
    expect(queryWords(" Voigtländer  AE-1 ")).toEqual(["voigtlander", "ae1"]);
    expect(compact("SR-T 101")).toBe("srt101");
  });

  it("reads 50/1.4 as two words and f/1.4 as one", () => {
    expect(queryWords("50/1.4")).toEqual(["50", "14"]);
    expect(queryWords("50mm/1.4")).toEqual(["50mm", "14"]);
    expect(queryWords("f/1.4")).toEqual(["f14"]);
  });

  it("has none for only punctuation", () => {
    expect(queryWords(" - / ")).toEqual([]);
  });
});

describe("matchWord", () => {
  it("scores a whole word most, then the start of one, then a part", () => {
    expect(match("Nikon F3", "f3")).toBe(1);
    expect(match("Nikon F301", "f3")).toBeLessThan(1);
    expect(match("Nikon F301", "f3")).toBeGreaterThan(0);
    expect(match("Nikon F3", "f4")).toBe(0);
  });

  it("matches across punctuation and spaces", () => {
    expect(match("Canon AE-1", "ae1")).toBe(1);
    expect(match("Minolta SR-T 101", "srt101")).toBe(1);
    expect(match("Nikon F3", "nikonf3")).toBe(1);
  });

  it("doesn't take the start of an aperture for a model", () => {
    expect(match("Nikkor 105mm f/3.5", "f3")).toBe(0);
    expect(match("Nikkor 105mm f/3.5", "f35")).toBe(1);
  });
});

describe("isMisspelling", () => {
  it("allows a slip in a word of four letters, and two in a long one", () => {
    expect(isMisspelling("nikkn", "nikon")).toBe(true);
    expect(isMisspelling("nkion", "nikon")).toBe(true);
    expect(isMisspelling("voightlander", "voigtlander")).toBe(true);
    expect(isMisspelling("canon", "nikon")).toBe(false);
    expect(isMisspelling("ae", "ax")).toBe(false);
  });

  it("needs the digits to be right", () => {
    expect(isMisspelling("om101", "om102")).toBe(false);
  });

  it("is looked for among a text's words", () => {
    expect(matchMisspelled(prepare("Voigtländer Brillant"), "briliant")).toBeGreaterThan(0);
    expect(matchMisspelled(prepare("Voigtländer Brillant"), "bessa")).toBe(0);
  });
});
