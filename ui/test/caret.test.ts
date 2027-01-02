// The input with the caret shows an edit's new file, which Anki leaves out there (its next key would save the old one).
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { showSounds, showText } from "../src/editor/caret";
import { keepPlaces, moved } from "../src/editor/left";

let container: HTMLElement;

beforeEach(() => {
  document.body.innerHTML = '<div class="field-container"><div class="rich-text-editable" tabindex="0"></div></div><input>';
  container = document.querySelector<HTMLElement>(".field-container")!;
});

describe("the rich text", () => {
  /** The text of the field after ``html`` came, which showed ``before``. */
  function shown(before: string, html: string, focus = true): string {
    const host = container.querySelector<HTMLElement>(".rich-text-editable")!;
    const root = host.shadowRoot ?? host.attachShadow({ mode: "open" });
    root.innerHTML = `<anki-editable>${before}</anki-editable>`;
    (focus ? host : document.querySelector("input")!).focus();
    showSounds(container, html);
    return root.querySelector("anki-editable")!.innerHTML;
  }

  it("gets the new names, and keeps what was typed since", () => {
    expect(shown("one [sound:a.mp3]<b>typed</b> [sound:b.mp3] [sound:c.mp3]", "one [sound:a2.mp3] [sound:b.mp3] [sound:c-longer.mp3]")).toBe(
      "one [sound:a2.mp3]<b>typed</b> [sound:b.mp3] [sound:c-longer.mp3]",
    );
  });

  it("keeps the text behind a sound that has a link to a sound in brackets", () => {
    for (const other of ["cat.wav", "clip.mp4"]) {
      const text = (name: string) => `[sound:${name}] [source: https://x.org/cat.wav] meaning`;
      expect(shown(`${text(other)} typed`, text("new.mp3"))).toBe(`${text("new.mp3")} typed`);
    }
  });

  it("changes two names in one text without mixing them up", () => {
    expect(shown("[sound:a.mp3] and [sound:b.mp3]", "[sound:much longer.mp3] and [sound:x.mp3]")).toBe("[sound:much longer.mp3] and [sound:x.mp3]");
  });

  it("reads names as Python does: with entities, brackets and any case", () => {
    expect(shown("[Sound:a [1].MP3] x", "[sound:a [1] &amp; 2.wav] x")).toBe("[sound:a [1] &amp; 2.wav] x");
    expect(shown("[sound:a.mp3] note] x", "[sound:b.mp3] note] x")).toBe("[sound:b.mp3] note] x");
    expect(shown("[sound:odd one] [sound:a.mp3]", "[sound:other] [sound:b.mp3]")).toBe("[sound:other] [sound:b.mp3]");
    expect(shown("[sound:a].mp3. ] x", "[sound:b].wav. ] x")).toBe("[sound:b].wav. ] x");
  });

  it("gets one more sound after the one before it (SPEC C14)", () => {
    expect(shown("[sound:a.mp3]<b>typed</b>", "[sound:a.mp3] [sound:w.mp3]")).toBe("[sound:a.mp3] [sound:w.mp3]<b>typed</b>");
    expect(shown("[sound:a.mp3] [sound:b.mp3] x", "[sound:a.mp3] [sound:w.mp3] [sound:b.mp3]")).toBe("[sound:a.mp3] [sound:w.mp3] [sound:b.mp3] x");
    expect(shown("[sound:a.mp3] [sound:b.mp3]", "[sound:a.mp3] [sound:w.mp3] [sound:c.mp3]")).toBe("[sound:a.mp3] [sound:b.mp3]");
    expect(shown("[sound:a.mp3]", "[sound:w.mp3] [sound:a.mp3]")).toBe("[sound:a.mp3]");
    expect(shown("[sound:a.mp3] [sound:b.mp3] [sound:c.mp3]", "[sound:a.mp3] [sound:w.mp3] [sound:b.mp3] [sound:c.mp3]")).toBe(
      "[sound:a.mp3] [sound:w.mp3] [sound:b.mp3] [sound:c.mp3]",
    );
    expect(shown("[sound:a.mp3]", "[sound:a.mp3] [sound:w.mp3] x")).toBe("[sound:a.mp3] [sound:w.mp3]");
  });

  it("gets a sound copied into the field at its end, and loses it again (SPEC C18)", () => {
    expect(shown("<b>word</b>", "<b>word</b> [sound:c.mp3]")).toBe("<b>word</b> [sound:c.mp3]");
    expect(shown("", "[sound:c.mp3]")).toBe("[sound:c.mp3]");
    expect(shown("[sound:a.mp3] word", "[sound:a.mp3] word [sound:c.mp3]")).toBe("[sound:a.mp3] word [sound:c.mp3]");
    expect(shown("<b>word</b> [sound:c.mp3]", "<b>word</b>")).toBe("<b>word</b> ");
    expect(shown("[sound:a.mp3] x [sound:c.mp3]", "[sound:a.mp3] x")).toBe("[sound:a.mp3] x ");
    expect(shown("word", "word [sound:c.mp3] ")).toBe("word [sound:c.mp3]");
    expect(shown(" ", "[sound:c.mp3]")).toBe(" [sound:c.mp3]");
    expect(shown("[sound:c.mp3] x [sound:c.mp3]", "[sound:c.mp3] x")).toBe("[sound:c.mp3] x ");
    expect(shown("word", "[sound:c.mp3] [sound:c.mp3]")).toBe("word"); // two at once: another text
    expect(shown("[sound:a.mp3] typed", "[sound:a.mp3] [sound:c.mp3]")).toBe("[sound:a.mp3] [sound:c.mp3] typed");
  });

  describe("in Anki's new editor", () => {
    const page = window as { __snappyN?: unknown; getNoteInfo?: () => { id: string } };
    const now = () => shown("[sound:a.mp3] typed", "[sound:b.mp3]");
    beforeEach(() => void (page.__snappyN = {}));
    afterEach(() => {
      delete page.__snappyN;
      delete page.getNoteInfo;
    });

    it("is left to our own script there, or Anki's page would take the new name for typing", () => {
      page.getNoteInfo = () => ({ id: "7" });
      expect(now()).toBe("[sound:a.mp3] typed");
    });

    it("gets the new names in a note that is not added yet, which Anki's page does not read anew", () => {
      page.getNoteInfo = () => ({ id: "0" });
      expect(now()).toBe("[sound:b.mp3] typed");
    });

    it("stays as it is while the page cannot tell its note", () => {
      expect(now()).toBe("[sound:a.mp3] typed");
    });
  });

  it("stays as it is with more or fewer sounds, or without the caret", () => {
    expect(shown("[sound:a.mp3] [sound:b.mp3]", "[sound:c.mp3]")).toBe("[sound:a.mp3] [sound:b.mp3]");
    expect(shown("nothing", "[sound:c.mp3]")).toBe("nothing");
    expect(shown("[sound:a.mp3]", "nothing")).toBe("[sound:a.mp3]");
    expect(shown("[sound:a.mp3]", "[sound:c.mp3]", false)).toBe("[sound:a.mp3]");
  });

  it("may be missing", () => {
    container.querySelector<HTMLElement>(".rich-text-editable")!.focus();
    expect(() => showSounds(container, "[sound:c.mp3]")).not.toThrow();
    container.innerHTML = "<input>";
    container.querySelector("input")!.focus();
    expect(() => showSounds(container, "[sound:c.mp3]")).not.toThrow();
  });
});

