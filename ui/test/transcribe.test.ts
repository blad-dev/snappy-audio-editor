// Transcribe: what it asks, what it sends, and that a recognized text is never lost by a click.
import { beforeEach, describe, expect, it, vi } from "vitest";

import { unnamed, withDefaults } from "./defaults";
import { languageName } from "../src/editor/languages";

// What the page of the test before listens to: jsdom keeps the document.
const listening: Parameters<Document["removeEventListener"]>[] = [];
const listen = document.addEventListener.bind(document);
document.addEventListener = (...added: Parameters<Document["addEventListener"]>) => {
  listening.push(added);
  listen(...added);
};

const sent: string[] = [];
const commands = () => sent.map((message) => JSON.parse(message.slice("snappy:".length)) as Record<string, unknown>);
const $ = <T extends HTMLElement>(id: string) => document.querySelector<T>(`[data-testid="${id}"]`);
const pick = (id: string, value: string) => {
  const node = $<HTMLSelectElement>(id)!;
  node.value = value;
  node.dispatchEvent(new Event("change", { bubbles: true }));
};
const press = () => document.querySelector<HTMLButtonElement>('[data-sae-command="transcribe"]')!.click();
const status = () => document.querySelector<HTMLElement>("[role=status]")!;

const configured = (speech: object, names = ["Front", "Back"]) => {
  (window as { __snappyC?: object }).__snappyC = { names, speech: { languages: ["de", "en", "ar-Gulf"], locale: "en", mine: [], ...speech } };
};

async function mounted(speech: object, names = ["Front", "Back"]) {
  configured(speech, names);
  document.body.innerHTML = `<div class="fields">${names.map((_, at) => `<div class="field-container" data-index="${at}"><div class="field"></div></div>`).join("")}</div>`;
  const page = window as unknown as Record<string, unknown>;
  page.pycmd = (message: string) => sent.push(unnamed(message));
  for (const args of listening.splice(0)) document.removeEventListener(...args);
  vi.resetModules();
  delete page.__snappy;
  delete page.__snappyLazy;
  await import("../src/editor/lazy");
  await import("../src/editor/speech-windows");
  await import("../src/editor/test-api");
  await import("../src/editor/core");
  const runtime = withDefaults(page.__snappy as { mount(data: object): void; receive(event: object): void; adopt(data: object): void; key(command: string): void });
  runtime.mount({ note: "n1", fields: [{ ord: 0, files: ["a.mp3"] }], test: true });
  sent.length = 0;
  return runtime;
}

beforeEach(() => {
  sent.length = 0;
});

