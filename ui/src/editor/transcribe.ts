// Transcribe: what the button does, and the texts that are in no field yet. Its windows are in speech-windows.ts.
import type { HowToWrite, SpeechSettings, TextMatch, TimedWord, TranscribedEvent } from "../shared/contracts";
import { t } from "../shared/t";
import { beside } from "./beside";
import { pageConfig } from "./menu-specs";
import type { FieldGraph } from "./graph";
import type { FieldControls, MenuHost, WordRow } from "./shared";

type Windows = (speech: Transcribe, kind: string, field: FieldControls, close: (refocus: boolean) => void) => HTMLElement[];
const win = window as Window & { __snappySpeech?: Windows; __snappyWords?: (words: readonly TimedWord[], lines: number) => WordRow };

export const TRANSCRIBE = "transcribe";
export const TRANSCRIBED = "transcribed";

export interface Draft {
  text: string;
  to: number;
  match?: TextMatch;
  // The field that ``match`` is about.
  compared: number;
}

export class Transcribe {
  speech!: SpeechSettings;
  names!: readonly string[]; // of the note's fields
  // What was heard and is in no field yet, by field: closing the window does not lose it.
  readonly drafts = new Map<FieldControls, Draft>();

  // By file: an edit makes a new one, and Undo brings the old one back.
  private readonly words = new Map<string, readonly TimedWord[]>();
  shown = true;

  constructor(
    readonly host: MenuHost,
    private readonly graphOf: (field: FieldControls) => FieldGraph | undefined,
  ) {
    this.configure();
  }

  /** What the page has for the shown note, whose type may be another than that of the note before. */
  configure(): void {
    const { speech, names = [] } = pageConfig();
    this.speech = { languages: [], locale: "en", mine: [], ...speech };
    this.names = names;
    for (const field of this.drafts.keys()) if (!this.host.shows(field)) this.drafts.delete(field);
  }

  hasWords(field: FieldControls): boolean {
    return this.shown && this.words.has(field.filename ?? "");
  }

  /** The words of ``field``'s file are known, or the user hides or shows them. */
  keep(field: FieldControls, filename: string, words: readonly TimedWord[]): void {
    this.words.set(filename, words);
    if (field.track) this.label(field, true);
  }

  hide(field: FieldControls): void {
    this.shown = false;
    this.label(field, true);
  }

  /** The row under the graph of ``field``; ``draw``: the graph is there and stays. */
  label(field: FieldControls, draw: boolean): void {
    const filename = field.track?.filename ?? "";
    const words = this.shown && this.words.get(filename);
    const row = (): void => {
      if (words && win.__snappyWords) this.graphOf(field)?.label(win.__snappyWords(words, this.speech.two_lines ? 2 : 1), draw);
    };
    if (!words) this.graphOf(field)?.label(null, draw);
    else if (win.__snappyWords) row();
    else
      beside("editor-words.js", () => {
        draw = true;
        if (field.track?.filename === filename && this.shown) row();
      });
  }

  /** Whether the note type has a language and a field already, so that the button needs to ask nothing. */
  get chosen(): boolean {
    return this.speech.language !== undefined && this.speech.to !== undefined;
  }

  /** Only show the words on the graph, which is drawn if it is not there yet. */
  showWords(field: FieldControls): void {
    const { host } = this;
    const { language } = this.speech;
    this.shown = true;
    if (host.busy || field.filename === null || language === undefined) return;
    if (this.words.has(field.filename)) {
      if (field.track) this.label(field, true);
      else host.analyze(field, true);
      return;
    }
    host.lock(field);
    host.setStatus(field, "processing", t`Transcribing...`);
    host.send({ cmd: "transcribe", note: host.note, ord: field.ord, file: field.file, language, to: -1, show: true });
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

  heard(field: FieldControls, { text, to, match }: TranscribedEvent): void {
    this.drafts.set(field, { text, to, match, compared: to });
  }

  has(field: FieldControls): boolean {
    return this.drafts.has(field);
  }

  /** One of the two windows, in ``node``; ``placed`` hears that it is there. Nobody needs them before the first use,
   * so they come in a script of their own (P12). */
  show(node: HTMLElement, kind: typeof TRANSCRIBE | typeof TRANSCRIBED, field: FieldControls, close: (refocus: boolean) => void, placed: () => void): void {
    const fill = (): void => {
      if (!node.isConnected || !win.__snappySpeech) return;
      node.replaceChildren(...win.__snappySpeech(this, kind, field, close));
      placed();
    };
    if (win.__snappySpeech) fill();
    else beside("editor-speech.js", fill);
  }

  write(field: FieldControls, { text, to }: Draft, how: HowToWrite): void {
    this.drafts.delete(field);
    this.host.lock(field);
    this.host.send({ cmd: "write-text", note: this.host.note, ord: field.ord, to, text, how });
  }
}
