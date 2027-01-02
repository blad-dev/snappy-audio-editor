// editor-left.js: Python sends it with an edit's new text, in one message (editor_fields.py). In editor-lazy.js or in a
// message of its own it came too late on a slow computer: the user was back, and typed into the sound's name.
import { keepPlaces } from "./left";

const [ord, was, is] = (window as unknown as { __snappyEdited: [number, string, string] }).__snappyEdited;
const container = document.querySelector(`.field-container[data-index="${ord}"]`);
if (container) keepPlaces(container, was, is);