describe("Transcribe", () => {
  it("asks for the language and the field the first time, and then begins", async () => {
    await mounted({});
    press();
    expect(commands()).toEqual([]);
    const run = $<HTMLButtonElement>("sae-transcribe-0-run")!;
    expect(run.disabled).toBe(true);
    expect(Array.from($<HTMLSelectElement>("sae-transcribe-language")!.options, (each) => each.text)).toEqual(["Choose...", "Arabic (Gulf)", "English", "German"]);
    expect(Array.from($<HTMLSelectElement>("sae-transcribe-to-0")!.options, (each) => each.text)).toEqual(["Choose...", "Front", "Back", "Clipboard"]);
    pick("sae-transcribe-language", "de");
    expect(run.disabled).toBe(true);
    pick("sae-transcribe-to-0", "1");
    expect(run.disabled).toBe(false);
    run.click();
    expect(commands()).toEqual([{ cmd: "transcribe", note: "n1", ord: 0, file: 0, language: "de", to: 1 }]);
    expect(document.querySelector(".sae-menu")).toBeNull();
    expect(status().textContent).toContain("Transcribing...");
  });

  it("offers the user's own languages first, and to find out which of them it is", async () => {
    await mounted({ mine: ["en", "de"], to: 1 });
    press();
    const language = $<HTMLSelectElement>("sae-transcribe-language")!;
    expect(Array.from(language.options, (each) => each.text)).toEqual(["Choose...", "Automatic (one of your languages)", "English", "German", "Arabic (Gulf)"]);
    pick("sae-transcribe-language", "auto");
    $("sae-transcribe-0-run")!.click();
    expect(commands()).toMatchObject([{ cmd: "transcribe", language: "auto", to: 1 }]);
  });

  it("begins at once when the note type has both already", async () => {
    await mounted({ language: "en", to: -1 });
    press();
    expect(commands()).toEqual([{ cmd: "transcribe", note: "n1", ord: 0, file: 0, language: "en", to: -1 }]);
    press(); // locked
    expect(commands()).toHaveLength(1);
  });

  it.each(["add", "replace"])("shows the text first, as the field has words: corrected, then %s", async (how) => {
    const runtime = await mounted({ language: "de", to: 1 });
    press();
    runtime.receive({ type: "transcribed", note: "n1", ord: 0, text: "Guten Dag.", to: 1 });
    const text = $<HTMLTextAreaElement>("sae-transcribed-0-text")!;
    expect(text.value).toBe("Guten Dag.");
    text.value = "Guten Tag.";
    text.dispatchEvent(new Event("input", { bubbles: true }));
    $(`sae-transcribed-0-${how}`)!.click();
    expect(commands()[1]).toEqual({ cmd: "write-text", note: "n1", ord: 0, to: 1, text: "Guten Tag.", how });
    expect(document.querySelector(".sae-menu")).toBeNull();
  });

  it("checks the field's text: what differs is marked, and nothing is written unasked", async () => {
    const runtime = await mounted({ language: "de", to: -1 });
    document.querySelector<HTMLButtonElement>('[data-sae-menu="transcribe"]')!.click();
    const check = $<HTMLButtonElement>("sae-transcribe-0-check")!;
    expect(check.disabled).toBe(true); // the clipboard has no text of the card
    pick("sae-transcribe-to-0", "1");
    check.click();
    expect(commands()).toEqual([{ cmd: "transcribe", note: "n1", ord: 0, file: 0, language: "de", to: 1, check: true }]);
    const parts = [{ text: "Ein " }, { text: "Vertrag ", only: "field" }, { text: "Fertrag ", only: "heard" }, { text: "<b>." }];
    runtime.receive({ type: "transcribed", note: "n1", ord: 0, text: "Ein Fertrag <b>.", to: 1, match: { percent: 66, parts } });
    const match = $("sae-transcribed-0-match")!;
    expect(match.textContent).toBe("66 % of the words matchEin VertragFertrag<b>.");
    expect(Array.from(match.querySelectorAll("mark"), (mark) => [mark.title, mark.textContent])).toEqual([["In the field", "Vertrag"], ["Heard", "Fertrag"]]);
    expect(commands()).toHaveLength(1);
    pick("sae-transcribe-to-0", "0"); // another field: the comparison is not about it
    expect(match.hidden).toBe(true);
  });

  it("only copies to the clipboard", async () => {
    const runtime = await mounted({ language: "de", to: -1 });
    press();
    runtime.receive({ type: "transcribed", note: "n1", ord: 0, text: "Guten Tag.", to: -1 });
    expect($("sae-transcribed-0-replace")!.hidden).toBe(true);
    expect($("sae-transcribed-0-add")!.textContent).toBe("Copy");
    pick("sae-transcribe-to-0", "0"); // another field after all
    expect($("sae-transcribed-0-replace")!.hidden).toBe(false);
  });

  it("keeps a corrected text when the window is closed by accident", async () => {
    const runtime = await mounted({ language: "de", to: 1 });
    press();
    runtime.receive({ type: "transcribed", note: "n1", ord: 0, text: "one", to: 1 });
    const text = $<HTMLTextAreaElement>("sae-transcribed-0-text")!;
    text.value = "two";
    text.dispatchEvent(new Event("input", { bubbles: true }));
    document.body.click();
    expect($("sae-transcribed-0-text")).toBeNull();
    $("sae-show-text-0")!.click();
    expect($<HTMLTextAreaElement>("sae-transcribed-0-text")!.value).toBe("two");
  });

  it("offers to take a written text back", async () => {
    const runtime = await mounted({ language: "de", to: 1 });
    press();
    runtime.receive({ type: "status", note: "n1", ord: 0, kind: "info", text: "Wrote the text into Back.", wrote: true });
    $("sae-take-text-back-0")!.click();
    expect(commands()[1]).toEqual({ cmd: "take-text-back", note: "n1", ord: 0 });
  });

  it("knows the fields and the choice of the next note, which may be of another type", async () => {
    const runtime = await mounted({ language: "de", to: 1 }, ["Audio", "Transcript", "Meaning"]);
    press();
    configured({ languages: ["de", "en"], language: "en", to: 2 }, ["Audio", "Source", "Transcript"]);
    runtime.mount({ note: "n2", fields: [{ ord: 0, files: ["b.mp3"] }] });
    press();
    expect(commands().pop()).toMatchObject({ note: "n2", language: "en", to: 2 });
    configured({}, ["Audio", "Other"]); // and one that was never asked for
    runtime.mount({ note: "n3", fields: [{ ord: 0, files: ["c.mp3"] }] });
    press();
    expect(commands().pop()).toMatchObject({ note: "n2" });
    expect([...$("sae-transcribe-to-0")!.children].map((option) => option.textContent)).toEqual(["Choose...", "Audio", "Other", "Clipboard"]);
  });

  it("offers only what Settings still have", async () => {
    const runtime = await mounted({ language: "auto", to: 1, mine: ["de", "en"] });
    document.querySelector<HTMLButtonElement>('[data-sae-menu="transcribe"]')!.click();
    configured({ mine: ["de"] });
    runtime.adopt((window as unknown as { __snappyC: object }).__snappyC);
    expect($("sae-transcribe-language")).toBeNull(); // the window of before
    press();
    expect(commands()).toEqual([]); // it asks anew
    expect($("sae-transcribe-language")).not.toBeNull();
  });

  it("offers a corrected text again after a shortcut has edited the sound", async () => {
    const runtime = await mounted({ language: "de", to: 1 });
    press();
    runtime.receive({ type: "transcribed", note: "n1", ord: 0, text: "Guten Dag.", to: 1 });
    const text = $<HTMLTextAreaElement>("sae-transcribed-0-text")!;
    text.value = "Guten Tag.";
    text.dispatchEvent(new Event("input", { bubbles: true }));
    runtime.key("denoise");
    expect($("sae-transcribed-0-text")).toBeNull();
    runtime.receive({ type: "status", note: "n1", ord: 0, kind: "info", text: "Denoised." });
    expect(status().textContent).toBe("Denoised. The recognized text is in no field yet.Show");
    $("sae-show-text-0")!.click();
    expect($<HTMLTextAreaElement>("sae-transcribed-0-text")!.value).toBe("Guten Tag.");
  });
});