describe("the HTML view", () => {
  let value: string;
  let changes: unknown[];

  function htmlView() {
    changes = [];
    const editor = Object.assign(document.createElement("div"), {
      className: "CodeMirror",
      tabIndex: 0,
      CodeMirror: {
        hasFocus: (): boolean => true,
        getValue: () => value,
        posFromIndex: (index: number) => index,
        replaceRange: (text: string, from: number, to: number) => {
          changes.push(text);
          value = value.slice(0, from) + text + value.slice(to);
        },
      },
    });
    container.append(editor);
    editor.focus();
    return editor;
  }

  it("gets a sound at its end, and loses it again (SPEC C18)", () => {
    htmlView();
    const after = (before: string, html: string) => {
      value = before;
      showSounds(container, html);
      return value;
    };
    expect(after("<b>word</b>", "<b>word</b> [sound:c.mp3]")).toBe("<b>word</b> [sound:c.mp3]");
    expect(after("", "[sound:c.mp3]")).toBe("[sound:c.mp3]");
    expect(after(" ", "[sound:c.mp3]")).toBe(" [sound:c.mp3]");
    expect(after("x [sound:c.mp3] y", "x y")).toBe("x  y");
    expect(changes).toEqual([" [sound:c.mp3]", "[sound:c.mp3]", "[sound:c.mp3]", ""]);
  });

  it("gets the new names around the caret, from the last to the first", () => {
    const editor = htmlView();
    value = "<b>[sound:a.mp3]</b> typed [sound:b.mp3] [sound:c.mp3]";
    showSounds(container, "<b>[sound:new a.mp3]</b> [sound:b.mp3] [sound:new &amp; c.mp3]");
    expect(value).toBe("<b>[sound:new a.mp3]</b> typed [sound:b.mp3] [sound:new &amp; c.mp3]");
    expect(changes).toEqual(["[sound:new &amp; c.mp3]", "[sound:new a.mp3]"]);

    value = "[sound:a.mp3]"; // typed since; the field has no sound any more
    showSounds(container, "nothing");
    expect(changes).toHaveLength(2);

    editor.CodeMirror.hasFocus = () => false; // the caret is in the rich text beside it
    showSounds(container, "[sound:x.mp3] [sound:y.mp3] [sound:z.mp3]");
    expect(changes).toHaveLength(2);
  });
});

