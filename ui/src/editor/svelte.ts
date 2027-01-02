// The part of our page script for Anki's new editor (SPEC C39), where the page has the note, and Python knows only its id.
//
// It tells Python which note the page shows and what is in its fields, and puts our edits into them. What Anki's page
// offers for that: getNoteInfo, setFields, saveNow and reloadNote. It has no event for a new note in the Add window, so we look.
import type { NewEditorCommand } from "../shared/contracts";
import { type Back, keepCaret, keepPlace } from "./caret-keeper";

export interface NoteInfo {
  id: string;
  mid: string;
  fields: string[];
}

interface AnkiPage {
  anki?: { onOperationDidExecute?(changes: { noteText?: boolean; notetype?: boolean }): void };
  getNoteInfo(): NoteInfo;
  setFields(names: string[], values: string[]): void;
  saveNow(...args: unknown[]): Promise<void>;
  reloadNote(): Promise<void>;
  loadNote?(...args: unknown[]): Promise<void>;
}

export const LOOK_MS = 250;
export const LEAVE_MS = 5000; // no longer: a save that never ends must not keep the keys, nor a window open
const TURN_MS = 250;
export const CALM_MS = 400; // so long without a key, and the user has stopped typing
export const SETTLE_MS = 150; // in the Add window, whose note Anki's page cannot read anew
export const READING_MS = 2000; // a reading of the note by Anki's page is over by then
export const USED_MS = 200; // Anki's page has put a text into the note by then
const OURS_MS = 5000; // Anki's page has heard of our save by then
const TRIES = 5;
// What the keys do to a text: the page can hold these back and do them later.
const KEYS: Record<string, string> = {
  insertText: "insertText",
  insertParagraph: "insertParagraph",
  insertLineBreak: "insertLineBreak",
  deleteContentBackward: "delete",
  deleteContentForward: "forwardDelete",
};
// By how much a key moves the caret: alone, with Ctrl (Alt on a Mac), and with Cmd.
const MOVES: Record<string, [direction: "backward" | "forward", alone: string, ctrl: string, cmd: string]> = {
  ArrowLeft: ["backward", "character", "word", "lineboundary"],
  ArrowRight: ["forward", "character", "word", "lineboundary"],
  ArrowUp: ["backward", "line", "paragraph", "documentboundary"],
  ArrowDown: ["forward", "line", "paragraph", "documentboundary"],
  Home: ["backward", "lineboundary", "documentboundary", "documentboundary"],
  End: ["forward", "lineboundary", "documentboundary", "documentboundary"],
};

/** ``now``, which the user has typed into since it was ``before``, with the change from ``before`` to ``after``: a sound's
 * tag, or what was added. Null when the user has taken away what it changes. */
export function rebased(before: string, after: string, now: string): string | null {
  if (now === before) return after;
  if (after.startsWith(before)) return now + after.slice(before.length);
  let start = 0;
  while (start < before.length && before[start] === after[start]) start += 1;
  let end = before.length;
  let to = after.length;
  while (end > start && to > start && before[end - 1] === after[to - 1]) {
    end -= 1;
    to -= 1;
  }
  // Whole tags: from the one where the change begins to the end of the one where it ends.
  start = Math.max(0, before.lastIndexOf("[sound:", start));
  const open = before.lastIndexOf("[sound:", end) > before.lastIndexOf("]", end - 1) ? before.indexOf("]", end) + 1 : 0;
  if (open) {
    to += open - end;
    end = open;
  }
  const old = before.slice(start, end);
  const place = before.slice(0, start).split(old).length; // the same sound can be there twice
  const parts = old ? now.split(old) : [now];
  if (parts.length < 2) return null;
  const at = Math.min(place, parts.length - 1);
  return parts.slice(0, at).join(old) + after.slice(start, to) + parts.slice(at).join(old);
}
const NEW = "0"; // the id of a note that is not added yet
/** Where a tag is being typed: whenever Anki's page saves or reads the note anew, it closes that input. */
const tagInput = (node = document.activeElement): HTMLInputElement | null => (node?.matches(".tag-input") ? (node as HTMLInputElement) : null);
/** Has a box of its own the keys, such as a number's in our menus? Anki's page never exchanges its text, and it can go
 * away meanwhile: its keys are not for later, or they would come into the note. */
const inBox = (node = document.activeElement): boolean => !!node?.matches("input,textarea") && !tagInput(node) && !node.closest(".CodeMirror");
/** Backspace or Delete; with Ctrl it takes a word. */
function erase(selection: Selection | null, key: string, command: boolean, line: boolean): void {
  const [direction, way] = key === "Delete" ? (["forward", "forwardDelete"] as const) : (["backward", "delete"] as const);
  const input = tagInput();
  if (command && (input ? input.selectionStart === input.selectionEnd : selection?.isCollapsed)) selection?.modify("extend", direction, line ? "lineboundary" : "word");
  document.execCommand(way);
}
const sleep = (ms: number): Promise<void> => new Promise((done) => setTimeout(done, ms));

