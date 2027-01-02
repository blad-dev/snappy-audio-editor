// Our script in Anki's new editor (SPEC C39), with a stand-in for what Anki's page offers.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { CALM_MS, inOrder, inTurn, LEAVE_MS, LOOK_MS, NotePage, Queue, READING_MS, SETTLE_MS, type NoteInfo, rebased, start, tellsOfAdded, USED_MS, textMessage } from "../src/editor/svelte";

type Said = { load: number; typed?: boolean; writes: number; id: string; fields: string[]; answers?: number };

/** Anki's page: like it, it stores a change 600 ms later, or on saveNow. */
class Page {
  note: NoteInfo | null = { id: "7", mid: "1", fields: ["[sound:a.mp3]", "back"] };
  typed = new Map<number, string>();
  stored: string[] | null = null; // what Anki has, once something was saved
  reloads = 0;
  __snappyN?: NotePage;

  getNoteInfo(): NoteInfo {
    if (!this.note) throw new TypeError("no note");
    return { ...this.note };
  }

  setFields(_names: string[], values: string[]): void {
    values.forEach((text, ord) => {
      if (text !== this.note?.fields[ord]) this.typed.set(ord, text);
    });
  }

  async saveNow(): Promise<void> {
    await Promise.resolve();
    for (const [ord, text] of this.typed) if (this.note) this.note.fields[ord] = text;
    if (this.typed.size) this.stored = this.note && [...this.note.fields];
    this.typed.clear();
  }

  /** The page has asked for the note, and gets it ``ms`` later as it is now, unless it asks once more. */
  read(ms: number): void {
    const { reloads, note } = this;
    const old = { ...note!, fields: [...note!.fields] };
    setTimeout(() => {
      if (reloads === this.reloads) this.note = old;
    }, ms);
  }

  async reloadNote(): Promise<void> {
    this.reloads += 1;
    await Promise.resolve();
    if (this.note && this.stored) this.note = { ...this.note, fields: [...this.stored] };
  }
}

let page: Page;
let said: Said[];
let notes: NotePage;
const settled = () => vi.advanceTimersByTimeAsync(SETTLE_MS * 4);

beforeEach(() => {
  vi.useFakeTimers();
  page = new Page();
  said = [];
  notes = new NotePage(page, (message) => said.push(message as Said));
});

afterEach(() => vi.useRealTimers());

describe("Add while something runs in the toolbar (SPEC C65)", () => {
  const win = window as { __snappy?: { busy: unknown } };
  let added: number;
  let button: HTMLButtonElement;
  const listen = (event: Event) => notes.other(event);

  beforeEach(() => {
    page.note = { id: "0", mid: "1", fields: ["[sound:a.mp3]", "back"] };
    notes.look();
    document.addEventListener("click", listen, true); // not start(), whose listeners stay for the other tests
    said.length = added = 0;
    document.body.innerHTML = '<button class="action-button">Add</button>';
    button = document.querySelector("button")!;
    button.addEventListener("click", () => (added += 1));
    win.__snappy = { busy: {} };
  });

  afterEach(() => {
    delete win.__snappy;
    document.removeEventListener("click", listen, true);
  });

  it("asks Python once, and is pressed again when that says so, whatever else still runs", async () => {
    button.click();
    button.click();
    await settled();
    expect([said, added]).toEqual([[{ cmd: "adding" }], 0]);
    notes.add(true);
    await settled();
    expect([said.length, added]).toEqual([1, 1]);
  });

  it("is forgotten when the edit has failed, and can be pressed again", async () => {
    button.click();
    notes.add(false);
    await settled();
    expect(added).toBe(0);
    win.__snappy!.busy = null;
    button.click();
    expect([said.length, added]).toEqual([1, 1]);
  });

  it("still waits once Python has let go of the toolbar and its answer is on the way", () => {
    button.click();
    win.__snappy!.busy = null;
    button.click();
    expect(added).toBe(0);
  });

  it("is no matter of a note that is stored already", () => {
    page.note = { id: "7", mid: "1", fields: ["[sound:a.mp3]", "back"] };
    notes.look();
    said.length = 0;
    button.click();
    expect([said, added]).toEqual([[], 1]);
  });
});

describe("what Python is told", () => {
  it("nothing before there is a note, then the note, once", () => {
    const { note } = page;
    page.note = null;
    notes.look();
    expect(said).toEqual([]);
    page.note = note;
    notes.look();
    notes.look();
    expect(said).toEqual([{ cmd: "note", load: 1, writes: 0, id: "7", mid: "1", fields: ["[sound:a.mp3]", "back"] }]);
  });

  it("whether the user typed into this note: Anki's page changes fields by itself, too", () => {
    notes.look();
    page.note!.fields = ["", "back"];
    notes.look();
    notes.typed();
    page.note!.fields = ["a", "back"];
    notes.look();
    page.note = { id: "8", mid: "2", fields: ["", ""] };
    notes.look();
    expect(said.map(({ typed }) => typed)).toEqual([undefined, undefined, true, undefined]);
  });

  it("a changed field belongs to the same note, also when Anki has read it anew", () => {
    notes.look();
    page.note!.fields[1] = "Rückseite";
    notes.look();
    page.note = { id: "7", mid: "1", fields: ["", "Rückseite"] };
    notes.look();
    expect(said.map(({ load, fields }) => [load, ...fields])).toEqual([
      [1, "[sound:a.mp3]", "back"],
      [1, "[sound:a.mp3]", "Rückseite"],
      [1, "", "Rückseite"],
    ]);
  });

  it("a field too many, left over from the note before, is corrected", () => {
    page.note = { id: "8", mid: "2", fields: ["[sound:b.mp3]", "back", "left over"] };
    notes.look();
    page.note = { id: "8", mid: "2", fields: ["[sound:b.mp3]", "back"] };
    notes.look();
    expect(said.map(({ load, fields }) => [load, fields.length])).toEqual([[1, 3], [1, 2]]);
  });

  it("the next note in the Add window is another one, although neither has an id", () => {
    page.note = { id: "0", mid: "1", fields: ["", ""] };
    notes.look();
    page.note.fields[0] = "[sound:b.mp3]";
    notes.look();
    page.note = { id: "0", mid: "1", fields: ["", ""] };
    notes.look();
    expect(said.map(({ load }) => load)).toEqual([1, 1, 2]);
  });

  it("an answer comes also when nothing changed, and with what was just typed if asked for", async () => {
    notes.look();
    page.typed.set(1, "typed");
    notes.ask(3, false);
    notes.ask(4, true);
    await settled();
    expect(said.slice(1).map(({ answers, fields }) => [answers, fields[1]])).toEqual([
      [3, "back"],
      [4, "typed"],
    ]);
  });
});

