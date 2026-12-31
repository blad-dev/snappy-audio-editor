// What a search in Settings finds (SPEC C76): every word that was typed, in any order, each at the start of a word or
// inside one; and only when nothing at all has them, words with a typing mistake.

const CJK = /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]/u;

/** As it is compared: small letters without accents, so that "lautstarke" finds "Lautstärke". */
export function plain(text: string): string {
  const letters = text.normalize("NFKD").replace(/(\p{Script=Latin}|\p{Script=Cyrillic})\p{M}+/gu, "$1");
  return letters.normalize("NFC").toLowerCase().replaceAll("ß", "ss").replaceAll("đ", "d");
}

export function words(text: string): string[] {
  return plain(text).match(/[\p{L}\p{N}]+/gu) ?? [];
}

/** How many mistakes a word of this length may have. Without letters, as in Chinese, every sign counts. */
export function allowed(word: string): number {
  const length = [...word].length;
  if (CJK.test(word) || length <= 3) return 0;
  return length <= 7 ? 1 : 2;
}

/** The fewest letters to add, leave out, change or swap with their neighbour that make `typed` the start of `word`. */
export function mistakes(typed: string, word: string): number {
  const [a, b] = [[...typed], [...word]];
  let before: number[] = [];
  let last = Array.from({ length: b.length + 1 }, (_, column) => column);
  for (let row = 1; row <= a.length; row++) {
    const now = [row];
    for (let column = 1; column <= b.length; column++) {
      let least = Math.min(last[column]! + 1, now[column - 1]! + 1, last[column - 1]! + (a[row - 1] === b[column - 1] ? 0 : 1));
      if (row > 1 && column > 1 && a[row - 1] === b[column - 2] && a[row - 2] === b[column - 1]) least = Math.min(least, before[column - 2]! + 1);
      now.push(least);
    }
    [before, last] = [last, now];
  }
  return Math.min(...last);
}

/** Which of `texts` have all that was typed; null: nothing was typed, so all of them. */
export function found(typed: string, texts: readonly string[]): boolean[] | null {
  const asked = words(typed);
  if (!asked.length) return null;
  const said = texts.map(plain);
  const exact = said.map((text) => asked.every((word) => text.includes(word)));
  if (exact.includes(true) || asked.every((word) => !allowed(word))) return exact;
  const known = new Map<string, boolean>(); // the same words stand in many texts
  const like = (word: string, other: string): boolean => {
    const key = `${word} ${other}`;
    if (!known.has(key)) known.set(key, mistakes(word, other) <= allowed(word));
    return known.get(key)!;
  };
  return said.map((text) => asked.every((word) => text.includes(word) || words(text).some((other) => like(word, other))));
}
