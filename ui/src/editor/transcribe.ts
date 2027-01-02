// Transcribe: the language and the field it asks for, and the window in which the user sees the text before it goes
// into a field that has words already.
import type { HowToWrite, SpeechSettings, TextMatch, TranscribedEvent } from "../shared/contracts";
import { t } from "../shared/t";
import { pageConfig } from "./menu-specs";
import { button, h } from "./popover";
import type { FieldControls, MenuHost } from "./shared";

export const TRANSCRIBE = "transcribe";
export const TRANSCRIBED = "transcribed";
const CLIPBOARD = -1;
// Names the browser does not know, or not as people say them: the code it does know, and what is special.
const NAMES: Readonly<Record<string, readonly [string, string?]>> = {
  "ar-Gulf": ["ar", t`Gulf`],
  "ar-Levantine": ["ar", t`Levantine`],
  "ku-Kurmanji": ["ku", "Kurmancî"],
  "ku-Sorani": ["ku", "سۆرانی"],
  "no-Nynorsk": ["nn"],
};

export function languageName(code: string, locale: string): string {
  const [known, special] = NAMES[code] ?? [code];
  let name = known;
  try {
    name = new Intl.DisplayNames([locale.replace("_", "-"), "en"], { type: "language" }).of(known) ?? known;
  } catch {
    // an unknown locale or code: the code says it, too
  }
  return special ? `${name} (${special})` : name;
}

interface Draft {
  text: string;
  to: number;
  match?: TextMatch;
  // The field that ``match`` is about.
  compared: number;
}

/** How much agrees, and the field's text, in it the words that differ: the field's own, then what was heard instead. */
function compared({ percent, parts }: TextMatch): HTMLElement[] {
  const words = parts.map(({ text, only }) => {
    if (!only) return text;
    return h("mark", { class: only === "field" ? "sae-field" : "sae-heard-word", title: only === "field" ? t`In the field` : t`Heard` }, text.trim());
  });
  return [h("strong", {}, t`${percent} % of the words match`), h("p", { dir: "auto" }, ...words)];
}

export class Transcribe {
  private readonly speech: SpeechSettings = { languages: [], locale: "en", ...pageConfig().speech };
  // What was heard and is in no field yet, by field: closing the window does not lose it.
  private readonly drafts = new Map<FieldControls, Draft>();

  constructor(private readonly host: MenuHost) {}

  /** Whether the note type has a language and a field already, so that the button needs to ask nothing. */
  get chosen(): boolean {
    return this.speech.language !== undefined && this.speech.to !== undefined;
  }

  /** ``check``: only compare the text with the words of the field. */
  run(field: FieldControls, check = false): void {
    const { language, to } = this.speech;
    const { host } = this;
    if (host.busy || field.filename === null || language === undefined || to === undefined) return;
    this.drafts.delete(field);
    host.lock(field);
    host.setStatus(field, "processing", t`Transcribing...`);
    host.send({ cmd: "transcribe", note: host.note, ord: field.ord, file: field.file, language, to, ...(check && { check }) });
  }

  /** The small window of the button's arrow; ``go`` closes it and begins. */
  ask(field: FieldControls, go: (check: boolean) => void): HTMLElement[] {
    const { languages, locale } = this.speech;
    const names = languages.map((code) => [code, languageName(code, locale)] as const).sort((a, b) => a[1].localeCompare(b[1], locale.replace("_", "-")));
    const language = this.select("language", names, this.speech.language, t`Choose...`);
    const to = this.targets(field, this.speech.to);
    const start = button({ class: "sae-pop-button sae-pop-run", "data-testid": `sae-transcribe-${field.ord}-run` }, t`Transcribe`);
    const check = button({ class: "sae-pop-button", title: t`Compares what is said with the text of the field and shows the differences. Changes nothing by itself.`, "data-testid": `sae-transcribe-${field.ord}-check` }, t`Check text`);
    const sync = (): void => {
      this.speech.language = language.value || undefined;
      this.speech.to = to.value === "" ? undefined : Number(to.value);
      start.disabled = !this.chosen;
      check.disabled = !this.chosen || this.speech.to === CLIPBOARD;
    };
    language.addEventListener("change", sync);
    to.addEventListener("change", sync);
    start.addEventListener("click", () => go(false));
    check.addEventListener("click", () => go(true));
    sync();
    return [
      h("p", { class: "sae-pop-desc" }, t`Writes down what is said. Experimental: check the text.`),
      h("label", { class: "sae-pop-preset" }, t`Language`, language),
      h("label", { class: "sae-pop-preset" }, t`Field`, to),
      h("div", { class: "sae-pop-runs" }, check, start),
    ];
  }

