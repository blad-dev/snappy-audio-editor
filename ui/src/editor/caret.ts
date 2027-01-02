// Anki leaves the input the caret is in as it is when the note changes, and its next key would save the text it
// shows: the old file would be back. So the file names are changed in there as well, around the caret.

import type { WrittenEvent } from "../shared/contracts";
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
type CodeBox = HTMLElement & { CodeMirror?: CodeMirror };

// As Python reads them: a name may have a ] itself, before its extension.
const SOUND = /\[sound:(?:(?:(?!\[sound:|\.[a-z][a-z0-9]{1,4}\])[^])*?\.(?:aac|flac|m4a|mp3|oga|ogg|opus|wav|webm)[\s.]*|[^\]]*)\]/gi;

/**
 * Every sound that differs from ``wanted``, last first; none if there are more or fewer: that text is another one. But a
 * single new one, with all others as they are, goes after the one before it.
 */
function outdated<T>(found: [string, T][], wanted: readonly string[]): [string, T, string][] {
  if (found.length > 0 && wanted.length === found.length + 1) {
    const added = [...found, null].findIndex((sound, index) => sound?.[0] !== wanted[index]);
    const before = found[added - 1];
    const same = found.slice(added).every(([name], index) => name === wanted[added + 1 + index]);
    return before && same ? [[before[0], before[1], `${before[0]} ${wanted[added]}`]] : [];
  }
  if (found.length !== wanted.length) return [];
  return found.flatMap(([old, at], index) => (old === wanted[index] ? [] : [[old, at, wanted[index]] as [string, T, string]])).reverse();
}

/**
 * Anki's new editor shows our change even there once it is made (svelte.ts), but for a note that is not added yet. It
 * would take ours for typing, save it on its own and read the note anew after that, over what was typed since.
 */
function showsItself(): boolean {
  const page = window as { __snappyN?: unknown; getNoteInfo?: () => { id: string } };
  return !!page.__snappyN && page.getNoteInfo?.().id !== "0";
}

const squeezed = (text: string): string => text.replace(/\s/g, "");

/** The sound that ``text`` has at its end, after other text than the last one there ``now`` (Copy to field, SPEC C18). */
function addedLast<T>(found: [string, T][], wanted: readonly string[], now: string, text: string): string | null {
  const last = wanted[found.length];
  if (!last || wanted.length !== found.length + 1 || found.some(([name], index) => name !== wanted[index])) return null;
  const before = text.trimEnd().endsWith(last) ? text.slice(0, text.lastIndexOf(last)).trim() : null;
  const previous = found[found.length - 1]?.[0];
  return before === null || (previous ? before.endsWith(previous) : !before !== !now.trim()) ? null : last;
}

/** The sound that was taken out again: ``text`` is what is there ``now``, but for it. */
function takenOut<T>(found: [string, T][], wanted: readonly string[], now: string, text: string): [string, T] | null {
  if (found.length !== wanted.length + 1) return null;
  for (const sound of [...found].reverse()) {
    const at = now.lastIndexOf(sound[0]);
    if (squeezed(now.slice(0, at) + now.slice(at + sound[0].length)) === squeezed(text)) return sound;
  }
  return null;
}

const sounds = <T>(text: string, at: (index: number) => T): [string, T][] => Array.from(text.matchAll(SOUND), (match) => [match[0], at(match.index)]);

type Names = [old: string, now: string];
const renamed = new WeakMap<Element, Names[]>(); // since the field was left, for its next focus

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
  atNextFocus(input, () => back((text, at) => moved(text, at, names)), () => renamed.delete(input));
}

function keepPlaces(rich: HTMLElement | null | undefined, html: CodeBox | null, was: string, is: string): void {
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
      source.setSelection(place(anchor), place(head));
    });
  }
}

/**
 * Shows the sounds of the field's new ``html`` in the input of ``container`` that has the caret. ``was``: the file that
 * an edit has made ``is`` of.
 */
export function showSounds(container: Element | null, html: string, was?: string | null, is?: string | null): void {
  if (!container) return;
  const rich = container.querySelector(".rich-text-editable")?.shadowRoot?.querySelector<HTMLElement>("anki-editable");
  const code = container.querySelector<CodeBox>(".CodeMirror");
  const active = container.contains(document.activeElement);
  const itself = showsItself();
  if (was && is && !(active && (itself || document.hasFocus()))) keepPlaces(rich, code, was, is);
  if (!active || itself) return; // Anki shows the new text itself
  const source = code?.CodeMirror;
  if (source?.hasFocus()) {
    const value = source.getValue();
    const wanted = html.match(SOUND) ?? [];
    const there = sounds(value, Number);
    const last = addedLast(there, wanted, value, html);
    const gone = takenOut(there, wanted, value, html);
    if (gone) source.replaceRange("", source.posFromIndex(gone[1]), source.posFromIndex(gone[1] + gone[0].length));
    if (last) {
      const end = source.posFromIndex(value.length);
      source.replaceRange(value.trim() ? ` ${last}` : last, end, end);
      return;
    }
    for (const [old, index, name] of outdated(there, wanted)) {
      source.replaceRange(name, source.posFromIndex(index), source.posFromIndex(index + old.length));
    }
    return;
  }
  const editable = rich;
  if (!editable) return;
  const found: [string, [Text, number]][] = [];
  const walker = document.createTreeWalker(editable, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode() as Text | null; node; node = walker.nextNode() as Text | null) {
    const text = node;
    found.push(...sounds(text.data, (index): [Text, number] => [text, index]));
  }
  const text = new DOMParser().parseFromString(html, "text/html").body.textContent;
  const wanted = text.match(SOUND) ?? [];
  const now = editable.textContent ?? "";
  const last = addedLast(found, wanted, now, text);
  if (last) {
    editable.append(now.trim() ? ` ${last}` : last);
    return;
  }
  const gone = takenOut(found, wanted, now, text);
  if (gone) gone[1][0].deleteData(gone[1][1], gone[0].length);
  for (const [old, [node, index], name] of outdated(found, wanted)) node.replaceData(index, old.length, name);
}

/** The same for a text that Transcribe has written: what is ``added`` goes after all that was typed until now. */
export function showText({ to, html, added }: WrittenEvent): void {
  const container = document.querySelector(`.field-container[data-index="${to}"]`);
  if (!container?.contains(document.activeElement) || showsItself()) return;
  const source = container.querySelector<CodeBox>(".CodeMirror")?.CodeMirror;
  if (source?.hasFocus()) {
    const length = source.getValue().length;
    source.replaceRange(html, source.posFromIndex(added ? length : 0), source.posFromIndex(length));
    return;
  }
  const rich = container.querySelector(".rich-text-editable")?.shadowRoot?.querySelector<HTMLElement>("anki-editable");
  if (!rich) return;
  const { body } = new DOMParser().parseFromString(html, "text/html");
  const last = rich.lastChild;
  if (!added) rich.replaceChildren(...body.childNodes);
  else {
    // Chromium has one of its own at the end of what is being typed, which shows nothing.
    if (last?.nodeName === "BR" && (rich.childNodes.length === 1 || body.firstChild?.nodeName === "BR")) last.remove();
    rich.append(...body.childNodes);
  }
}