describe("what comes with an edit's new text", () => {
  it("shows the new name in the input with the caret at once, without our other scripts", async () => {
    container.dataset.index = "0";
    const host = container.querySelector<HTMLElement>(".rich-text-editable")!;
    host.attachShadow({ mode: "open" }).innerHTML = "<anki-editable>x [sound:a.mp3]y</anki-editable>";
    host.focus();
    for (const [was, is] of [["a.mp3", "a__1.mp3"], ["a__1.mp3", "a__2.mp3"]]) {
      Object.assign(window, { __snappyEdited: [0, was, is, `x [sound:${is}]y`] });
      vi.resetModules(); // it comes anew with each edit
      await import("../src/editor/left-script");
      expect(host.shadowRoot!.textContent).toBe(`x [sound:${is}]y`);
    }
  });
});

describe("the caret of a field that was left before its sounds got longer names", () => {
  const names: [string, string][] = [["[sound:a.mp3]", "[sound:a__1.mp3]"], ["[sound:b.mp3]", "[sound:b__2.mp3]"]];
  const before = "x [sound:a.mp3] y [sound:b.mp3] z";
  const after = "x [sound:a__1.mp3] y [sound:b__2.mp3] z";

  it("stays between the same letters", () => {
    for (const here of ["x", "x ", "x [sound:a.mp3]", "x [sound:a.mp3] y", "x [sound:a.mp3] y [sound:b.mp3]", before]) {
      const now = names.reduce((text, [old, name]) => text.replace(old, name), here);
      expect(after.slice(0, moved(after, here.length, names))).toBe(now);
      expect(moved(after, here.length, [...names].reverse())).toBe(now.length);
    }
  });

  it("goes behind a sound that it was in, and stays in the text", () => {
    expect(moved(after, "x [sound:".length, names)).toBe("x [sound:a__1.mp3]".length);
    expect(moved("short", 30, names)).toBe(5);
  });
});