describe("our change", () => {
  it("is stored at once and does not come back as the user's", async () => {
    notes.look();
    notes.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    await settled();
    notes.look();
    expect(page.note?.fields).toEqual(["[sound:b.mp3]", "back"]);
    expect(said.slice(1)).toEqual([{ cmd: "note", load: 1, writes: 1, id: "7", mid: "1", fields: ["[sound:b.mp3]", "back"] }]);
  });

  it.each([
    ["the same sound", "from the phone [sound:a.mp3]", "from the phone [sound:b.mp3]"],
    ["another sound", "from the phone [sound:c.mp3]", "from the phone [sound:c.mp3]"],
  ])("leaves what a sync has just stored, with %s, though the page has not read it yet", async (_what, text, wanted) => {
    notes.look();
    page.stored = [text, "also there"];
    notes.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" }, { 0: ["[sound:a.mp3]", "[sound:b.mp3]"] }, [text, "also there"]);
    await settled();
    expect(page.stored).toEqual([wanted, "also there"]);
    expect(page.note?.fields).toEqual([wanted, "also there"]);
    expect(said[said.length - 1]!.fields).toEqual([wanted, "also there"]);
  });

  it("reads nothing anew when the page has what is stored", async () => {
    notes.look();
    const reread = async (stored: string[] | null): Promise<number> => {
      const { reloads } = page;
      notes.write(1, 1, ["Front", "Back"], {}, {}, stored);
      await settled();
      return page.reloads - reloads;
    };
    expect(await reread([...page.note!.fields])).toBe(await reread(null));
  });

  it("ends an older reading of the note, which would bring back the text from before", async () => {
    notes.look();
    page.read(2 * SETTLE_MS);
    notes.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    await settled();
    notes.look();
    expect(page.note?.fields).toEqual(["[sound:b.mp3]", "back"]);
    expect(said.slice(1).map(({ fields }) => fields[0])).toEqual(["[sound:b.mp3]"]);
  });

  it("is made again when an older reading came in the middle of the save, though the field looks changed", async () => {
    let shown = ""; // Anki's field, which takes only another text for a change
    const { setFields, saveNow, reloadNote } = page;
    page.setFields = (names, values) => {
      if (values[0] !== shown) setFields.call(page, names, values);
      shown = values[0]!;
    };
    page.reloadNote = async () => {
      await reloadNote.call(page);
      shown = page.note!.fields[0]!;
    };
    page.stored = ["[sound:a.mp3]", "back"];
    page.saveNow = async () => {
      page.typed.clear();
      page.saveNow = saveNow;
    };
    notes.look();
    notes.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    await settled();
    expect(page.stored).toEqual(["[sound:b.mp3]", "back"]);
    expect(said.map(({ fields }) => fields[0])).toEqual(["[sound:a.mp3]", "[sound:b.mp3]"]);
  });

  it("keeps what the user types while Anki stores it", async () => {
    const { saveNow } = page;
    page.saveNow = async () => {
      page.saveNow = saveNow;
      await saveNow.call(page);
      page.typed.set(1, "typed");
      notes.typed();
    };
    notes.look();
    notes.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    await settled();
    expect(page.note?.fields).toEqual(["[sound:b.mp3]", "typed"]);
  });

  it("is followed by the next one also when Anki's own reading ends ours", async () => {
    notes.look();
    page.reloadNote = () => Promise.reject(new DOMException("signal is aborted without reason", "AbortError"));
    notes.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    notes.write(2, 1, ["Front", "Back"], { 0: "[sound:c.mp3]" });
    await settled();
    expect(said.map(({ writes, fields }) => [writes, fields[0]])).toEqual([
      [0, "[sound:a.mp3]"],
      [1, "[sound:b.mp3]"],
      [2, "[sound:c.mp3]"],
    ]);
  });

  it("does not end the reading of the note that Anki goes on to", async () => {
    const next = { id: "8", mid: "1", fields: ["[sound:c.mp3]", ""] };
    const loadNote = () => new Promise<void>((done) => setTimeout(() => done(void (page.note = next)), SETTLE_MS));
    const anki = Object.assign(page, { loadNote });
    start(anki, (message) => said.push(message as Said));
    page.__snappyN!.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    void anki.loadNote();
    await settled();
    expect([page.reloads, page.stored]).toEqual([0, ["[sound:b.mp3]", "back"]]);
    page.__snappyN!.write(2, 2, ["Front", "Back"], { 0: "[sound:d.mp3]" });
    await settled();
    expect([page.reloads, page.note?.fields[0]]).toEqual([1, "[sound:d.mp3]"]);
  });

  it("does not have a note in the Add window read anew, which would empty it", async () => {
    page.note = { id: "0", mid: "1", fields: ["[sound:a.mp3]", "back"] };
    notes.look();
    notes.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    await settled();
    expect([page.reloads, page.note.fields[0]]).toEqual([0, "[sound:b.mp3]"]);
  });

  it("does not look like the user's change while Anki's page shows the note as it was before", async () => {
    const { saveNow } = page;
    let late = 2;
    page.saveNow = async () => {
      await saveNow.call(page);
      if (late > 0) page.note = { id: "7", mid: "1", fields: ["[sound:a.mp3]", "back"] };
      late -= 1;
    };
    start(page, (message) => said.push(message as Said));
    page.__snappyN!.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    for (let ms = 0; ms < 3 * LOOK_MS; ms += 10) {
      await vi.advanceTimersByTimeAsync(10);
      page.__snappyN!.look(); // as when Anki has loaded it
    }
    expect(said.map(({ writes, fields }) => [writes, fields[0]])).toEqual([[0, "[sound:a.mp3]"], [1, "[sound:b.mp3]"]]);
  });

  // In ms after ours: when Anki's own reading begins, and when the keys are free. Ours takes 100.
  it.each([
    ["Anki begins a reading after ours", 60, { noteText: true }, 160, 2],
    ["Anki hears of something else", 60, {}, 100, 1],
    ["ours ends with an error", 60, "error", 160, 2],
  ])("holds the keys until the page has read the note: %s", async (_when, at, what, free, readings) => {
    // As in Anki: a new reading ends the one before, which says nothing of that, and sets the fields when it is through.
    let ended: (error?: Error) => void = () => undefined;
    const reading = (ms: number): Promise<void> => {
      ended();
      return new Promise((done, stop) => {
        const over = setTimeout(() => done(void (page.note = { ...page.note!, fields: [...page.stored!] })), ms);
        ended = (error) => (clearTimeout(over), error ? stop(error) : done());
      });
    };
    page.reloadNote = () => ((page.reloads += 1), reading(100));
    const original = vi.fn((changes: { noteText?: boolean }) => void (changes.noteText && reading(100)));
    const anki = { onOperationDidExecute: original };
    start(Object.assign(page, { anki }), (message) => said.push(message as Said));
    page.__snappyN!.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    await vi.waitUntil(() => page.reloads === 1, { interval: 1 });
    const held = () => (page.__snappyN as unknown as { held: unknown }).held !== null;
    await vi.advanceTimersByTimeAsync(at);
    if (typeof what === "string") ended(new Error(what));
    else anki.onOperationDidExecute(what);
    expect(original).toHaveBeenCalledTimes(typeof what === "string" ? 0 : 1);
    await vi.advanceTimersByTimeAsync(free - at - 5);
    expect([page.reloads, held()]).toEqual([readings, true]);
    await vi.advanceTimersByTimeAsync(10);
    expect([page.reloads, held()]).toEqual([readings, false]);
  });

  it.each([
    ["the page has it already", ["[sound:a.mp3]", "back"], {}, false],
    ["a trigger has changed it", ["[sound:t.mp3]", "back"], {}, true],
    ["Python knows of other tags", null, {}, true],
    ["its note type has changed", ["[sound:a.mp3]", "back"], { notetype: true }, true],
    ["it is another note", ["[sound:a.mp3]", "back"], { id: "8" }, true],
  ])("has the note read anew only for something new: %s", (_what, fields, { id = "7", ...more }: { id?: string; notetype?: boolean }, reads) => {
    const heard = vi.fn();
    const anki = { onOperationDidExecute: heard };
    start(Object.assign(page, { anki }), (message) => said.push(message as Said));
    page.__snappyN!.stored(id, fields);
    anki.onOperationDidExecute({ noteText: true, note: true, ...more } as never);
    expect(heard).toHaveBeenLastCalledWith({ noteText: reads, note: true, ...more });
    anki.onOperationDidExecute({ noteText: true } as never); // of which Python has said nothing
    expect(heard).toHaveBeenLastCalledWith({ noteText: true });
  });

  it.each([
    ["a trigger has changed the note", { noteText: true }, "7", true],
    ["another note was stored", { noteText: true }, "8", false],
    ["the note type has changed", { noteText: true, notetype: true }, "7", false],
  ])("holds the keys while Anki's page reads the note: %s", async (_what, changes, id, holds) => {
    const anki = { onOperationDidExecute: (changes: { noteText?: boolean }) => void (changes.noteText && page.reloadNote()) };
    start(Object.assign(page, { anki }), (message) => said.push(message as Said));
    const notes = page.__snappyN!;
    notes.look();
    const { reloadNote } = page;
    page.reloadNote = async () => {
      await new Promise((done) => setTimeout(done, 100));
      await reloadNote.call(page);
    };
    const held = () => (notes as unknown as { held: unknown }).held !== null;
    page.stored = ["[sound:t.mp3]", "back"];
    notes.stored(id, page.stored);
    anki.onOperationDidExecute(changes as never);
    await vi.advanceTimersByTimeAsync(50);
    expect(held()).toBe(holds);
    await vi.advanceTimersByTimeAsync(400);
    expect([held(), page.note!.fields[0]]).toEqual([false, "[sound:t.mp3]"]);
  });

  it("lets Anki read the note as long as an older reading may still be on its way", async () => {
    const heard = vi.fn();
    const anki = { onOperationDidExecute: heard };
    start(Object.assign(page, { anki }), (message) => said.push(message as Said));
    const reads = (fields: string[]): unknown => {
      page.__snappyN!.stored("7", fields);
      anki.onOperationDidExecute({ noteText: true } as never);
      return heard.mock.lastCall![0].noteText;
    };
    expect([reads(["[sound:t.mp3]", "back"]), reads(["[sound:a.mp3]", "back"])]).toEqual([true, true]);
    await vi.advanceTimersByTimeAsync(READING_MS + 1);
    expect(reads(["[sound:a.mp3]", "back"])).toBe(false);
  });

  it("is not read over what is typed next when Anki hears late of it, or of the one before", async () => {
    const heard = vi.fn();
    const anki = { onOperationDidExecute: heard };
    start(Object.assign(page, { anki }), (message) => said.push(message as Said));
    const notes = page.__snappyN!;
    const reads = (fields: string[]): unknown => {
      notes.stored("7", fields);
      anki.onOperationDidExecute({ noteText: true } as never);
      return heard.mock.lastCall![0].noteText;
    };
    expect(reads(["[sound:t.mp3]", "back"])).toBe(true); // a trigger's; our own reading of the note ends that one
    notes.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    await settled();
    notes.write(2, 1, ["Front", "Back"], { 0: "[sound:c.mp3]" });
    await settled();
    expect([reads(["[sound:b.mp3]", "back"]), reads(["[sound:c.mp3]", "back"])]).toEqual([false, false]);
    notes.undid();
    expect(reads(["[sound:b.mp3]", "back"])).toBe(true);
  });

  it.each([
    ["another field", ["[sound:a.mp3]", "back abc"], ["[sound:t.mp3]", "back"], ["[sound:t.mp3]", "back abc"]],
    ["the same field", ["[sound:a.mp3] abc", "back"], ["[sound:t.mp3]", "back"], ["[sound:t.mp3] abc", "back"]],
    ["the same words", ["[sound:a.mp3]", "mine"], ["[sound:a.mp3]", "theirs"], ["[sound:a.mp3]", "mine"]],
  ])("a change from elsewhere takes nothing away that is being typed: %s", async (_what, typed, theirs, both) => {
    const heard = vi.fn();
    const anki = { onOperationDidExecute: heard };
    start(Object.assign(page, { anki }), (message) => said.push(message as Said));
    const notes = page.__snappyN!;
    page.setFields([], typed);
    notes.typed();
    page.stored = theirs;
    notes.stored("7", theirs, ["Front", "Back"]);
    anki.onOperationDidExecute({ noteText: true } as never);
    expect(heard.mock.lastCall![0].noteText).toBe(false); // Anki's page would have read the note over it
    await vi.advanceTimersByTimeAsync(CALM_MS + SETTLE_MS * 4);
    expect([page.note!.fields, page.stored]).toEqual([both, both]);
  });

  it("an Undo in Anki is read, also while the user types", () => {
    const heard = vi.fn();
    const anki = { onOperationDidExecute: heard };
    start(Object.assign(page, { anki }), (message) => said.push(message as Said));
    page.__snappyN!.typed();
    page.__snappyN!.undid();
    page.__snappyN!.stored("7", ["[sound:t.mp3]", "back"], ["Front", "Back"]);
    anki.onOperationDidExecute({ noteText: true } as never);
    expect(heard.mock.lastCall![0].noteText).toBe(true);
  });

  it("stays undone when the user undoes it in Anki right after it is stored", async () => {
    notes.look();
    const { saveNow } = page;
    let undo = true;
    page.saveNow = async () => {
      await saveNow.call(page);
      if (!undo) return page.read(0); // an old reading once more: the next edit is looked after again
      undo = false;
      page.stored = ["[sound:a.mp3]", "back"];
      notes.undid(); // Python says so before Anki's page reads the note
      await page.reloadNote();
    };
    notes.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    await settled();
    expect([page.stored?.[0], said[said.length - 1].fields[0]]).toEqual(["[sound:a.mp3]", "[sound:a.mp3]"]);
    notes.write(2, 1, ["Front", "Back"], { 0: "[sound:c.mp3]" });
    await settled();
    expect([page.stored?.[0], said[said.length - 1].fields[0]]).toEqual(["[sound:c.mp3]", "[sound:c.mp3]"]);
  });

  it("that Anki takes back again and again is told as it is in the end", async () => {
    notes.look();
    page.saveNow = async () => void (page.note = { id: "7", mid: "1", fields: ["[sound:a.mp3]", "back"] });
    notes.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    await settled();
    expect(said[said.length - 1]).toMatchObject({ writes: 1, fields: ["[sound:a.mp3]", "back"] });
  });

  it("does not take away what the user does to the field afterwards", async () => {
    notes.look();
    notes.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    await vi.advanceTimersByTimeAsync(SETTLE_MS / 2);
    page.note!.fields[0] = "";
    await settled();
    expect(page.note?.fields).toEqual(["", "back"]);
  });

  it("does not reach another note that the user has gone on to", async () => {
    notes.look();
    page.note = { id: "8", mid: "1", fields: ["[sound:c.mp3]", ""] };
    notes.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    await settled();
    expect(page.note.fields).toEqual(["[sound:c.mp3]", ""]);
    expect(said[said.length - 1]).toMatchObject({ load: 2, id: "8" });
  });

  it("leaves another note alone that the user goes on to while Anki stores it", async () => {
    const { saveNow } = page;
    page.saveNow = async () => {
      await saveNow.call(page);
      page.note = { id: "8", mid: "1", fields: ["[sound:c.mp3]", ""] };
    };
    notes.look();
    notes.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    await settled();
    expect([page.reloads, page.stored]).toEqual([0, ["[sound:b.mp3]", "back"]]);
  });

  it("leaves what the user typed into another field since, and tells Python of it", async () => {
    notes.look();
    page.typed.set(1, "typed");
    notes.typed();
    notes.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    await settled();
    expect(page.note?.fields).toEqual(["[sound:b.mp3]", "typed"]);
    expect(said[said.length - 1]).toMatchObject({ writes: 1, fields: ["[sound:b.mp3]", "typed"] });
  });

  it("leaves what the user typed into the same field since", async () => {
    notes.look();
    page.typed.set(0, "one [sound:a.mp3] two");
    notes.typed();
    notes.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" }, { 0: ["[sound:a.mp3]", "[sound:b.mp3]"] });
    await vi.advanceTimersByTimeAsync(CALM_MS);
    await settled();
    expect(page.note?.fields).toEqual(["one [sound:b.mp3] two", "back"]);
    expect(said[said.length - 1]).toMatchObject({ writes: 1, fields: ["one [sound:b.mp3] two", "back"] });
  });

  it.each([
    ["a tag", "[sound:a.mp3]", "[sound:a__1.mp3]", "x [sound:a.mp3] y", "x [sound:a__1.mp3] y"],
    ["the second of two", "[sound:a.mp3] [sound:a.mp3]", "[sound:a.mp3] [sound:b.mp3]", "[sound:a.mp3]- [sound:a.mp3]", "[sound:a.mp3]- [sound:b.mp3]"],
    ["the first of two", "[sound:a.mp3] [sound:b.mp3]", "[sound:c.mp3] [sound:b.mp3]", "z[sound:a.mp3] [sound:b.mp3]z", "z[sound:c.mp3] [sound:b.mp3]z"],
    ["a sound added at the end", "Back", "Back [sound:a.mp3]", "Backwards", "Backwards [sound:a.mp3]"],
    ["a sound added to an empty field", "", "[sound:a.mp3]", "x", "x[sound:a.mp3]"],
    ["a sound added in the middle", "[sound:a.mp3] end", "[sound:a.mp3] [sound:b.mp3] end", "[sound:a.mp3] end.", "[sound:a.mp3] [sound:b.mp3] end."],
    ["a copy taken out again", "[sound:a.mp3] [sound:b.mp3] end", "[sound:a.mp3] end", "1 [sound:a.mp3] [sound:b.mp3] end", "1 [sound:a.mp3] end"],
    ["nothing left to change", "[sound:a.mp3]", "[sound:b.mp3]", "gone", null],
    ["nothing left to change, field empty", "[sound:a.mp3]", "[sound:b.mp3]", "", null],
  ])("finds its place in a field that was typed into: %s", (_what, before, after, now, then) => {
    expect(rebased(before, after, now)).toBe(then);
    expect(rebased(before, after, before)).toBe(after);
  });

  it("reaches Python with what was typed just before, whose own message Python took for an old one", async () => {
    notes.look();
    page.note!.fields[1] = "typed";
    notes.look(); // on its way while Python sends its first change: it says 0 changes, and Python has made 1
    notes.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    await settled();
    expect(said.filter(({ writes }) => writes === 1).pop()?.fields).toEqual(["[sound:b.mp3]", "typed"]);
  });

  it("is not taken back by a look at the page while Anki still stores it", async () => {
    const store = page.saveNow.bind(page);
    page.saveNow = () => {
      notes.look();
      return store();
    };
    notes.look();
    notes.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    await settled();
    expect(new Set(said.slice(1).map(({ fields }) => fields[0]))).toEqual(new Set(["[sound:b.mp3]"]));
  });

  it("tells Anki nothing of its own save: Anki would take it for the end of the one that it waits for", async () => {
    const told: string[] = [];
    const anki = Object.assign(page, { bridgeCommand: (message: string) => void told.push(message) });
    const { saveNow } = page;
    page.saveNow = async () => {
      await saveNow.call(page);
      anki.bridgeCommand("saved"); // as Anki's page does it
    };
    start(anki, (message) => said.push(message as Said));
    const started = anki.__snappyN!;
    started.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    await vi.advanceTimersByTimeAsync(0);
    let fields: string[] = [];
    void anki.saveNow().then(() => (fields = [...page.note!.fields])); // the window closes
    await settled();
    expect(told).toEqual(["saved"]);
    expect(fields[0]).toBe("[sound:b.mp3]");
    anki.bridgeCommand("saved");
    expect(told).toHaveLength(2); // and nothing else is kept from it
  });

  it.each([0, 1, 10, 19, 20, 21, 60])("that comes %i ms after Anki began to save does not keep the end of that save from Anki", async (ms) => {
    const told: string[] = [];
    const anki = Object.assign(page, { bridgeCommand: (message: string) => void told.push(`${message} with ${page.stored?.[0]}`) });
    const { saveNow } = page;
    page.saveNow = async () => {
      await new Promise((done) => setTimeout(done, 20));
      await saveNow.call(page);
      anki.bridgeCommand("saved");
    };
    start(anki, (message) => said.push(message as Said));
    void anki.saveNow(); // the user goes on to another note
    setTimeout(() => anki.__snappyN!.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" }), ms);
    await vi.advanceTimersByTimeAsync(ms + 1000);
    // Once, and at the latest moment for it: Anki closes the window then, and an edit that waits would be lost.
    expect(told).toEqual([`saved with ${ms > 20 ? undefined : "[sound:b.mp3]"}`]);
    expect(page.note!.fields[0]).toBe("[sound:b.mp3]");
  });

  it("does not keep Anki for good when one edit follows the other", async () => {
    const told: string[] = [];
    const anki = Object.assign(page, { bridgeCommand: (message: string) => void told.push(message) });
    let writes = 0;
    page.saveNow = async (...args: unknown[]) => {
      if (args.length && !told.length) anki.__snappyN!.write((writes += 1), 1, ["Front", "Back"], { 0: `[sound:${writes}.mp3]` });
      await new Promise((done) => setTimeout(done, 20));
      anki.bridgeCommand("saved");
    };
    start(anki, (message) => said.push(message as Said));
    void (anki.saveNow as (focus: boolean) => Promise<void>)(false); // only Anki says whether the focus stays
    await vi.advanceTimersByTimeAsync(LEAVE_MS * 2);
    expect(told).toEqual(["saved"]);
    expect(writes).toBe(5);
    expect(page.typed.get(0) ?? page.note!.fields[0]).toBe("[sound:5.mp3]"); // the last one goes in after that
  });

  it("keeps Anki only once when a save of ours never ends, also when a further edit comes", async () => {
    const told: string[] = [];
    const anki = Object.assign(page, { bridgeCommand: (message: string) => void told.push(message) });
    const edit = () => anki.__snappyN!.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    page.saveNow = async (...args: unknown[]) => {
      if (!args.length) return new Promise(() => undefined);
      edit();
      anki.bridgeCommand("saved");
    };
    start(anki, (message) => said.push(message as Said));
    edit();
    await vi.advanceTimersByTimeAsync(0);
    void (anki.saveNow as (focus: boolean) => Promise<void>)(false);
    await vi.advanceTimersByTimeAsync(LEAVE_MS + 100);
    expect(told).toEqual(["saved"]);
  });

  // Like the page of a hidden window on a Mac, which gets hardly any time (2027-01-01).
  it.each([
    ["the user stays, and the page reads the note for 5 s", 1000, 5, false],
    ["the user closes, and the page reads the note for 5 s", 1000, 5, true],
    ["the user closes, and the page hears nothing for longer than we wait", LEAVE_MS * 2, 1, true],
    ["the user closes, and the page reads the note for long, but step by step", 1000, 12, true],
  ])("keeps the letters typed meanwhile when %s", async (_what, ms, steps, closes) => {
    const anki = Object.assign(page, { fetch: () => new Promise((done) => setTimeout(done, ms)) as Promise<Response> });
    page.reloadNote = async () => {
      for (let step = 0; step < steps; step += 1) await anki.fetch();
      page.typed.clear(); // it reads over what was typed
      page.note = { ...page.note!, fields: [...page.stored!] };
    };
    document.execCommand = (_command, _shown, text) => !!page.typed.set(1, (page.typed.get(1) ?? page.note!.fields[1]) + text);
    start(page, (message) => said.push(message as Said));
    page.__snappyN!.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    await vi.advanceTimersByTimeAsync(10);
    const event = { inputType: "insertText", data: "x", cancelable: true, preventDefault: () => undefined, stopImmediatePropagation: () => undefined };
    page.__snappyN!.input(event as unknown as InputEvent);
    let closed = false;
    if (closes) void (page.saveNow as (focus: boolean) => Promise<void>)(false).then(() => (closed = true));
    await vi.advanceTimersByTimeAsync(steps === 1 ? LEAVE_MS + 500 : steps * ms + 500);
    if (closes) expect(closed).toBe(true);
    else await page.saveNow();
    expect(page.stored).toEqual(["[sound:b.mp3]", "backx"]);
  });

  it("gives the keys back when nothing comes from Anki any more", async () => {
    page.saveNow = () => new Promise(() => undefined);
    notes.look();
    notes.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    await vi.advanceTimersByTimeAsync(LEAVE_MS - 500);
    const held = () => {
      const event = { inputType: "insertText", data: "x", cancelable: true, preventDefault: vi.fn(), stopImmediatePropagation: () => undefined };
      notes.input(event as unknown as InputEvent);
      return event.preventDefault.mock.calls.length > 0;
    };
    document.execCommand = () => true;
    expect(held()).toBe(true);
    await vi.advanceTimersByTimeAsync(600);
    expect(held()).toBe(false);
  });

  it("does not wait for ever for a save of Anki's that never ends", async () => {
    void notes.others(() => new Promise(() => undefined));
    await vi.advanceTimersByTimeAsync(0);
    notes.look();
    notes.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
    await vi.advanceTimersByTimeAsync(LEAVE_MS + 1000);
    expect(page.note!.fields[0]).toBe("[sound:b.mp3]");
  });

  it("that fails does not keep the next one from the page", async () => {
    notes.look();
    const right = page.setFields;
    page.setFields = () => {
      throw new Error("no");
    };
    notes.write(1, 1, ["Front", "Back"], { 0: "x" });
    await vi.advanceTimersByTimeAsync(0).catch(() => undefined);
    page.setFields = right;
    notes.write(2, 1, ["Front", "Back"], { 0: "y" });
    await settled();
    expect(page.note?.fields[0]).toBe("y");
  });
});

it("looks when Anki has loaded a note, and every quarter of a second", async () => {
  const loading = Object.assign(page, { loadNote: async () => void (page.note = { id: "9", mid: "1", fields: ["", ""] }) });
  start(loading, (message) => said.push(message as Said));
  await loading.loadNote();
  expect(said.map(({ id }) => id)).toEqual(["7", "9"]);
  page.note!.fields[0] = "x";
  await vi.advanceTimersByTimeAsync(LOOK_MS);
  expect(said).toHaveLength(3);
});

describe("an edit that waits for a pause", () => {
  const edit = () => notes.write(1, 1, ["Front", "Back"], { 0: "[sound:b.mp3]" });
  beforeEach(() => {
    notes.look();
    notes.typed();
  });

  it("waits as long as an input method composes, also while the user looks through what it offers", async () => {
    notes.composes(new Event("compositionstart"));
    edit();
    await vi.advanceTimersByTimeAsync(CALM_MS * 20);
    expect(page.typed.size).toBe(0);
    expect(page.note?.fields[0]).toBe("[sound:a.mp3]");
    notes.composes(new Event("compositionend"));
    await vi.advanceTimersByTimeAsync(CALM_MS * 2);
    expect(page.note?.fields[0]).toBe("[sound:b.mp3]");
  });

  it("is stored at once when Anki saves to go on, and before that save", async () => {
    notes.composes(new Event("compositionstart"));
    edit();
    const found: string[] = [];
    void notes.others(async () => void found.push(page.note!.fields[0]!));
    await vi.advanceTimersByTimeAsync(CALM_MS / 2);
    expect(found).toEqual(["[sound:b.mp3]"]);
  });

  it("is stored also when Python sends it only while Anki already waits to go on", async () => {
    const found: string[] = [];
    page.reloadNote = () => new Promise((done) => setTimeout(done, 100));
    notes.ask(1, true);
    void notes.others(async () => void found.push(page.note!.fields[0]!));
    await vi.advanceTimersByTimeAsync(50);
    edit();
    await vi.advanceTimersByTimeAsync(500);
    expect(found).toEqual(["[sound:b.mp3]"]);
  });

  it("does not keep Anki from going on when a save never ends", async () => {
    let gone = false;
    page.saveNow = () => new Promise(() => undefined);
    edit();
    void notes.others(async () => void (gone = true));
    await vi.advanceTimersByTimeAsync(LEAVE_MS - 100);
    expect(gone).toBe(false);
    await vi.advanceTimersByTimeAsync(200);
    expect(gone).toBe(true);
  });

  it("lets no word of a save through that the page makes by itself meanwhile: Anki would close on it", async () => {
    const heard: boolean[] = [];
    edit();
    expect(notes.silences("saved")).toBe(true);
    void notes.others(async () => void heard.push(notes.silences("saved")));
    await vi.advanceTimersByTimeAsync(CALM_MS * 2);
    expect(heard).toEqual([false]);
    expect(notes.silences("saved")).toBe(false); // nothing waits any more
  });

  it("does not silence Anki for good when a save never ends", async () => {
    page.saveNow = () => new Promise(() => undefined);
    edit();
    void notes.others(async () => undefined);
    await vi.advanceTimersByTimeAsync(LEAVE_MS + 100);
    expect(notes.silences("saved")).toBe(false);
  });
});

it.each([
  ["the HTML view of a field", '<div class="CodeMirror"><textarea></textarea></div>', true],
  ["the box of our menu", '<input type="number">', false],
])("while the page saves, a letter typed in %s is held back only if the page exchanges its text", async (_, html, held) => {
  document.execCommand = () => true; // jsdom has none
  document.body.innerHTML = html;
  document.querySelector<HTMLElement>("input,textarea")!.focus();
  page.saveNow = () => new Promise(() => undefined);
  notes.ask(1, true);
  await vi.advanceTimersByTimeAsync(CALM_MS);
  const event = new InputEvent("beforeinput", { inputType: "insertText", data: "9", cancelable: true });
  notes.input(event);
  expect(event.defaultPrevented).toBe(held);
});

// An Apple Mac, 2027-01-02: three letters were gone.
describe("Anki's page gets a field's texts in the order in which it asked", () => {
  const TEXT = "http://127.0.0.1/_anki/decodeIriPaths";
  let answers: Map<string, (answer: Response | Error) => void>;
  let got: string[];
  let ask: typeof fetch;
  const asks = (text: string) =>
    void ask(TEXT, { method: "POST", body: text }).then(async (answer) => got.push(await answer.text()), (error: Error) => got.push(error.message));

  beforeEach(() => {
    [answers, got] = [new Map(), []];
    ask = inOrder((what, more) => new Promise((then, fail) => answers.set(String(more?.body ?? what), (answer) => (answer instanceof Error ? fail(answer) : then(answer)))));
    asks("old");
    asks("new");
  });

  it("the older one that comes last does not take the new letters away", async () => {
    answers.get("new")!(new Response("new"));
    await vi.advanceTimersByTimeAsync(100);
    expect(got).toEqual([]);
    answers.get("old")!(new Response("old"));
    await vi.advanceTimersByTimeAsync(0);
    await vi.advanceTimersByTimeAsync(1);
    expect(got).toEqual(["old", "new"]);
  });

  it("all is over once the page has asked for the save, or stores nothing", async () => {
    const stored = new Queue();
    ask = inOrder((what, more) => Promise.resolve(new Response(String(more?.body ?? what))), stored);
    asks("one");
    asks("two");
    await vi.advanceTimersByTimeAsync(2);
    expect(got).toEqual(["one", "two"]);
    expect(stored.last).not.toBeNull();
    void ask("http://127.0.0.1/_anki/updateNotes", {});
    await vi.advanceTimersByTimeAsync(0);
    expect(stored.last).toBeNull();
    asks("three");
    await vi.advanceTimersByTimeAsync(USED_MS - 1);
    expect(stored.last).not.toBeNull();
    await vi.advanceTimersByTimeAsync(2);
    expect(stored.last).toBeNull();
  });

  it("one that fails holds up no other, and says so", async () => {
    answers.get("new")!(new Error("gone"));
    await vi.advanceTimersByTimeAsync(100);
    answers.get("old")!(new Error("failed"));
    await vi.advanceTimersByTimeAsync(100);
    expect(got).toEqual(["failed", "gone"]);
  });

  it("nor one that never comes, for ever", async () => {
    answers.get("new")!(new Response("new"));
    await vi.advanceTimersByTimeAsync(LEAVE_MS - 1);
    expect(got).toEqual([]);
    await vi.advanceTimersByTimeAsync(2);
    expect(got).toEqual(["new"]);
  });

  it("and nothing else waits", async () => {
    asks("another");
    void ask(new Request("http://127.0.0.1/_anki/getNote")).then(() => got.push("note"));
    answers.get("[object Request]")!(new Response("note"));
    await vi.advanceTimersByTimeAsync(0);
    expect(got).toEqual(["note"]);
  });
});

// Slow Windows, 2027-01-02: what was typed in one note was stored in the next one too.
describe("nothing is stored of a note that Anki's page has not shown yet", () => {
  type Args = { nid?: string };
  type Page = { fetch: typeof fetch; bridgeCommand: (message: string) => void; loadNote: (args: Args) => Promise<void>; getNoteInfo: () => NoteInfo; saveNow: () => Promise<void>; reloadNote: () => Promise<void> };
  const KEPT: Record<string, string[]> = { "1": ["one", "word"], "2": ["next", "Back"], "3": ["third", "Rückseite, ".repeat(30)] };
  const TAG: Record<string, string> = { "1": "mine", "2": "yours", "3": "theirs" };
  let page: Page;
  let note: NoteInfo | null;
  let kind: string | null;
  let empty: boolean;
  let tags: string[]; // of the note that the page has, and of the one shown
  let tagged: string[][]; // with each save
  let shows: string[];
  let sent: [string, string[]][];
  let late: string[]; // the requests that are answered only by answer()
  let waiting: { method: string; go: () => void }[];
  let off: AbortController | null;
  let asks: (method: string) => boolean;
  let reads: Promise<void>; // the page reads an answer in several steps

  const ask = async (method: string, signal?: AbortSignal): Promise<string> => {
    if (!asks(method)) return "";
    const got = await page.fetch(`/_anki/${method}`, { method: "POST", signal });
    return got.text();
  };
  /** Protobuf's message with one text, as Anki's page reads it: field 1, how many bytes, the bytes. */
  const textIn = (message: Uint8Array): string => {
    if (!message.length) return "";
    let [at, size, shift] = [1, 0, 0];
    for (let more = true; more; at += 1, shift += 7) [size, more] = [size | ((message[at] & 127) << shift), message[at] > 127];
    expect([message[0], message.length]).toEqual([10, at + size]);
    return new TextDecoder().decode(message.subarray(at));
  };
  /** NoteEditor.svelte's loadNoteInner, with all it asks for. */
  const loads = async ({ nid }: Args, signal: AbortSignal): Promise<void> => {
    await ask("getNotetype", signal);
    try {
      await ask("getNote", signal);
      note = { id: nid!, mid: "5", fields: [...KEPT[nid!]] };
      tags[0] = TAG[nid!];
    } catch {
      return; // "Note deleted", or called off
    }
    const texts = note.fields;
    await Promise.all(texts.map(() => ask("encodeIriPaths", signal)));
    const came = [...KEPT[nid!]];
    const [its] = tags;
    await ask("getProfileConfigJson");
    await ask("getProfileConfigJson");
    [shows, kind] = [came, "5"];
    await ask("getMetaJson");
    tags[1] = its;
    for (let left = 3; left > 0; left -= 1) await ask("getConfigJson");
  };
  /** The focus leaves a field. */
  const leave = async (ord: number): Promise<void> => {
    const { fields } = note!;
    page.bridgeCommand(`blur:${ord}`);
    const message = textMessage(shows[ord]);
    const got = await page.fetch("/_anki/decodeIriPaths", { method: "POST", body: message });
    const text = textIn(new Uint8Array(await got.arrayBuffer()));
    await reads;
    fields[ord] = text;
    await ask("updateNotes");
  };
  /** The focus leaves the tags. */
  const leaveTags = async (): Promise<void> => {
    tags[0] = tags[1];
    await ask("updateNotes");
  };
  const load = (nid?: string): void => void page.loadNote({ nid }).catch(() => undefined);
  const passed = (): Promise<unknown> => vi.advanceTimersByTimeAsync(0);
  const answer = async (method: string, count = 99): Promise<void> => {
    for (const one of waiting.filter((each) => each.method === method).slice(0, count)) {
      waiting.splice(waiting.indexOf(one), 1);
      one.go();
    }
    await passed();
  };

  beforeEach(async () => {
    [note, off, shows, sent, late, waiting] = [null, null, ["", ""], [], [], []];
    asks = () => true;
    reads = Promise.resolve();
    kind = null;
    empty = false;
    [tags, tagged] = [["", ""], []];
    page = {
      fetch: (what, more) => {
        const method = String(what).split("/").pop()!;
        if (method === "updateNotes") {
          sent.push([note!.id, [...note!.fields]]);
          tagged.push([tags[0]]);
        }
        // As Anki's server says it of an empty field, each second one here.
        const got = method === "encodeIriPaths" && (empty = !empty) ? new Response(null, { status: 204 }) : new Response(more?.body ?? "sent");
        // The answer to a request that was called off cannot be read any more.
        const read = <T>(body: () => Promise<T>) => () => (more?.signal?.aborted ? Promise.reject(more.signal.reason as Error) : body());
        Object.assign(got, { text: read(got.text.bind(got)), arrayBuffer: read(got.arrayBuffer.bind(got)) });
        if (!late.includes(method)) return Promise.resolve(got);
        return new Promise((done, fail) => {
          waiting.push({ method, go: () => done(got) });
          more?.signal?.addEventListener("abort", () => fail(more.signal!.reason as Error));
        });
      },
      bridgeCommand: () => undefined,
      loadNote: (args) => {
        off?.abort();
        off = new AbortController();
        return loads(args, off.signal);
      },
      getNoteInfo: () => {
        if (!kind) throw new TypeError("Cannot read properties of null (reading 'id')"); // until the first note is shown
        return { ...note!, mid: kind };
      },
      saveNow: async () => undefined,
      reloadNote: () => page.loadNote({ nid: note!.id }),
    };
    start(page as unknown as Parameters<typeof start>[0], () => undefined);
    load("1");
    await passed();
    expect(shows).toEqual(KEPT["1"]);
  });

  it("a field left then keeps the text it came with, and what is typed afterwards is stored", async () => {
    late = ["getProfileConfigJson"];
    load("2");
    await passed();
    await leave(1);
    expect([note, shows, sent]).toEqual([{ id: "2", mid: "5", fields: KEPT["2"] }, KEPT["1"], []]);
    await answer("getProfileConfigJson");
    await answer("getProfileConfigJson");
    shows = ["next", "typed"];
    await leave(1);
    expect(sent).toEqual([["2", ["next", "typed"]]]);
  });

  it("also while the last note's loading still asks for other things", async () => {
    late = ["getConfigJson", "getProfileConfigJson"];
    load("1");
    await passed();
    await answer("getProfileConfigJson");
    await answer("getProfileConfigJson");
    load("2");
    await passed();
    await answer("getConfigJson");
    await answer("getConfigJson");
    await leave(1);
    expect([note!.fields, sent]).toEqual([KEPT["2"], []]);
  });

  it("also if its loading was called off and begun anew, which Anki takes for a note that is gone", async () => {
    late = ["getNote", "getProfileConfigJson"];
    load("2");
    await passed();
    load("2");
    await passed();
    await answer("getNote");
    await leave(1);
    expect([note!.fields, shows, sent]).toEqual([KEPT["2"], KEPT["1"], []]);
  });

  it("nor does a loading that was called off too late show its texts after the next one's", async () => {
    late = ["getProfileConfigJson"];
    load("2");
    await passed();
    load("3"); // the second has all its texts already
    await passed();
    await leave(0);
    await answer("getProfileConfigJson");
    await answer("getProfileConfigJson");
    await leave(1); // the second's are there now, the third's are to come
    expect([note!.id, note!.fields, shows, sent]).toEqual(["3", KEPT["3"], KEPT["2"], []]);
    await answer("getProfileConfigJson");
    await answer("getProfileConfigJson");
    expect(shows).toEqual(KEPT["3"]);
    await leave(1);
    expect(sent).toEqual([["3", KEPT["3"]]]);
  });

  it("also of the one that the user goes back to", async () => {
    late = ["getProfileConfigJson"];
    load("2");
    await passed();
    load("1");
    await passed();
    await answer("getProfileConfigJson");
    await answer("getProfileConfigJson");
    await leave(1);
    expect([note!.id, note!.fields, shows, sent]).toEqual(["1", KEPT["1"], KEPT["2"], []]);
  });

  it("also if the text that was left is ready only once the note is shown", async () => {
    late = ["getProfileConfigJson", "decodeIriPaths"];
    load("2");
    await passed();
    void leave(1);
    await passed();
    await answer("getProfileConfigJson");
    await answer("getProfileConfigJson");
    expect(shows).toEqual(KEPT["2"]);
    await answer("decodeIriPaths");
    expect([note!.fields, sent]).toEqual([KEPT["2"], []]);
    late = [];
    shows = ["next", "typed"];
    await leave(1);
    expect(sent).toEqual([["2", ["next", "typed"]]]);
  });

  it("also if the page has the text before the note is shown, and puts it in afterwards", async () => {
    late = ["getProfileConfigJson"];
    load("3");
    await passed();
    let read = (): void => undefined;
    reads = new Promise((done) => (read = done));
    void leave(1);
    await passed();
    await answer("getProfileConfigJson");
    await answer("getProfileConfigJson");
    expect(shows).toEqual(KEPT["3"]);
    read();
    await passed();
    expect([note!.fields, sent]).toEqual([KEPT["3"], [["3", KEPT["3"]]]]);
  });

  it("nor do the last note's tags, and the page reads the note anew", async () => {
    late = ["getProfileConfigJson"];
    load("2");
    await passed();
    await leaveTags();
    expect([tags, sent]).toEqual([["mine", "mine"], []]);
    const again = vi.spyOn(page, "reloadNote");
    await answer("getProfileConfigJson");
    await answer("getProfileConfigJson");
    await leave(1); // shown, but the page still has the wrong tags
    expect([shows, sent]).toEqual([KEPT["2"], []]);
    await answer("getProfileConfigJson");
    await answer("getProfileConfigJson");
    expect(tags).toEqual(["yours", "yours"]);
    await vi.advanceTimersByTimeAsync(LEAVE_MS);
    expect(again).toHaveBeenCalledTimes(1);
    shows = ["next", "typed"];
    await leave(1);
    expect([sent, tagged]).toEqual([[["2", ["next", "typed"]]], [["yours"]]]);
  });

  it("and what is typed is stored even if the page cannot read it anew", async () => {
    late = ["getProfileConfigJson"];
    load("2");
    await passed();
    await leaveTags();
    page.reloadNote = () => new Promise(() => undefined);
    await answer("getProfileConfigJson");
    await answer("getProfileConfigJson");
    await vi.advanceTimersByTimeAsync(LEAVE_MS + 1);
    shows = ["next", "typed"];
    await leave(1);
    expect(sent).toEqual([["2", ["next", "typed"]]]);
  });

  it("nor does a note wait for a loading that was called off before it had all its texts", async () => {
    late = ["encodeIriPaths"];
    load("2");
    await passed();
    await answer("encodeIriPaths", 1);
    load("3");
    await passed();
    await answer("encodeIriPaths");
    expect([note!.id, shows]).toEqual(["3", KEPT["3"]]);
  });

  it("but not for ever, should another version of Anki never ask for what this one does", async () => {
    asks = (method) => method !== "getMetaJson";
    late = ["getConfigJson"]; // its loading does not end either
    load("2");
    await passed();
    await leave(1);
    expect(sent).toEqual([]);
    await vi.advanceTimersByTimeAsync(LEAVE_MS + 1);
    shows = ["next", "typed"];
    await leave(1);
    expect(sent).toEqual([["2", ["next", "typed"]]]);
  });

  it("nor longer than Anki says that it loads the note", async () => {
    asks = (method) => method !== "getMetaJson";
    load("2");
    await passed();
    shows = ["next", "typed"];
    await leave(1);
    expect(sent).toEqual([["2", ["next", "typed"]]]);
  });

  it("but as long as Anki still has to answer", async () => {
    late = ["getProfileConfigJson"];
    load("2");
    await vi.advanceTimersByTimeAsync(3 * LEAVE_MS);
    await leave(1);
    expect([note!.fields, shows, sent]).toEqual([KEPT["2"], KEPT["1"], []]);
  });

  it("but of the shown one, also while it is read anew", async () => {
    late = ["getProfileConfigJson"];
    load("1");
    await passed();
    shows = ["one", "words"];
    await leave(1);
    expect(sent).toEqual([["1", ["one", "words"]]]);
  });

  it("and a page without a note gets all its answers", async () => {
    kind = null;
    const { signal } = new AbortController();
    for (const method of ["getProfileConfigJson", "getMetaJson", "getConfigJson", "decodeIriPaths", "updateNotes"]) expect(await ask(method)).toBe("sent");
    expect(await ask("encodeIriPaths", signal)).toBe("");
  });

  it("nor is anything held back of the first one once it is there", async () => {
    late = ["getProfileConfigJson"];
    load("1");
    await passed();
    shows = ["one", "typed"];
    await leave(1);
    expect(sent).toEqual([["1", ["one", "typed"]]]);
  });
});

describe("Anki's saves go one after the other", () => {
  const SAVE = "http://127.0.0.1/_anki/updateNotes";
  let sent: string[];
  let answers: Map<string, (failed?: boolean) => void>;
  let ask: typeof fetch;
  const passed = () => vi.advanceTimersByTimeAsync(0);
  const save = (body: string) => ask(SAVE, { method: "POST", body }).catch((error: unknown) => error);

  const ask0 = (): typeof fetch => (what, more) => {
    const name = String(more?.body ?? what);
    sent.push(name);
    return new Promise((then, fail) => answers.set(name, (failed) => (failed ? fail(new Error(name)) : then(new Response(name)))));
  };

  beforeEach(() => {
    sent = [];
    answers = new Map();
    ask = inTurn(ask0());
  });

  it("the tag waits for the field's, and gets its own answer", async () => {
    void save("field");
    const tag = save("tag");
    expect(sent).toEqual(["field"]);
    answers.get("field")!();
    await passed();
    expect(sent).toEqual(["field", "tag"]);
    answers.get("tag")!();
    expect(await ((await tag) as Response).text()).toBe("tag");
    void save("alone"); // at once: the window may be closing
    expect(sent[sent.length - 1]).toBe("alone");
  });

  it("a save that fails holds up no other, and is told to who made it", async () => {
    const field = save("field");
    void save("tag");
    answers.get("field")!(true);
    await passed();
    expect(sent).toEqual(["field", "tag"]);
    expect(await field).toEqual(new Error("field"));
  });

  it("not for ever", async () => {
    void save("field");
    void save("tag");
    await vi.advanceTimersByTimeAsync(LEAVE_MS - 1);
    expect(sent).toEqual(["field"]);
    await vi.advanceTimersByTimeAsync(1);
    expect(sent).toEqual(["field", "tag"]);
  });

  it("tells of a save that Anki could not do, with all that was to be stored", async () => {
    const failed = vi.fn();
    const answers = [new Response("disk full", { status: 500 }), new Response(null, { status: 204 }), new Response("", { status: 500 })];
    ask = inTurn(() => Promise.resolve(answers.shift()!), failed);
    await save("field");
    expect(failed.mock.calls).toEqual([["field"]]);
    await save("tag");
    await ask("http://127.0.0.1/_anki/getNote", { method: "POST", body: "read" });
    expect(failed).toHaveBeenCalledTimes(1);
  });

  it("Anki's answer to Add is told before the page has it, and stays whole; a refusal is not", async () => {
    const added = vi.fn(async (answer: Response) => void order.push(await answer.text()));
    const order: string[] = [];
    const answers = [new Response("note 7"), new Response("no", { status: 500 }), new Response("read")];
    ask = tellsOfAdded(() => Promise.resolve(answers.shift()!), added);
    const answer = await ask("http://127.0.0.1/_anki/addNote", { method: "POST" });
    order.push("page");
    expect([...order, await answer.text()]).toEqual(["note 7", "page", "note 7"]);
    await ask(new Request("http://127.0.0.1/_anki/addNote"));
    await ask("http://127.0.0.1/_anki/getNote");
    expect(added).toHaveBeenCalledTimes(1);
  });

  it("a field's text does not wait for a save that is held up: the next note could be shown by then", async () => {
    const save = new Promise<Response>(() => undefined);
    const fetch = ((what: string, more?: RequestInit) => (what === SAVE ? save : Promise.resolve(new Response(String(more?.body))))) as typeof globalThis.fetch;
    const page = { saveNow: async () => undefined, loadNote: async () => undefined, getNoteInfo: () => ({ id: null, mid: null, fields: [] }), fetch };
    start(page as unknown as Parameters<typeof start>[0], () => undefined);
    const got: string[] = [];
    const leave = (text: string) =>
      void page.fetch("http://127.0.0.1/_anki/decodeIriPaths", { method: "POST", body: text }).then(async (answer) => {
        got.push(await answer.text());
        void page.fetch(SAVE, { method: "POST", body: text });
      });
    for (const text of ["left", "left again", "and again"]) leave(text);
    await vi.advanceTimersByTimeAsync(5);
    expect(got).toEqual(["left", "left again", "and again"]);
  });

  it("and nothing else waits", () => {
    void save("field");
    void ask(new Request("http://127.0.0.1/_anki/getNote"));
    expect(sent).toHaveLength(2);
  });

  // An Intel Mac, 2027-01-01: the field was stored late, Anki's page said "saved", and the tag went with the window.
  it.each([
    ["that waits for its turn", false],
    ["that comes once the page is hidden", true],
  ])("Anki hears of the end of its save after a tag's %s", async (_which, late) => {
    const told: string[] = [];
    const page = {
      fetch: ask0(),
      bridgeCommand: (message: string) => void told.push(message),
      saveNow: async () => page.bridgeCommand("saved"), // as Anki's page does it: it waits for the fields only
      loadNote: async () => undefined,
      getNoteInfo: () => ({ id: null, mid: null, fields: [] }),
    };
    start(page as unknown as Parameters<typeof start>[0], () => undefined);
    const tag = () => page.fetch(SAVE, { method: "POST", body: "tag" });
    void page.fetch(SAVE, { method: "POST", body: "field" });
    if (!late) void tag();
    const hidden = vi.spyOn(document, "hidden", "get").mockReturnValue(true);
    void page.saveNow();
    if (late) void tag();
    await passed();
    expect([sent, told]).toEqual([["field"], []]);
    answers.get("field")!();
    await passed();
    expect([sent, told]).toEqual([["field", "tag"], []]);
    answers.get("tag")!();
    await passed();
    expect(told).toEqual(["saved"]);
    void page.fetch(SAVE, { method: "POST", body: "stuck" });
    void page.saveNow();
    await vi.advanceTimersByTimeAsync(LEAVE_MS + 1);
    expect(told).toEqual(["saved", "saved"]); // a save that never ends does not keep the window open
    hidden.mockRestore();
  });
});