  heard(field: FieldControls, { text, to, match }: TranscribedEvent): void {
    this.drafts.set(field, { text, to, match, compared: to });
  }

  has(field: FieldControls): boolean {
    return this.drafts.has(field);
  }

  /** The window with the text; ``done`` closes it once the text has gone somewhere. */
  check(field: FieldControls, done: () => void): HTMLElement[] {
    const draft = this.drafts.get(field);
    if (!draft) return [];
    const text = h("textarea", { class: "sae-heard", rows: "4", dir: "auto", "aria-label": t`Recognized text`, "data-testid": `sae-transcribed-${field.ord}-text` });
    text.value = draft.text;
    const to = this.targets(field, draft.to);
    const match = draft.match && h("div", { class: "sae-match", "data-testid": `sae-transcribed-${field.ord}-match` }, ...compared(draft.match));
    const write = (how: HowToWrite, label: string, title: string, main = false): HTMLButtonElement => {
      const node = button({ class: `sae-pop-button${main ? " sae-pop-run" : ""}`, title, "data-testid": `sae-transcribed-${field.ord}-${how}` }, label);
      node.addEventListener("click", () => {
        if (this.host.busy || !draft.text.trim()) return;
        this.drafts.delete(field);
        done();
        this.host.lock(field);
        this.host.send({ cmd: "write-text", note: this.host.note, ord: field.ord, to: draft.to, text: draft.text, how });
      });
      return node;
    };
    const add = write("add", t`Add`, t`Put the text at the end of the field`, true);
    const replace = write("replace", t`Replace`, t`Put the text in the place of the field's words. Its sounds and pictures stay.`);
    const sync = (): void => {
      draft.text = text.value;
      draft.to = Number(to.value);
      const copies = draft.to === CLIPBOARD;
      add.textContent = copies ? t`Copy` : t`Add`;
      add.title = copies ? "" : t`Put the text at the end of the field`;
      replace.hidden = copies;
      if (match) match.hidden = draft.to !== draft.compared;
      add.disabled = replace.disabled = !draft.text.trim();
    };
    text.addEventListener("input", sync);
    to.addEventListener("change", sync);
    sync();
    return [...(match ? [match] : []), text, h("label", { class: "sae-pop-preset" }, t`Write into`, to), h("div", { class: "sae-pop-runs" }, replace, add)];
  }

  private targets(field: FieldControls, chosen: number | undefined): HTMLSelectElement {
    const names = (pageConfig().names ?? []).map((name, ord) => [String(ord), name] as const);
    return this.select("to", [...names, [String(CLIPBOARD), t`Clipboard`]], chosen === undefined ? undefined : String(chosen), t`Choose...`, field);
  }

  private select(name: string, options: ReadonlyArray<readonly [string, string]>, chosen: string | undefined, none: string, field?: FieldControls): HTMLSelectElement {
    const node = h("select", { "data-testid": `sae-transcribe-${name}${field ? `-${field.ord}` : ""}` });
    const known = options.some(([value]) => value === chosen);
    if (!known) node.append(h("option", { value: "" }, none));
    node.append(...options.map(([value, label]) => h("option", { value }, label)));
    node.value = known ? chosen! : "";
    return node;
  }
}