export class NotePage {
  private shown: NoteInfo | null = null;
  private said: string[] = [];
  private load = 0;
  private writes = 0;
  private unsaved = false; // the user has typed since Anki's page last stored something for us
  private touched = false; // the user has typed into this note
  private tags = false; // the last thing typed was a tag: Anki stores it at once, but the page's note may lack it
  private typedAt = -Infinity;
  private held: (() => unknown)[] | null = null; // what the keys pressed while the page exchanges the note will do
  private typedNow = false; // among them is one that changes the text
  private moved = false; // the caret may have moved by itself since the last of them
  private where: Element | null = null; // what had the focus then
  private caret: Back | null = null; // to where it was before the first of them
  private releasing = false; // it is we who move the caret
  private composing = false; // an input method is at work
  private waiting = 0; // so much is still to be done
  private free: (() => Promise<void>) | null = null; // lets the keys go that are held
  private leaving = 0; // the user goes on: what waits for a pause waits no longer
  private hurry = (): void => undefined;
  private passing = 0; // Anki's saves that have waited for us
  private again = false; // an edit came during one of them: it goes in, and Anki saves once more
  private patient = false; // but not for ever
  private ending = false; // Add was pressed, and waits for us
  private go: (() => void) | null = null; // on with it, once Python says that no sound is being made any more
  private asked = false; // it has said so
  private saving = false; // it is we who call saveNow
  private silent = false; // the next "saved" of Anki's page is about our save
  private late: ((fields: string[]) => boolean) | null = null; // Anki has put back what was there before our change
  private last: Promise<void> = Promise.resolve();
  loading: Promise<void> | null = null; // Anki has asked for a note, perhaps the next one, and the page is reading it
  heard = 0; // answers of Anki to its page
  readings = 0; // that Anki has begun by itself: each ends the one before, which does not say so
  private readAt = -Infinity; // when the last of them began
  private ours: [at: number, fields: string][] = []; // what we have had stored lately
  private now: { id: string; fields: string[] | null; names: string[] } | null = null; // what Python says is stored: about the next notice only
  private base: string[] | null = null; // what was stored before that: the text that the user types into

  constructor(
    private readonly anki: AnkiPage,
    private readonly send: (message: NewEditorCommand) => void,
  ) {}

  /** The note that Anki's page has now. */
  noteId(): string | null {
    try {
      return this.anki.getNoteInfo().id;
    } catch {
      return null;
    }
  }

  /** Tell Python about another note, or about fields that changed. */
  look(answers?: number): void {
    let now: NoteInfo;
    try {
      now = this.anki.getNoteInfo();
    } catch {
      return; // no note yet
    }
    const before = this.shown;
    // Anki changes the fields of a note in place; the next note in the Add window, which has the same id, brings its own.
    const other = !before || before.id !== now.id || before.mid !== now.mid || (now.id === NEW && before.fields !== now.fields);
    if (!other && this.late?.(now.fields)) return; // we change it again
    const same = now.fields.length === this.said.length && now.fields.every((text, ord) => text === this.said[ord]);
    if (!other && answers === undefined && same) return;
    this.shown = now;
    this.said = [...now.fields];
    if (other) {
      this.load += 1;
      this.ours = [];
      this.base = this.said;
      this.touched = false;
    }
    const { load, writes } = this;
    this.send({ cmd: "note", load, writes, id: now.id, mid: now.mid, fields: this.said, ...(this.touched ? { typed: true } : {}), ...(answers === undefined ? {} : { answers }) });
  }

  /** Python's ``answers``th question what the fields have now; ``typed``: with what the user has just typed. */
  ask(answers: number, typed: boolean): void {
    this.next(async () => {
      if (!typed) return this.look(answers);
      await this.tagged();
      await this.holding(async () => {
        await this.retagged();
        await this.save();
        this.look(answers);
        await this.settle(this.load);
      });
    });
  }

  typed(event?: Event): void {
    this.unsaved = this.touched = true;
    this.tags = !!event && !!tagInput(event.composedPath()[0] as Element);
    this.typedAt = performance.now();
  }

  /** After each save Anki's page reads the note anew, over what was typed meanwhile, and puts the caret at the field's
   * end. So the keys pressed during ``work``, which saves, take effect after it, from where the caret was. */
  private async holding(work: () => Promise<void>): Promise<void> {
    this.caret = keepCaret();
    this.held = [];
    this.typedNow = this.moved = false;
    this.where = document.activeElement;
    let released: Promise<void> | null = null;
    const release = (this.free = (): Promise<void> => (released ??= this.release()));
    // A reading of the note that is still on its way would take away what we let go now. finish() lets go itself.
    const limit = (): Promise<void> => this.stuck().then(() => (this.leaving && !released ? limit() : release()));
    void limit();
    try {
      await work();
    } finally {
      await release();
    }
  }

  private async release(): Promise<void> {
    const held = this.held!;
    try {
      if (this.strayed()) held.push(this.place());
      else if (!held.length) this.caret?.(false);
      this.releasing = true;
      for (let key; (key = held.shift()); ) {
        const placed = key();
        // More can come meanwhile. Not between two letters: Anki's page could move the caret there.
        if (placed instanceof Promise) await placed;
      }
    } finally {
      this.releasing = false;
      this.held = null; // whatever fails, the keys are free
    }
  }

  /** Not where the last key was: the user has clicked, or Anki or another add-on has moved the focus. */
  private strayed(): boolean {
    return this.moved || (!this.releasing && document.activeElement !== this.where && !this.rebuilt());
  }

