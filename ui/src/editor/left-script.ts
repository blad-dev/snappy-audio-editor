// editor-left.js: Python sends it with an edit's new text, in one message (editor_fields.py). In editor-lazy.js or in a
// message of its own it came too late on a slow computer: the user had left and was back, or typed before it, and the
// letters were in the sound's name or lost.
import { showSounds } from "./caret";
import { keepPlaces, trace } from "./left";

const [ord, was, is, html] = (window as unknown as { __snappyEdited: [number, string, string, string] }).__snappyEdited;
const container = document.querySelector(`.field-container[data-index="${ord}"]`);
if (container) {
  keepPlaces(container, was, is);
  showSounds(container, html);
  trace("shown", container.querySelector<HTMLElement & { CodeMirror?: { getValue(): string; listSelections(): { head: { ch: number } }[] } }>(".CodeMirror")?.CodeMirror?.listSelections()[0].head.ch);
}
