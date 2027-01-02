// Anki leaves the input the caret is in as it is when the note changes, and its next key would save the text it
// shows: the old file would be back. So the file names are changed in there as well, around the caret.

import type { WrittenEvent } from "../shared/contracts";
import { inputs } from "./left";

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

/** Shows the sounds of the field's new ``html`` in the input of ``container`` that has the caret. */
export function showSounds(container: Element | null, html: string): void {
  if (!container) return;
  const { rich, code, active, itself } = inputs(container);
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
  for (const [old, [node, index], name] of outdated(found, wanted)) {
    node.insertData(index, name); // not replaceData: it would put a caret right behind the sound before it
    node.deleteData(index + name.length, old.length);
  }
}

/** The same for a text that Transcribe has written: what is ``added`` goes after all that was typed until now. */
export function showText({ to, html, added }: WrittenEvent): void {
  const container = document.querySelector(`.field-container[data-index="${to}"]`);
  if (!container) return;
  const { rich, code, active, itself } = inputs(container);
  if (!active || itself) return;
  const source = code?.CodeMirror;
  if (source?.hasFocus()) {
    const length = source.getValue().length;
    source.replaceRange(html, source.posFromIndex(added ? length : 0), source.posFromIndex(length));
    return;
  }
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
