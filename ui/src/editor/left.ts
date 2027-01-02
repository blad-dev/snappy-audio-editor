// The caret of an input that the user has left, whose sound gets another name meanwhile.

import { atNextFocus } from "./next-focus";

interface CodeMirror {
  hasFocus(): boolean;
  getValue(): string;
  posFromIndex(index: number): unknown;
  replaceRange(text: string, from: unknown, to: unknown): void;
  getLine(line: number): string;
  listSelections(): { anchor: Place; head: Place }[];
  setSelection(anchor: Place, head: Place): void;
}
type Place = { line: number; ch: number };
export type CodeBox = HTMLElement & { CodeMirror?: CodeMirror };

type Names = [old: string, now: string];
// Since the field was left, for its next focus. The page keeps them: this script comes anew with each edit.
const page = window as Window & { __snappyLeft?: WeakMap<Element, Names[]> };
const renamed = (page.__snappyLeft ??= new WeakMap());

/** Where ``at`` is in ``text``, which had the ``old`` names when it was counted. */
export function moved(text: string, at: number, names: Names[]): number {
  const found = names.map(([old, now]) => ({ old, now, index: text.indexOf(now) })).filter(({ index }) => index >= 0);
  for (const { old, now, index } of found.sort((one, other) => one.index - other.index)) {
    if (at <= index) break;
    at = at >= index + old.length ? at + now.length - old.length : index + now.length;
  }
  return Math.min(at, text.length);
}

/** ``input`` gets its caret back at an old place later: with a longer name since then, in its middle, and what is typed there breaks the sound. */
function keepPlace(input: HTMLElement, [old, now]: Names, back: (to: (text: string, at: number) => number) => void): void {
  const names = renamed.get(input) ?? [];
  const same = names.find((each) => each[1] === old);
  if (same) same[1] = now;
  else names.push([old, now]);
  if (renamed.has(input)) return;
  renamed.set(input, names);
  trace("noted", JSON.stringify(names));
  atNextFocus(input, () => back((text, at) => moved(text, at, names)), () => renamed.delete(input));
}

/** What ``container`` has to type in; whether the caret is there; and whether Anki's page itself shows a new text there. */
export function inputs(container: Element): { rich?: HTMLElement | null; code: CodeBox | null; active: boolean; itself: boolean } {
  // Anki's new editor does once our change is made there (svelte.ts), but for a note that is not added yet. It would
  // take ours for typing, save it on its own and read the note anew after that, over what was typed since.
  const page = window as { __snappyN?: unknown; getNoteInfo?: () => { id: string } };
  return {
    rich: container.querySelector(".rich-text-editable")?.shadowRoot?.querySelector<HTMLElement>("anki-editable"),
    code: container.querySelector<CodeBox>(".CodeMirror"),
    active: container.contains(document.activeElement),
    itself: !!page.__snappyN && page.getNoteInfo?.().id !== "0",
  };
}

/** An edit has made the file ``is`` of ``was``. Where the user has left the input, its caret comes back to the same place. */
const at = (code?: CodeMirror): string => (code ? `cm focus ${String(code.hasFocus())} at ${String(code.listSelections()[0].head.ch)} of ${code.getValue().length}: ${code.getValue()}` : "no cm");
export const trace = (...what: unknown[]): void => console.info("TRACE", Date.now() % 1e7, ...what.map(String));
export function keepPlaces(container: Element, was: string, is: string): void {
  const { rich, code: html, active, itself } = inputs(container);
  const cm = html?.CodeMirror;
  trace("edited", was, "to", is, "active", active, "page focus", document.hasFocus(), at(cm));
  for (const kind of ["focus", "blur"]) html?.addEventListener(kind, () => trace("dom", kind, at(cm)), { capture: true, once: true });
  if (active && (itself || document.hasFocus())) return;
  if (rich) {
    keepPlace(rich, [`[sound:${was}]`, `[sound:${is}]`], (to) => {
      const selection = (rich.getRootNode() as ShadowRoot & { getSelection?: () => Selection | null }).getSelection?.();
      const { anchorNode: from, focusNode: until, anchorOffset = 0, focusOffset = 0 } = selection ?? {};
      if (from instanceof Text && until instanceof Text) selection!.setBaseAndExtent(from, to(from.data, anchorOffset), until, to(until.data, focusOffset));
    });
  }
  const source = html?.CodeMirror;
  if (source) {
    const name = (file: string): string => `[sound:${file.replaceAll("&", "&amp;")}]`;
    keepPlace(html, [name(was), name(is)], (to) => {
      const place = ({ line, ch }: Place): Place => ({ line, ch: to(source.getLine(line), ch) });
      const [{ anchor, head }] = source.listSelections();
      trace("back: before", at(source));
      source.setSelection(place(anchor), place(head));
      trace("back: after", at(source));
      for (const wait of [50, 300]) setTimeout(() => trace("back: then", at(source)), wait);
    });
  }
}
