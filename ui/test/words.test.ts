// The words under the pitch curve (C86): which have room, and which one is heard.
import { describe, expect, it } from "vitest";

import { placeWords, wordAt } from "../src/editor/words";

const word = (text: string, start_ms: number, end_ms: number) => ({ text, start_ms, end_ms });
const width = (text: string) => text.length * 10;
const same = (ms: number) => ms;

describe("words under the curve", () => {
  it("stand in the middle of the time in which they are said", () => {
    const { placed, all } = placeWords([word("one", 100, 200), word("two", 300, 340)], width, same, [0, 500], 1);
    expect(placed.map(({ left }) => left)).toEqual([135, 305]);
    expect(all).toBe(true);
  });

  it("stay inside the plot", () => {
    const { placed } = placeWords([word("first", 0, 10), word("last", 490, 500)], width, same, [5, 500], 1);
    expect(placed.map(({ left }) => left)).toEqual([5, 460]);
  });

  it("make a little room for each other, and no more", () => {
    const near = [word("aaaa", 100, 140), word("bbbb", 140, 180)];
    expect(placeWords(near, width, same, [0, 500], 1).placed.map(({ left }) => left)).toEqual([100, 144]);
    const close = placeWords([word("aaaa", 100, 120), word("bbbb", 120, 140)], width, same, [0, 500], 1);
    expect(close.placed.map(({ word: { text } }) => text)).toEqual(["aaaa"]);
    expect(close.all).toBe(false);
  });

  it("take a second line where the first has no room", () => {
    const { placed, all } = placeWords([word("aaaa", 100, 120), word("bbbb", 120, 140), word("cccc", 140, 160)], width, same, [0, 500], 2);
    expect(placed.map(({ word: { text }, line }) => [text, line])).toEqual([["aaaa", 0], ["bbbb", 1], ["cccc", 0]]);
    expect(all).toBe(true);
  });

  it("never overlap in one line", () => {
    const words = Array.from({ length: 40 }, (_, at) => word("x".repeat(1 + ((at * 7) % 9)), at * 25, at * 25 + 20));
    const { placed } = placeWords(words, width, same, [0, 1000], 2);
    for (const line of [0, 1]) {
      const row = placed.filter((each) => each.line === line);
      row.slice(1).forEach((each, at) => expect(each.left).toBeGreaterThanOrEqual(row[at].left + width(row[at].word.text)));
    }
  });

  it("light up while they are said, and not in a pause", () => {
    const words = [word("one", 100, 200), word("two", 210, 300), word("three", 900, 950)];
    expect([50, 100, 205, 210, 440, 460, 920].map((ms) => wordAt(words, ms)?.text ?? null)).toEqual([null, "one", "one", "two", "two", null, "three"]);
  });
});
