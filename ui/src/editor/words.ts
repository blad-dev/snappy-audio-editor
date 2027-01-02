// editor-words.js: the words of the sound in a row under its pitch curve, and the word that is heard (karaoke, C86).
// Fetched once there are words to show (P12).
import type { TimedWord } from "../shared/contracts";
import { BASE, SIDE } from "./graph-model";
import type { WordRow } from "./shared";

const SIZES = [12, 11, 10, 9]; // px on the screen; below the last one, words without room are left out
const LINE = 14; // px on the screen
const GAP = 4;
const SHIFT = 8; // px a word may stand beside its place, to make room
const AFTER_MS = 150; // a word stays lit that long after its end, unless the next one begins

export interface Placed {
  word: TimedWord;
  left: number;
  line: number;
}

/** Where each word goes that has room, from the left; ``all``: none was left out. */
export function placeWords(words: readonly TimedWord[], widthOf: (text: string) => number, x: (ms: number) => number, edges: readonly [number, number], lines: number, unit = 1): { placed: Placed[]; all: boolean } {
  const ends = new Array<number>(lines).fill(-Infinity);
  const placed: Placed[] = [];
  let all = true;
  for (const word of words) {
    const width = widthOf(word.text);
    const middle = (x(word.start_ms) + x(word.end_ms)) / 2;
    const wanted = Math.max(edges[0], Math.min(edges[1] - width, middle - width / 2));
    const free = ends.map((end) => Math.max(wanted, end + GAP * unit));
    const line = free.findIndex((left) => left - wanted <= SHIFT * unit && left + width <= edges[1] + 0.5);
    if (line < 0) {
      all = false;
      continue;
    }
    placed.push({ word, left: free[line], line });
    ends[line] = free[line] + width;
  }
  return { placed, all };
}

/** The word that is said at ``ms``. */
export function wordAt(words: readonly TimedWord[], ms: number): TimedWord | null {
  let found: TimedWord | null = null;
  for (const word of words) {
    if (word.start_ms > ms) break;
    found = word;
  }
  return found && ms < found.end_ms + AFTER_MS ? found : null;
}

class Row implements WordRow {
  readonly node = document.createElement("div");
  private placed: Placed[] = [];
  private lit: TimedWord | null = null;
  private place: (word: TimedWord) => void = () => {};

  constructor(
    private readonly words: readonly TimedWord[],
    private readonly lines: number,
  ) {
    this.node.className = "sae-word-heard";
    this.node.dataset.testid = "sae-word-heard";
    this.node.dir = "auto";
    this.node.hidden = true;
  }

  room(scale: number): number {
    return (this.lines * LINE) / scale;
  }

  paint(context: CanvasRenderingContext2D, x: (ms: number) => number, right: number, scale: number, offset: number): void {
    const seen = this.words.filter((word) => x(word.end_ms) >= SIDE && x(word.start_ms) <= right);
    const widthOf = (text: string): number => context.measureText(text).width;
    let size = SIZES[0];
    for (size of SIZES) {
      context.font = `${size / scale}px sans-serif`;
      const { placed, all } = placeWords(seen, widthOf, x, [SIDE, right], this.lines, 1 / scale);
      this.placed = placed;
      if (all) break;
    }
    const bottom = (line: number): number => BASE - (4 + (this.lines - 1 - line) * LINE) / scale;
    context.globalAlpha = 0.9;
    context.textAlign = "left";
    for (const { word, left, line } of this.placed) context.fillText(word.text, left, bottom(line));
    this.node.dataset.shown = String(this.placed.length);
    this.place = (word) => {
      const at = this.placed.find((each) => each.word === word);
      const style = this.node.style;
      style.fontSize = `${at ? size : SIZES[0]}px`;
      style.maxWidth = `${(right - SIDE) * scale}px`;
      const wide = this.node.offsetWidth; // with its padding of 2 px on each side
      const middle = (x(word.start_ms) + x(word.end_ms)) / 2;
      const left = at ? at.left * scale - 2 : Math.max(SIDE * scale, Math.min(right * scale - wide, middle * scale - wide / 2));
      style.transform = `translate(${left}px,${offset + bottom(at?.line ?? this.lines - 1) * scale - LINE + 3}px)`;
    };
    if (this.lit) this.place(this.lit);
  }

  at(ms: number | null): void {
    const word = ms === null ? null : wordAt(this.words, ms);
    if (word === this.lit) return;
    this.lit = word;
    this.node.hidden = !word;
    if (!word) return;
    this.node.textContent = word.text;
    this.place(word);
  }
}

(window as Window & { __snappyWords?: unknown }).__snappyWords = (words: readonly TimedWord[], lines: number): WordRow => new Row(words, lines);
