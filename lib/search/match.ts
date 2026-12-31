// Matching a typed query against names. People leave out punctuation ("om1",
// "ae 1", "f1.4") and stop halfway through a word, so text is compared with its
// punctuation and spaces removed, remembering where each word began and ended.

// Lowercase without accents, so "voigtlander" finds "Voigtländer"
const fold = (text: string): string =>
  text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

// "f/2.8" is one word, f28
const joinApertures = (text: string): string =>
  text.replace(/\bf\s?\/\s?(\d+)(?:\.(\d+))?/g, (_, whole, part) => `f${whole}${part ?? ""}`);

export const compact = (text: string): string => fold(text).replace(/[^a-z0-9]/g, "");

// A query's words, each without punctuation. "50/1.4" is two, "f/1.4" one
export const queryWords = (query: string): string[] =>
  fold(query)
    .replace(/(\d(?:mm)?)\/(?=\d)/g, "$1 ")
    .split(/\s+/)
    .map(compact)
    .filter(Boolean);

type Edge = "word" | "part" | undefined;

export type Text = {
  // The words run together
  joined: string;
  words: string[];
  // What begins and ends at each position: a word, or a run of letters or
  // digits within one ("35" and "mm" in "35mm")
  starts: Edge[];
  ends: Edge[];
  // The positions apertures begin at: f3 isn't the start of f/3.5
  apertures: Set<number>;
};

export function prepare(text: string): Text {
  const folded = fold(text);
  const apertures = new Set<number>();
  const words = joinApertures(folded).match(/[a-z0-9]+/g) ?? [];
  const isAperture = new Set(
    [...folded.matchAll(/\bf\s?\/\s?(\d+)(?:\.(\d+))?/g)].map(([, whole, part]) => `f${whole}${part ?? ""}`),
  );
  const starts: Edge[] = [];
  const ends: Edge[] = [];
  let at = 0;
  for (const word of words) {
    if (isAperture.has(word)) apertures.add(at);
    for (const part of word.matchAll(/[a-z]+|[0-9]+/g)) {
      starts[at + part.index] = "part";
      ends[at + part.index + part[0].length] = "part";
    }
    starts[at] = "word";
    at += word.length;
    ends[at] = "word";
  }
  return { joined: words.join(""), words, starts, ends, apertures };
}

// How well one query word matches: 1 for whole words, less for the start of
// one or a part of one, 0 for not at all
export function matchWord(text: Text, word: string): number {
  let best = 0;
  for (let at = text.joined.indexOf(word); at >= 0 && best < 1; at = text.joined.indexOf(word, at + 1)) {
    const start = text.starts[at];
    const end = text.ends[at + word.length];
    if (start === "word") {
      if (end === "word") best = 1;
      else if (!text.apertures.has(at)) best = Math.max(best, end === "part" ? 0.8 : 0.6);
    } else if (start === "part") {
      best = Math.max(best, end === "word" ? 0.5 : 0.3);
    } else if (word.length >= 4) {
      best = Math.max(best, 0.2);
    }
  }
  return best;
}

// Whether two words are the same but for a slip or two: letters missed, added,
// changed or swapped with the next
export function isMisspelling(a: string, b: string): boolean {
  const allowed = a.length >= 8 ? 2 : a.length >= 4 ? 1 : 0;
  // Digits tell models apart, so they have to be right
  if (allowed === 0 || Math.abs(a.length - b.length) > allowed) return false;
  if (a.replace(/\D/g, "") !== b.replace(/\D/g, "")) return false;
  let before: number[] = [];
  let previous = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const row = [i];
    for (let j = 1; j <= b.length; j++) {
      const same = a[i - 1] === b[j - 1] ? 0 : 1;
      row[j] = Math.min(previous[j] + 1, row[j - 1] + 1, previous[j - 1] + same);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) {
        row[j] = Math.min(row[j], before[j - 2] + 1);
      }
    }
    before = previous;
    previous = row;
  }
  return previous[b.length] <= allowed;
}

export const matchMisspelled = (text: Text, word: string): number =>
  text.words.some((other) => isMisspelling(word, other)) ? 0.5 : 0;