  /** Not the user has left the tag: Anki's page builds the tags anew once it has read the note, without its input. */
  private rebuilt(): boolean {
    return document.activeElement === document.body && !!this.where && !this.where.isConnected && !!tagInput(this.where);
  }

  /** Back to where the user has gone by themselves; Anki takes what was typed in the field before a moment later. */
  private place(): () => Promise<void> {
    this.moved = false;
    this.where = document.activeElement;
    const tag = tagInput()?.value;
    const back = keepPlace();
    return async () => {
      await sleep(0);
      if (tag === undefined) back();
      else if (!tagInput()) await this.openTags(tag);
    };
  }

  /** The tag called ``name`` again, or a new one. */
  private async openTags(name = ""): Promise<void> {
    const old = name && Array.from(document.querySelectorAll<HTMLElement>(".tag-editor .tag")).find((tag) => tag.innerText.trim() === name);
    if (old) old.click();
    else document.querySelector<HTMLElement>(".tag-add-button")?.focus();
    for (let left = 20; left > 0 && !tagInput(); left -= 1) await sleep(10);
  }

  /** Anki saves by itself, before it goes on to another note or closes: with what is held, and with our edits. */
  async others(save: () => Promise<void>): Promise<void> {
    if (this.saving) return save();
    for (let left = TRIES; left > 0; left -= 1) {
      const late = await this.finish();
      this.again = false;
      this.patient = left > 1 && !late;
      // An edit that comes meanwhile waits: its save would take the "saved" of this one for its own.
      let passed = (): void => undefined;
      const over = Promise.race([new Promise<void>((done) => (passed = done)), sleep(LEAVE_MS)]);
      this.last = this.last.then(() => over);
      this.passing += 1;
      try {
        await save();
      } finally {
        this.passing -= 1;
        passed();
      }
      if (!this.again) return;
    }
  }

  /** Nothing has come from Anki for LEAVE_MS. That counts how often the page has had its turn, not the clock: the page of a
   * hidden window on a Mac hardly gets any time, and a reading that it has not ended would take away what was typed. */
  private async stuck(): Promise<void> {
    const turns = LEAVE_MS / TURN_MS;
    for (let all = turns * 4, left = turns; all > 0 && left > 0; all -= 1, left -= 1) {
      const { heard } = this;
      await sleep(TURN_MS);
      if (heard !== this.heard) left = turns;
    }
  }

  /** What is still to be done for this note, now: it is the last moment. True if it took too long. */
  private async finish(): Promise<boolean> {
    let late = false;
    const limit = this.stuck().then(() => void (late = true));
    this.leaving += 1;
    this.hurry();
    try {
      // Python answers a question with an edit, which comes while the question is still being worked on.
      for (let last; last !== this.last && !late; ) await Promise.race([(last = this.last), limit]);
    } finally {
      this.leaving -= 1;
      if (late) {
        this.waiting = 0; // it stops nobody
        this.silent = false;
      }
    }
    if (late) await this.free?.();
    return late;
  }

  /** Add, or Close beside the card: Anki's buttons save by themselves, and take the note as it is by then. So what is
   * still to be done comes first, and then the same click or key again. True if ``event`` has to wait. */
  private ends(event: Event): boolean {
    const { key, ctrlKey, metaKey } = event as KeyboardEvent;
    const target = event.composedPath()[0] as HTMLElement;
    if (!(event.type === "click" ? target.closest?.(".action-button") : event.type === "keydown" && key === "Enter" && (ctrlKey || metaKey))) return false;
    // Something runs in the toolbar, perhaps an edit: the note is to have the new sound (SPEC C65).
    const runs = !this.asked && this.shown?.id === NEW && !!(window as { __snappy?: { busy: unknown } }).__snappy?.busy;
    if (!this.waiting && !runs && !this.ending) return false;
    event.preventDefault();
    event.stopImmediatePropagation();
    if (this.ending) return true;
    this.ending = true;
    const again = event.type === "click" ? null : new KeyboardEvent(event.type, event as KeyboardEvent);
    const go = () =>
      void this.finish().then(() => {
        this.ending = false;
        this.asked = runs;
        // What had the keys may be gone by now, such as the input of a tag.
        if (again) (target.isConnected ? target : (document.activeElement ?? document.body)).dispatchEvent(again);
        else (target.closest("button") ?? target).click();
        this.asked = false;
      });
    if (runs) {
      this.go = go;
      this.leaving += 1; // the edit does not wait for a pause or a typed tag any more: it would wait for ever
      this.hurry();
      this.send({ cmd: "adding" });
    } else go();
    return true;
  }

  /** Python's answer to "adding". Not ``on``: the edit has failed or was stopped, and nothing is added. */
  add(on: boolean): void {
    const { go } = this;
    if (!go) return;
    this.go = null;
    this.leaving -= 1;
    if (on) go();
    else this.ending = false;
  }

  /** Anki goes on to another note, or closes, at the first "saved" from the page, whichever save it is about. So ours
   * says nothing, nor does the one that the page makes by itself when it is hidden, as long as something waits: Anki's
   * own save, which waits for us, says it once the page has all that was typed, and every edit: Anki may close then. */
  silences(message: unknown): boolean {
    if (message !== "saved") return false;
    const ours = this.silent;
    this.silent = false;
    if (ours || !this.waiting) return ours;
    return !this.passing || (this.again = this.patient);
  }

