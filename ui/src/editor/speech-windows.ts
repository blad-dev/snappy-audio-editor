// editor-speech.js: the two windows of Transcribe, fetched at their first use: the language and the field it asks for,
// and what was heard, compared with the field's words, before it goes into a field that has some (P12).
import type { HowToWrite, TextMatch } from "../shared/contracts";
import { t } from "../shared/t";
import { languageOptions } from "./languages";
import { button, h } from "./popover";
import type { FieldControls } from "./shared";
import type { Transcribe } from "./transcribe";

const CLIPBOARD = -1;

/** How much agrees, and the field's text, in it the words that differ: the field's own, then what was heard instead. */
function compared({ percent, parts }: TextMatch): HTMLElement[] {
  const words = parts.map(({ text, only }) => {
    if (!only) return text;
    return h("mark", { class: only === "field" ? "sae-field" : "sae-heard-word", title: only === "field" ? t`In the field` : t`Heard` }, text.trim());
  });
  return [h("strong", {}, t`${percent} % of the words match`), h("p", { dir: "auto" }, ...words)];
}

/** What the button's arrow opens: the language and the field. */
function ask(speech: Transcribe, field: FieldControls, close: (refocus: boolean) => void): HTMLElement[] {
  const settings = speech.speech;
  const go = (check: boolean): void => {
    close(true);
    speech.run(field, check);
  };
  const language = select("language", languageOptions(settings), settings.language, t`Choose...`);
  const to = targets(speech, field, settings.to);
  const start = button({ class: "sae-pop-button sae-pop-run", "data-testid": `sae-transcribe-${field.ord}-run` }, t`Transcribe`);
  const check = button({ class: "sae-pop-button", title: t`Compares what is said with the text of the field and shows the differences. Changes nothing by itself.`, "data-testid": `sae-transcribe-${field.ord}-check` }, t`Check text`);
  const shows = speech.hasWords(field);
  const words = button({ class: "sae-pop-button", title: t`Shows each word under the pitch curve where it is said. During playback the word that is heard lights up.`, "data-testid": `sae-transcribe-${field.ord}-words` }, shows ? t`Hide words` : t`Show words on graph`);
  const sync = (): void => {
    settings.language = language.value || undefined;
    settings.to = to.value === "" ? undefined : Number(to.value);
    start.disabled = !speech.chosen;
    words.disabled = !shows && settings.language === undefined;
    check.disabled = !speech.chosen || settings.to === CLIPBOARD;
  };
  language.addEventListener("change", sync);
  to.addEventListener("change", sync);
  start.addEventListener("click", () => go(false));
  check.addEventListener("click", () => go(true));
  words.addEventListener("click", () => {
    close(true);
    if (shows) speech.hide(field);
    else speech.showWords(field);
  });
  sync();
  return [
    h("p", { class: "sae-pop-desc" }, t`Writes down what is said. Experimental: check the text.`),
    h("label", { class: "sae-pop-preset" }, t`Language`, language),
    h("label", { class: "sae-pop-preset" }, t`Field`, to),
    h("div", { class: "sae-pop-runs" }, words, check, start),
  ];
}

/** What was heard, before it goes into a field that has words already. */
function text(speech: Transcribe, field: FieldControls, close: (refocus: boolean) => void): HTMLElement[] {
  const draft = speech.drafts.get(field);
  if (!draft) return [];
  const box = h("textarea", { class: "sae-heard", rows: "4", dir: "auto", "aria-label": t`Recognized text`, "data-testid": `sae-transcribed-${field.ord}-text` });
  box.value = draft.text;
  const to = targets(speech, field, draft.to);
  const match = draft.match && h("div", { class: "sae-match", "data-testid": `sae-transcribed-${field.ord}-match` }, ...compared(draft.match));
  const write = (how: HowToWrite, label: string, title: string, main = false): HTMLButtonElement => {
    const node = button({ class: `sae-pop-button${main ? " sae-pop-run" : ""}`, title, "data-testid": `sae-transcribed-${field.ord}-${how}` }, label);
    node.addEventListener("click", () => {
      if (speech.host.busy || !draft.text.trim()) return;
      speech.write(field, draft, how); // before the window closes: that offers a text that is in no field
      close(false);
    });
    return node;
  };
  const add = write("add", t`Add`, t`Put the text at the end of the field`, true);
  const replace = write("replace", t`Replace`, t`Put the text in the place of the field's words. Its sounds and pictures stay.`);
  const sync = (): void => {
    draft.text = box.value;
    draft.to = Number(to.value);
    const copies = draft.to === CLIPBOARD;
    add.textContent = copies ? t`Copy` : t`Add`;
    add.title = copies ? "" : t`Put the text at the end of the field`;
    replace.hidden = copies;
    if (match) match.hidden = draft.to !== draft.compared;
    add.disabled = replace.disabled = !draft.text.trim();
  };
  box.addEventListener("input", sync);
  to.addEventListener("change", sync);
  sync();
  return [...(match ? [match] : []), box, h("label", { class: "sae-pop-preset" }, t`Write into`, to), h("div", { class: "sae-pop-runs" }, replace, add)];
}

function targets({ names }: Transcribe, field: FieldControls, chosen: number | undefined): HTMLSelectElement {
  const fields = names.map((name, ord) => [String(ord), name] as const);
  return select("to", [...fields, [String(CLIPBOARD), t`Clipboard`]], chosen === undefined ? undefined : String(chosen), t`Choose...`, field);
}

function select(name: string, options: ReadonlyArray<readonly [string, string]>, chosen: string | undefined, none: string, field?: FieldControls): HTMLSelectElement {
  const node = h("select", { "data-testid": `sae-transcribe-${name}${field ? `-${field.ord}` : ""}` });
  const known = options.some(([value]) => value === chosen);
  if (!known) node.append(h("option", { value: "" }, none));
  node.append(...options.map(([value, label]) => h("option", { value }, label)));
  node.value = known ? chosen! : "";
  return node;
}

(window as Window & { __snappySpeech?: unknown }).__snappySpeech = (speech: Transcribe, kind: string, field: FieldControls, close: (refocus: boolean) => void) =>
  kind === "transcribe" ? ask(speech, field, close) : text(speech, field, close);
