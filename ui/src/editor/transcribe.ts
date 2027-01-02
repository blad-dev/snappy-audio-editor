// Transcribe: what the button does, and the texts that are in no field yet. Its windows are in speech-windows.ts.
import type { HowToWrite, SpeechSettings, TextMatch, TranscribedEvent } from "../shared/contracts";
import { t } from "../shared/t";
import { beside } from "./beside";
import { pageConfig } from "./menu-specs";
import type { FieldControls, MenuHost } from "./shared";

type Windows = (speech: Transcribe, kind: string, field: FieldControls, close: (refocus: boolean) => void) => HTMLElement[];
const win = window as Window & { __snappySpeech?: Windows };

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
  readonly speech: SpeechSettings = { languages: [], locale: "en", mine: [], ...pageConfig().speech };
  readonly names: readonly string[] = pageConfig().names ?? []; // of the note's fields
  // What was heard and is in no field yet, by field: closing the window does not lose it.
  readonly drafts = new Map<FieldControls, Draft>();

  constructor(readonly host: MenuHost) {}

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