  private wait(ms: number): Promise<void> {
    return Promise.race([sleep(ms), new Promise<void>((done) => (this.hurry = done))]);
  }

  /** Until the tag is typed, or the user goes on. */
  private async tagged(): Promise<void> {
    while (!this.leaving && tagInput()) await this.wait(CALM_MS / 4);
  }

  /** Until the user pauses, or goes on: what an input method composes cannot be held back. */
  private async calm(): Promise<void> {
    for (let left; !this.leaving && ((left = this.typedAt + CALM_MS - performance.now()) > 0 || this.composing || tagInput()); )
      await this.wait(left > 0 ? left : CALM_MS / 4);
  }

  composes(event: Event): void {
    this.composing = event.type === "compositionstart";
  }

  private hold(event: Event, key: () => void, types: boolean): void {
    event.preventDefault();
    event.stopImmediatePropagation();
    if (this.strayed()) this.held!.push(this.place());
    else if (!this.held!.length && !this.releasing) this.held!.push(() => this.caret?.(true));
    this.typedNow ||= types;
    this.held!.push(key);
  }

  input(event: InputEvent): void {
    const command = KEYS[event.inputType];
    if (!this.held || event.isComposing || !event.cancelable || inBox()) return;
    if (command) this.hold(event, () => document.execCommand(command, false, event.data ?? ""), true);
    else this.pass(event);
  }

  /** What we cannot do later is left to the page, but not between what was typed before and after it. */
  private pass(event: Event): void {
    if (this.typedNow && !event.type.startsWith("pointer")) this.hold(event, () => undefined, false);
    else {
      this.moved = true;
      // At once: Anki's page puts the caret at the field's end when it has read the note.
      setTimeout(() => this.held && this.moved && this.held.push(this.place()));
    }
  }

  /** A click, or a key that types nothing. */
  other(event: Event): void {
    if (this.ends(event) || event.type === "click") return;
    const { key = "", ctrlKey, metaKey, altKey, shiftKey, isComposing } = event as KeyboardEvent;
    const command = ctrlKey || metaKey || altKey;
    const rebuilt = !!this.held && this.rebuilt();
    if (isComposing || (key.length === 1 && !command && !rebuilt && !(/[ :]/.test(key) && tagInput())) || /^(Shift|Control|Alt|Meta|CapsLock|Dead|Process|Unidentified)/.test(key)) return;
    const target = event.composedPath()[0] as HTMLElement;
    // Our buttons leave the focus where it is; a tag ends as with any other click, or the edit would wait for it.
    if (event.type === "pointerdown" && target.closest?.(".sae-controls")) tagInput()?.blur();
    const move = MOVES[key];
    const edits = /^(Enter|Backspace|Delete)$/.test(key);
    const html = target.closest?.(".CodeMirror");
    if (html && (edits || command)) this.typed(); // no "input" event tells of it
    if (!this.held || !event.isTrusted || (key && inBox())) return;
    const root = target.getRootNode() as Document;
    const selected = () => root.getSelection?.() ?? document.getSelection();
    if (html && (move || edits || (command && !/^[cxv]$/i.test(key)))) {
      // The HTML view acts on the key itself, not on what it would do to a text.
      const again = new KeyboardEvent(event.type, event as KeyboardEvent);
      this.hold(event, () => target.dispatchEvent(again), edits || command);
    } else if ((rebuilt || tagInput(target)) && key !== "Tab" && (!command || move || /^(Backspace|Delete)$/.test(key))) {
      this.hold(event, () => this.tagKey(new KeyboardEvent(event.type, event as KeyboardEvent)), true);
    } else if (move && target.isContentEditable) {
      const [direction, alone, ctrl, cmd] = move;
      const by = metaKey ? cmd : command ? ctrl : alone;
      this.hold(event, () => selected()?.modify(shiftKey ? "extend" : "move", direction, by), false);
    } else if (/^(Backspace|Delete)$/.test(key) && target.isContentEditable) {
      // On a Mac no "beforeinput" event tells of Backspace. With Ctrl it takes a word.
      this.hold(event, () => erase(selected(), key, command, metaKey), true);
    } else if ((ctrlKey || metaKey) && /^a$/i.test(key) && target.isContentEditable) {
      this.hold(event, () => document.execCommand("selectAll"), false);
    } else if (key === "Tab" && !command && this.held.length) {
      this.hold(event, () => this.tab(shiftKey ? -1 : 1), false);
    } else if (!edits || command) {
      this.pass(event); // input() is asked next about the others
    }
  }

  /** Anki's page acts on some keys in a tag by itself, and says a moment later whether it did. */
  private async tagKey(event: KeyboardEvent): Promise<void> {
    const { key, shiftKey, metaKey } = event;
    const command = event.ctrlKey || event.altKey || metaKey;
    const at = tagInput();
    if (!at) return;
    at.dispatchEvent(event);
    await sleep(0);
    if (event.defaultPrevented || !tagInput()) return;
    const move = MOVES[key];
    if (move) document.getSelection()?.modify(shiftKey ? "extend" : "move", move[0], metaKey ? move[3] : command ? move[2] : move[1]);
    else if (key === "Backspace" || key === "Delete") erase(document.getSelection(), key, command, metaKey);
    else if (key.length === 1) document.execCommand("insertText", false, key);
  }