describe("the languages' names", () => {
  it.each([
    ["de", "de", "Deutsch"],
    ["ar-Levantine", "en", "Arabic (Levantine)"],
    ["zh-Hans", "pt_BR", "chinês simplificado"],
    ["no-Nynorsk", "en", "Norwegian Nynorsk"],
    ["xx-??", "en", "xx-??"],
  ])("%s in %s is %s", (code, locale, name) => expect(languageName(code, locale)).toBe(name));

  it("shows the words on the graph without writing them, and hides them again", async () => {
    const runtime = await mounted({ mine: ["de"], language: "de" });
    press(); // no field is chosen yet, and the graph needs none
    const show = $<HTMLButtonElement>("sae-transcribe-0-words")!;
    expect([show.textContent, show.disabled]).toEqual(["Show words on graph", false]);
    show.click();
    expect(commands()).toEqual([{ cmd: "transcribe", note: "n1", ord: 0, file: 0, language: "de", to: -1, show: true }]);
    runtime.receive({ type: "words", note: "n1", ord: 0, filename: "a.mp3", words: [{ text: "Hallo", start_ms: 0, end_ms: 400 }] });
    runtime.receive({ type: "status", note: "n1", ord: 0, kind: "info", text: "" });
    sent.length = 0;
    press();
    expect($("sae-transcribe-0-words")!.textContent).toBe("Hide words");
    $("sae-transcribe-0-words")!.click();
    press();
    $("sae-transcribe-0-words")!.click(); // they are known by now: only the graph is missing
    expect(commands()).toMatchObject([{ cmd: "analyze" }]);
  });
});