describe("a text that Transcribe has written", () => {
  /** What the input with the caret shows after it came, which had ``before``. */
  function written(before: string, html: string, added?: boolean, to = 1): string {
    container.dataset.index = "1";
    const host = container.querySelector<HTMLElement>(".rich-text-editable")!;
    const root = host.shadowRoot ?? host.attachShadow({ mode: "open" });
    root.innerHTML = `<anki-editable>${before}</anki-editable>`;
    host.focus();
    showText({ type: "written", note: "n", ord: 0, to, html, ...(added && { added }) });
    return root.querySelector("anki-editable")!.innerHTML;
  }

  it("goes after what was typed since, or takes the place of all", () => {
    expect(written("typed on", "<br>Ein &lt;b&gt;.", true)).toBe("typed on<br>Ein &lt;b&gt;.");
    expect(written("typed on<br>", "<br>Ein", true)).toBe("typed on<br>Ein"); // the <br> is Chromium's own
    expect(written("typed on<br>", "Ein", true)).toBe("typed on<br>Ein");
    expect(written("<br>", "Ein", true)).toBe("Ein");
    expect(written("old <b>words</b>", "<ruby>猫<rt>ねこ</rt></ruby>")).toBe("<ruby>猫<rt>ねこ</rt></ruby>");
    expect(written("taken back", "")).toBe("");
  });

  it("leaves another field alone, and what Anki shows itself", () => {
    expect(written("mine", "new", false, 2)).toBe("mine");
    (document.activeElement as HTMLElement).blur();
    const page = window as { __snappyN?: unknown; getNoteInfo?: () => { id: string } };
    page.__snappyN = {};
    try {
      page.getNoteInfo = () => ({ id: "7" });
      expect(written("mine", "new")).toBe("mine");
      page.getNoteInfo = () => ({ id: "0" });
      expect(written("mine", "new")).toBe("new");
    } finally {
      delete page.__snappyN;
      delete page.getNoteInfo;
    }
  });

  it("does the same in the HTML view", () => {
    const box = document.createElement("div") as unknown as HTMLElement & { CodeMirror: unknown };
    box.className = "CodeMirror";
    box.tabIndex = 0;
    container.append(box);
    let value = "typed";
    box.CodeMirror = {
      hasFocus: () => document.activeElement === box,
      getValue: () => value,
      posFromIndex: (index: number) => index,
      replaceRange: (text: string, from: number, to: number) => (value = value.slice(0, from) + text + value.slice(to)),
    };
    container.dataset.index = "1";
    box.focus();
    showText({ type: "written", note: "n", ord: 0, to: 1, html: "<br>new", added: true });
    expect(value).toBe("typed<br>new");
    showText({ type: "written", note: "n", ord: 0, to: 1, html: "other" });
    expect(value).toBe("other");
  });
});

describe("the caret of the HTML view when an edit comes while the user leaves the window", () => {
  const edited = '[sound:a.wav]x y', longer = '[sound:a_1.wav]x y';
  /** Where the caret is once the user is back. ``told``: the page heard that the window was left before the edit came.
   * ``elsewhere``: the user had gone to another field before. */
  function back(told: boolean, elsewhere = false): number {
    container.innerHTML = '<div class="CodeMirror"><textarea></textarea></div>';
    const code = container.querySelector<HTMLElement & { CodeMirror?: object }>(".CodeMirror")!;
    let [text, at, saved] = [edited, edited.length - 1, 0];
    code.CodeMirror = {
      hasFocus: () => true,
      getValue: () => text,
      getLine: () => text,
      posFromIndex: (index: number) => index,
      listSelections: () => [{ anchor: { line: 0, ch: at }, head: { line: 0, ch: at } }],
      setSelection: ({ ch }: { ch: number }) => (at = ch),
      replaceRange: (by: string, from: number, to: number) => {
        text = text.slice(0, from) + by + text.slice(to);
        if (at >= to) at += by.length - (to - from);
      },
    };
    const input = container.querySelector("textarea")!;
    input.focus();
    if (elsewhere) document.querySelector<HTMLElement>("body > input")!.focus();
    vi.spyOn(document, "hasFocus").mockReturnValue(false); // at once, before any event
    const leaves = (): void => {
      saved = at; // Anki's page does
      window.dispatchEvent(new Event("blur"));
    };
    if (told) leaves();
    keepPlaces(container, "a.wav", "a_1.wav");
    showSounds(container, longer);
    if (elsewhere) text = longer; // Anki's page does
    if (!told) leaves();
    if (elsewhere) saved = edited.length - 1;
    vi.mocked(document.hasFocus).mockReturnValue(true);
    at = saved;
    input.dispatchEvent(new FocusEvent("focusin", { bubbles: true }));
    expect(text).toBe(longer);
    return at;
  }

  afterEach(() => vi.restoreAllMocks());

  it.each([true, false])("stays between the same letters, told before the edit: %s", (told) => {
    expect(back(told)).toBe(longer.length - 1);
  });

  it("stays there in the field that the user had left for another one", () => {
    expect(back(false, true)).toBe(longer.length - 1);
  });
});