  /** To the next place that takes the keys, or the one before, as Tab does. */
  private async tab(by: number): Promise<void> {
    const all = Array.from(document.querySelectorAll<HTMLElement>("a[href],button,input,select,textarea,[tabindex],.rich-text-editable,.tag-input")).filter(
      (node) => (node.tabIndex >= 0 || node.shadowRoot || node === document.activeElement) && !node.matches(":disabled") && node.checkVisibility({ visibilityProperty: true }),
    );
    const next = all[all.indexOf(document.activeElement as HTMLElement) + by];
    if (next?.matches(".tag-add-button")) return this.openTags();
    if (next) (next.shadowRoot?.querySelector<HTMLElement>("anki-editable") ?? next).focus();
    else (document.activeElement as HTMLElement | null)?.blur();
    await sleep(0); // for the caret
  }

  /** Our ``writes``th change, made for the note that was Python's ``load``th: ``changes`` by the fields' positions, and
   * ``texts``, what Python had there before and after, for a field that has got another text since: from the user, or in
   * Anki, by a sync or another window. ``stored`` is what Anki has: the page may still have to read it. */
  write(writes: number, load: number, names: string[], changes: Record<number, string>, texts: Record<number, [string, string]> = {}, stored: string[] | null = null): void {
    this.next(() => this.calm().then(() => this.holding(async () => {
      await this.retagged();
      for (let left = TRIES; this.unsaved && left > 0; left -= 1) await this.save(); // setFields takes all fields
      const older = stored && (!this.has({ id: this.shown?.id ?? "", fields: stored }) || performance.now() - this.readAt < READING_MS);
      if (older) await this.reread(load);
      this.look();
      this.writes = writes;
      if (load !== this.load) return; // the user has gone on to another note
      const known = this.said;
      if (this.touched || older)
        for (const [ord, [before, after]] of Object.entries(texts)) {
          const now = known[Number(ord)];
          if (now !== before) changes[Number(ord)] = rebased(before, after, now) ?? now;
        }
      const changed = (fields: string[]) => fields.map((text, ord) => changes[ord] ?? text);
      const late = (fields: string[]) => fields.some((text, ord) => text === known[ord] && text !== (changes[ord] ?? text));
      try {
        for (let left = TRIES; left > 0; left -= 1) {
          this.late = left > 1 ? late : null;
          this.anki.setFields(names, changed(this.anki.getNoteInfo().fields));
          await this.store();
          this.said = []; // tell it anyway: what the user typed just before our change, Python took for old
          this.look(); // Anki may store it a little differently, and the user may have typed elsewhere
          await this.settle(load);
          this.look();
          if (load !== this.load || !this.late?.(this.anki.getNoteInfo().fields)) return;
        }
      } finally {
        this.late = null;
      }
    })));
  }

  /** Is this what the page has, or has stored itself a moment ago? Then a newer notice is on its way. */
  private has(now: { id: string; fields: string[] | null } | null): boolean {
    const { id, fields } = this.anki.getNoteInfo();
    if (now?.id !== id || !now.fields) return false;
    const text = JSON.stringify(now.fields);
    return text === JSON.stringify(fields) || this.ours.some(([at, mine]) => mine === text && performance.now() - at < OURS_MS);
  }

  /** Python's word, before Anki tells its page that a note was stored. */
  stored(id: string, fields: string[] | null, names: string[] = []): void {
    this.now = { id, fields, names };
  }

  /** Anki has stored a note, and its page would read its own anew: over what is typed until then, and with the caret put
   * at the field's end. True if it has to, for it does not have what is stored, or an older reading is to be ended. */
  reads(changes: { notetype?: boolean }): boolean {
    const { now, base } = this;
    this.now = null;
    this.base = now?.id === this.shown?.id ? (now?.fields ?? null) : null;
    try {
      if (this.has(now) && !changes.notetype && !this.loading && performance.now() - this.readAt > READING_MS) return false;
      if (now?.names.length && this.base && base && this.unsaved && this.touched && !changes.notetype && !this.loading) {
        this.merge(now.names, base, this.base);
        return false;
      }
    } catch {
      // no note yet
    }
    this.readings += 1;
    this.readAt = performance.now();
    // The keys wait for it. Ours ends Anki's own, which says to nobody when it is over.
    const { load, shown } = this;
    if (shown && shown.id === now?.id && shown.id !== NEW && !changes.notetype && !this.loading && !this.waiting)
      this.next(() => this.holding(() => this.reread(load)));
    return true;
  }

  /** Somebody else has stored the note, such as a trigger or a sync, while the user types into it: ``base`` was there
   * before, ``theirs`` is now. The page takes that over with what was typed since. Where both have changed the same
   * words, the user's stay. */
  private merge(names: string[], base: string[], theirs: string[]): void {
    const { load } = this;
    this.next(() => this.calm().then(() => this.holding(async () => {
      if (load !== this.load) return;
      for (let left = TRIES; this.unsaved && left > 0; left -= 1) await this.save(); // setFields takes all fields
      if (load !== this.load) return;
      const mine = this.anki.getNoteInfo().fields;
      const both = mine.map((text, ord) => (theirs[ord] === base[ord] ? text : (rebased(base[ord], theirs[ord], text) ?? text)));
      if (both.every((text, ord) => text === mine[ord])) return;
      this.anki.setFields(names, both);
      await this.store();
      this.look();
    })));
  }

