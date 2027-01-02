// Settings, the card of Transcribe: the user's languages, and which model writes each of them down.
import type { DialogCommand, SettingsConfig, SpeechModelOffer, SpeechModelsEvent, SpeechSettings } from "../shared/contracts";
import { byName, languageName } from "../editor/languages";
import { button, h } from "../editor/popover";
import { t } from "../shared/t";
import { check } from "./form";

const SMALL = "tinyasr"; // what is used without a choice

const downloading = (percent: number): string => t`Downloading… ${percent}%`;
function size(mb: number): string {
  return mb < 1000 ? t`${mb} MB` : t`${(mb / 1000).toFixed(1)} GB`;
}

export class SpeechFields {
  readonly node: HTMLElement;
  private chips = h("div", { class: "sae-chips", "data-testid": "transcribe-languages" });
  private rows = h("div", { class: "sae-models", "data-testid": "transcribe-models" });
  private known = new Map<string, SpeechModelsEvent>();

  constructor(
    private config: SettingsConfig,
    private speech: SpeechSettings,
    private send: (command: DialogCommand) => void,
  ) {
    const note = t`They come first in the lists. With two or more, “Automatic” finds out which of them is spoken.`;
    const models = t`TinyASR is small and fast. The large models make fewer mistakes, take longer and need 1.5 to 3.5 GB of free memory. The figures are for sentences read aloud (Google's FLEURS, as TinyASR's page gives them); with single words there can be more.`;
    const card = check(t`Use the graphics card for the large models`, "transcribe-on-card", config.transcribe_on_card, "", (value) => {
      config.transcribe_on_card = value;
      for (const code of this.own()) this.look(code);
    });
    const about = t`On a fast graphics card they need a quarter to half of the time. Each large model needs another download for it, of 0.8 to 4 GB. If the card cannot do it, the processor does.`;
    const failed = speech.card_failed === undefined ? [] : [h("span", { class: "sae-error", role: "alert", "data-testid": "transcribe-card-failed" }, t`The graphics card could not be used: ${speech.card_failed}`)];
    this.node = h(
      "div",
      { class: "sae-field", role: "group", "aria-label": t`Your languages` },
      h("span", {}, t`Your languages`),
      this.chips,
      h("span", { class: "sae-note" }, note),
      this.rows,
      h("span", { class: "sae-note" }, models),
      ...(speech.card ? [card, ...failed, h("span", { class: "sae-note" }, about)] : []),
    );
    this.draw();
  }

  receive(event: SpeechModelsEvent): void {
    if (event.card !== undefined && event.card !== this.config.transcribe_on_card) return; // asked before the switch was changed
    const before = this.known.get(event.language);
    this.known.set(event.language, event);
    this.row(event.language);
    // The same file may serve another of the user's languages.
    const here = (told?: SpeechModelsEvent): string => JSON.stringify(told?.offers.map((offer) => offer.here));
    if (before && here(before) !== here(event)) for (const code of this.own()) if (code !== event.language) this.look(code);
  }

  // Without a choice yet: those Transcribe has been used with.
  private own(): string[] {
    return this.config.transcribe_languages.length ? this.config.transcribe_languages : this.speech.mine;
  }

  private look(language: string): void {
    this.send({ cmd: "speech-models", language, act: "look", card: this.config.transcribe_on_card });
  }

  private change(own: string[]): void {
    this.config.transcribe_languages = own;
    this.draw().focus();
  }

  private draw(): HTMLElement {
    const { languages, locale } = this.speech;
    const own = this.own();
    const mine = byName(own, locale);
    const chips = mine.map(([code, name]) => {
      const chip = button({ class: "sae-chip", title: t`Remove ${name}`, "data-testid": `transcribe-language-${code}` }, name, " ×");
      chip.addEventListener("click", () => this.change(own.filter((other) => other !== code)));
      return chip;
    });
    const others = byName(languages.filter((code) => !own.includes(code)), locale);
    const add = h("select", { "aria-label": t`Add a language`, "data-testid": "transcribe-languages-add" });
    add.append(new Option(t`Add a language...`, ""), ...others.map(([code, name]) => new Option(name, code)));
    add.addEventListener("change", () => add.value && this.change([...own, add.value]));
    this.chips.replaceChildren(...chips, add);
    this.rows.replaceChildren(...mine.map(([code]) => h("div", { class: "sae-model", "data-testid": `transcribe-model-${code}` })));
    for (const [code] of mine) {
      if (this.known.has(code)) this.row(code);
      else this.look(code);
    }
    return add;
  }

  private row(language: string): void {
    const node = this.rows.querySelector(`[data-testid="transcribe-model-${language}"]`);
    const told = this.known.get(language);
    if (!node || !told) return;
    const focused = node.contains(document.activeElement) ? (document.activeElement as HTMLElement).dataset.testid : undefined;
    const wanted = this.config.transcribe_models[language] ?? SMALL;
    const chosen = told.offers.find(({ id }) => id === wanted) ?? told.offers[0]!;
    const state = node.querySelector<HTMLElement>(`[data-testid="transcribe-model-${language}-state"]`);
    if (state?.dataset.id === chosen.id && chosen.percent !== undefined && !told.error) {
      state.textContent = downloading(chosen.percent); // the rest stays: an open list, and the button under a click
      return;
    }
    const name = languageName(language, this.speech.locale);
    const list = h("select", { "aria-label": t`Model for ${name}`, "data-testid": `transcribe-model-${language}-choice` });
    list.append(...told.offers.map((offer) => new Option(this.described(offer, told.by_character === true), offer.id)));
    list.value = chosen.id;
    list.addEventListener("change", () => {
      const others = Object.entries(this.config.transcribe_models).filter(([code]) => code !== language);
      this.config.transcribe_models = Object.fromEntries(list.value === SMALL ? others : [...others, [language, list.value]]);
      this.row(language);
    });
    const problem = told.error ? [h("p", { class: "sae-error", role: "alert" }, told.error)] : [];
    node.replaceChildren(h("span", {}, name), list, this.state(language, chosen), ...problem);
    if (focused) node.querySelector<HTMLElement>(`[data-testid="${focused}"]`)?.focus();
  }

  private described({ name, mb, errors }: SpeechModelOffer, byCharacter: boolean): string {
    if (errors === undefined) return t`${name}, ${size(mb)}`;
    const figure = errors.toLocaleString(this.speech.locale.replace("_", "-"), { minimumFractionDigits: 1 });
    return byCharacter ? t`${name}, ${size(mb)}: ${figure} wrong characters in 100` : t`${name}, ${size(mb)}: ${figure} wrong words in 100`;
  }

  private state(language: string, { id, mb, here, percent, missing = mb }: SpeechModelOffer): HTMLElement {
    const does = (act: "fetch" | "cancel" | "remove", label: string, title = ""): HTMLElement => {
      const node = button({ class: "sae-button", title, "data-testid": `transcribe-model-${language}-${act}` }, label);
      node.addEventListener("click", () => this.send({ cmd: "speech-models", language, act, id, card: this.config.transcribe_on_card }));
      return node;
    };
    if (percent !== undefined) {
      const state = h("span", { class: "sae-note", role: "status", "data-id": id, "data-testid": `transcribe-model-${language}-state` }, downloading(percent));
      return h("span", { class: "sae-model-comes" }, state, does("cancel", t`Cancel`, t`What has come stays: the next download goes on from there.`));
    }
    if (here) return does("remove", t`Remove from this computer`, t`Free ${size(mb)}. The next use downloads it again.`);
    return does("fetch", t`Download (${size(missing)})`, t`Otherwise the first use downloads it.`);
  }
}