  /** The user has undone something in Anki: the text from before our change is no old reading then, it is to stay. */
  undid(): void {
    this.ours = [];
    this.base = null;
    this.late = null;
  }

  /** Until the page has what Anki has stored. After each save the page reads the note anew, and a slow machine is still at
   * it when the next change comes: the text from before that change then takes its place, even in the middle of its save,
   * which stores nothing. A new reading ends all that are on their way. */
  private async settle(load: number): Promise<void> {
    if (this.shown?.id === NEW) return sleep(SETTLE_MS);
    if (this.unsaved) await this.save(); // what the user typed meanwhile
    await this.reread(load);
  }

  /** A tag that was ended while Anki's page read the note is stored, but not in what the page then has, and our save
   * would put that over it. So the page reads the note once more. What was typed in a field before is not lost: Anki
   * stored it when the focus went to the tag. */
  private async retagged(): Promise<void> {
    if (!this.tags || this.shown?.id === NEW) return;
    this.tags = this.unsaved = false;
    await this.reread(this.load);
  }

  /** The page has the last note's tags in this one: it reads it once more, and no key is pressed before it is ``done``. */
  anew(done: () => void): void {
    const reads = async (): Promise<void> => {
      await this.loading?.catch(() => undefined); // it still shows the rest
      this.look();
      await this.reread(this.load);
    };
    this.next(() => this.holding(() => Promise.race([reads(), sleep(LEAVE_MS)]).finally(done)));
  }

  private async reread(load: number): Promise<void> {
    // Anki begins one after ours when it hears late of what was stored: once more, or it would take away what is typed next.
    for (let left = TRIES; left > 0 && load === this.load; left -= 1) {
      const { readings } = this;
      const whole = await (this.loading ?? this.anki.reloadNote()).then(
        () => true,
        () => false,
      );
      if (whole && readings === this.readings) return void (this.readAt = -Infinity); // it has ended all others
    }
  }

  private save(): Promise<void> {
    this.unsaved = false;
    return this.store();
  }

  private async store(): Promise<void> {
    this.saving = this.silent = true;
    try {
      const stored = this.anki.saveNow();
      this.saving = false;
      await stored;
      this.ours = [...this.ours.slice(-9), [performance.now(), JSON.stringify(this.anki.getNoteInfo().fields)]];
    } finally {
      this.saving = this.silent = false;
    }
  }

  private next(work: () => Promise<void>): void {
    this.waiting += 1;
    this.last = this.last
      .then(work)
      .catch((error: unknown) => {
        setTimeout(() => {
          throw error; // into the log
        });
      })
      .then(() => void (this.waiting = Math.max(0, this.waiting - 1)));
  }
}

type Tell = (message: string, ...more: unknown[]) => unknown;
type Ask = typeof fetch;
const urlOf = (what: RequestInfo | URL): string => (what instanceof Request ? what.url : String(what));

/** What Anki's page has asked for, such as its saves, or what waits for its turn. */
export class Queue {
  last: Promise<unknown> | null = null;

  /** Nothing is left, or it has taken LEAVE_MS. */
  async over(): Promise<void> {
    const limit = sleep(LEAVE_MS).then(() => true);
    while (this.last && !(await Promise.race([this.last.then(() => false), limit])));
  }
}

/** Anki's page sends a save while the one before is on its way, such as a field's and then the tag's, and a busy
 * computer may store the first one last: over the tag. So each waits for the answer to the one before, but not for ever.
 * ``failed`` hears of a save that Anki answered with an error, such as on a full disk. */
export function inTurn(ask: Ask, failed: (save: BodyInit) => void = () => undefined, queue = new Queue()): Ask {
  return (...asked) => {
    if (!urlOf(asked[0]).endsWith("/updateNotes")) return ask(...asked);
    const send = () => ask(...asked);
    const mine = queue.last ? Promise.race([queue.last, sleep(LEAVE_MS)]).then(send) : send();
    const over: Promise<unknown> = mine.then(
      (answer) => {
        const save = asked[1]?.body;
        if (!answer.ok && save) failed(save);
      },
      () => undefined,
    ).then(() => queue.last === over && (queue.last = null));
    queue.last = over;
    return mine;
  };
}

/** Anki's page has a field's text made ready for the note when the field is left, and again after the next letters, and puts
 * in what it gets: an older text that comes last takes those letters away. So each waits for the one before, but not for
 * ever, and for nothing else: Anki's page leaves its fields one after the other, and one that is late writes its text into
 * the note that is shown by then. ``stored`` is over once the page has put in all and asked for the save. */
export function inOrder(ask: Ask, stored = new Queue()): Ask {
  let last: Promise<unknown> | null = null;
  let used: (() => void)[] = [];
  return (...asked) => {
    const url = urlOf(asked[0]);
    if (/\/(updateNotes|noteFieldsCheck)$/.test(url)) {
      for (const done of used) done();
      used = [];
    }
    if (!url.endsWith("/decodeIriPaths")) return ask(...asked);
    const answer = ask(...asked).then(async (got) => {
      await got.clone().arrayBuffer(); // all of it is here: the page has it at once
      return got;
    });
    const mine = last ? Promise.race([last, sleep(LEAVE_MS)]).then(() => answer) : answer;
    answer.catch(() => undefined); // told below, once it is its turn
    const over: Promise<unknown> = mine.then(() => sleep(0), () => undefined).then(() => last === over && (last = null));
    last = over;
    const put = (): Promise<unknown> => Promise.race([new Promise<void>((done) => used.push(done)), sleep(USED_MS)]);
    const saved: Promise<unknown> = mine.then(put, () => undefined).then(() => stored.last === saved && (stored.last = null));
    stored.last = saved;
    return mine;
  };
}

/** Protobuf's message with one text, which is its field 1. */
export function textMessage(text: string): Uint8Array<ArrayBuffer> {
  const bytes = new TextEncoder().encode(text);
  const size: number[] = [];
  let left = bytes.length;
  for (; left > 127; left >>>= 7) size.push((left & 127) | 128);
  const message = new Uint8Array(2 + size.length + bytes.length);
  message.set([10, ...size, left]);
  message.set(bytes, 2 + size.length);
  return message;
}

/** One loading of a note by Anki's page, which asks for all the note's texts with one AbortSignal. */
interface Loading {
  id: string | null; // the page tells none until it has shown its first one
  signal: AbortSignal;
  answers: Promise<Response>[];
  answered: boolean; // the page has them all, and goes on
  ready: Promise<void>;
  over: Promise<void>;
  end: () => void;
}

/** Anki's page has the next note before it shows its texts, and on a slow computer much later: a field that is left in
 * between puts the text it still shows, the last note's, into the next note, and stores it. So nothing is stored of a note
 * whose texts are not shown yet, and the page gets the one that the field came with: when it puts that in does not matter.
 *
 * A loading shows its texts just before it asks for getMetaJson. That request does not say whose it is, and a loading that
 * was called off goes on if it had all its answers. So one waits for the other, and gets all answers at once or none:
 * whoever asks is the one that has them. Not for ever: what is typed must be stored, should another version of Anki never
 * ask. ``ends``: Anki says that it has loaded the note ``id``. ``left``: the page is about to ask for that field's text.
 *
 * The tags that the page still shows get into the next note in the same way, and there we cannot take them out again. So
 * that note is read ``anew``, which calls ``done``, and until then nothing is stored of it either. */
export function onlyShown(ask: Ask, now: () => NoteInfo, anew: (done: () => void) => void): { ask: Ask; left(ord: number): void; ends(id: string): void } {
  const loadings: Loading[] = [];
  const unshown = new Map<string, string[]>();
  let shown: string | null = null;
  let leaves: number | null = null;
  let text = false; // the next save is that of a field, not of the tags
  let mistagged: string | null = null;
  let asked = 0; // what a loading still waits for before it shows its texts

  const there = (): NoteInfo | null => {
    try {
      return now();
    } catch {
      return null; // no note has been shown yet
    }
  };
  const begins = (signal: AbortSignal): Loading => {
    const note = there();
    const id = note?.id ?? null;
    let end = (): void => undefined;
    const over = new Promise<void>((done) => (end = done));
    const before = loadings.map((other) => other.over);
    const mine: Loading = { id, signal, answers: [], answered: false, ready: Promise.resolve(), over, end };
    if (note && (shown !== id || loadings.some((other) => other.id !== id))) unshown.set(note.id, [...note.fields]); // those it came with
    void over.then(() => loadings.splice(loadings.indexOf(mine), 1));
    mine.ready = Promise.all(before).then(async () => {
      const got = await Promise.all(mine.answers);
      signal.throwIfAborted();
      if (!got.every((answer) => answer.ok)) return end(); // it shows nothing
      mine.answered = true;
      void limit(mine);
    });
    mine.ready.catch(end);
    loadings.push(mine);
    return mine;
  };
  const limit = async (loading: Loading): Promise<void> => {
    do await sleep(LEAVE_MS);
    while (asked > 0);
    if (loadings.includes(loading)) shows(loading);
  };
  const shows = (loading: Loading): void => {
    const others = loadings.filter((other) => other !== loading);
    shown = loading.id ?? (others.length ? null : (there()?.id ?? null));
    if (shown !== null && !others.some((other) => other.id === shown)) {
      const id = shown;
      const own = unshown.get(id);
      const given = (): unknown => unshown.get(id) === own && unshown.delete(id);
      if (mistagged === id) anew(given);
      else given();
      mistagged = null;
    }
    loading.end();
  };
  /** Anki's answer, whole, as the page would get no more of it once the loading is called off. */
  const whole = async (answer: Promise<Response>): Promise<Response> => {
    const got = await answer;
    const body = await got.arrayBuffer();
    return new Response(body.byteLength ? body : null, { status: got.status, headers: got.headers });
  };
  const cameWith = (note: NoteInfo | null): string[] | undefined => (note ? unshown.get(note.id) : undefined);

  const guarded: Ask = (...request) => {
    const method = /[^/]*$/.exec(urlOf(request[0]))![0];
    const signal = request[1]?.signal;
    if (method === "encodeIriPaths" && signal) {
      const loading = loadings.find((other) => other.signal === signal) ?? begins(signal);
      const answer = whole(ask(...request));
      loading.answers.push(answer);
      return loading.ready.then(() => answer);
    }
    if (method === "getProfileConfigJson") {
      asked += 1;
      return ask(...request).finally(() => (asked -= 1));
    }
    if (method === "getMetaJson") {
      const loading = loadings.find((other) => other.answered);
      if (loading) shows(loading);
    } else if (method === "decodeIriPaths") {
      text = true;
      const own = leaves === null ? undefined : cameWith(there())?.[leaves];
      if (own !== undefined) return Promise.resolve(new Response(textMessage(own)));
    } else if (method === "updateNotes") {
      const note = there();
      const texts = cameWith(note);
      const tags = !text;
      text = false;
      if (texts) {
        for (const [ord, own] of texts.entries()) note!.fields[ord] = own;
        if (tags) mistagged = note!.id;
        return Promise.resolve(new Response(new Uint8Array()));
      }
    }
    return ask(...request);
  };
  const left = (ord: number): void => {
    leaves = ord;
    queueMicrotask(() => (leaves = null)); // it asks at once
  };
  const ends = (id: string): void => {
    const loading = loadings.find((other) => other.answered && other.id === id);
    if (loading) shows(loading);
  };
  return { ask: guarded, left, ends };
}

const coded = async (body: Response): Promise<string> =>
  btoa(Array.from(new Uint8Array(await body.arrayBuffer()), (byte) => String.fromCharCode(byte)).join(""));

/** Anki's answer to Add names the new note: Python hears of it before the page goes on to the next one. */
export function tellsOfAdded(ask: Ask, added: (answer: Response) => Promise<void>): Ask {
  return async (...asked) => {
    const answer = await ask(...asked);
    if (urlOf(asked[0]).endsWith("/addNote") && answer.ok) await added(answer.clone());
    return answer;
  };
}

export function start(page: AnkiPage & { __snappyN?: NotePage; bridgeCommand?: Tell; fetch?: Ask }, send: (message: NewEditorCommand) => void): void {
  const notes = (page.__snappyN = new NotePage(page, send));
  const queue = new Queue();
  const texts = new Queue(); // made ready for the note
  // Anki's own timer and its saveNow can wait for the same save. Then the timer takes what was typed since, and saveNow goes
  // on without it: those letters are not in the note yet.
  const waits = (): boolean => !!(texts.last || queue.last);
  const over = async (): Promise<void> => {
    if (texts.last) await texts.over(); // it ends with the save
    if (queue.last) await queue.over();
  };
  let shown: ReturnType<typeof onlyShown> | null = null;
  const load = page.loadNote;
  if (load) {
    page.loadNote = async (...args) => {
      const { nid } = (args[0] ?? {}) as { nid?: unknown };
      const loading = (notes.loading = load(...args));
      try {
        await loading;
        if (nid) shown?.ends(String(nid));
      } finally {
        if (notes.loading === loading) notes.loading = null;
      }
      notes.look();
    };
  }
  const heard = page.anki?.onOperationDidExecute;
  if (heard)
    page.anki!.onOperationDidExecute = (changes) => heard(changes.noteText && !notes.reads(changes) ? { ...changes, noteText: false } : changes);
  if (page.fetch) {
    const ask = page.fetch.bind(page);
    const counted: Ask = (...asked) => ask(...asked).finally(() => (notes.heard += 1));
    shown = onlyShown(
      inTurn(counted, async (save) => send({ cmd: "unstored", request: await coded(new Response(save)) }), queue),
      () => page.getNoteInfo(),
      (done) => notes.anew(done),
    );
    page.fetch = tellsOfAdded(
      inOrder(shown.ask, texts),
      async (answer) => send({ cmd: "added", answer: await coded(answer) }),
    );
  }
  const save = page.saveNow;
  page.saveNow = (...args) =>
    notes.others(async () => {
      await save.apply(page, args);
      if (waits()) await over(); // no edit of ours before Anki has its "saved"
    });
  const tell = page.bridgeCommand;
  // Anki's page waits for its fields only, and not always, and Python closes the window at "saved": a tag's save that still
  // waits for its turn would be gone with the page.
  if (tell)
    page.bridgeCommand = (message, ...more) => {
      const field = /^(?:key|blur):(\d+)$/.exec(message);
      if (field) shown?.left(Number(field[1]));
      if (notes.silences(message)) return undefined;
      if (message !== "saved" || !waits()) return tell(message, ...more);
      return void over().then(() => tell(message, ...more));
    };
  notes.look();
  document.addEventListener("input", (event) => notes.typed(event), true);
  document.addEventListener("beforeinput", (event) => notes.input(event), true);
  for (const type of ["compositionstart", "compositionend"]) document.addEventListener(type, (event) => notes.composes(event), true);
  for (const type of ["keydown", "pointerdown", "pointerup", "click"]) document.addEventListener(type, (event) => notes.other(event), true);
  setInterval(() => document.hidden || notes.look(), LOOK_MS);
}

const { pycmd } = window as unknown as { pycmd?: (message: string) => void };
if (pycmd) start(window as unknown as AnkiPage, (message) => pycmd(`snappy:${JSON.stringify(message)}`));
