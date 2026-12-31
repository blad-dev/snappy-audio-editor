// The search in the Settings window (SPEC C76): all tabs below each other, and of them only what has the words that were
// typed. What is found is the setting itself, to be changed right there.
import { h } from "../editor/popover";
import { t } from "../shared/t";
import { found } from "./matching";

const HIDDEN = "sae-unmatched";
// What is found or not as one thing. A list of presets or triggers with its editor is one.
const ONE = ".sae-preset-tab,.sae-card.sae-bare,.sae-panel-row,.sae-shortcut,.sae-facts>div,.sae-actions>*,.sae-diagnostics-log>*,label,div.sae-field";
// What only holds such things, and is there while any of them is.
const AROUND = ".sae-found,.sae-card,.sae-card-body,.sae-panel-rows,.sae-section,.sae-cells,.sae-clicks,.sae-actions,.sae-facts,details";

export class SettingsSearch {
  readonly input = h("input", { type: "search", class: "sae-search", placeholder: t`Search settings`, "aria-label": t`Search settings`, title: t`Search settings (Ctrl+F)`, spellcheck: "false", "data-testid": "settings-search" });
  private none = h("p", { class: "sae-help", role: "status", "data-testid": "settings-search-none" });
  private page: HTMLElement | undefined;

  /** ``panels`` makes every tab's panel anew, ``show`` puts what is found in the tab's place, ``end`` brings the tab back. */
  constructor(
    private panels: () => Array<[name: string, panel: HTMLElement]>,
    private show: (found: HTMLElement) => void,
    private end: () => void,
  ) {
    this.input.addEventListener("input", () => this.search());
    this.input.addEventListener("keydown", (event) => {
      if (event.key !== "Escape" || !this.input.value) return; // an empty one lets Escape close the window
      event.preventDefault();
      event.stopPropagation();
      this.input.value = "";
      this.search();
    });
  }

  /** What was typed counts no more: a tab was chosen. */
  clear(): void {
    this.input.value = "";
    this.page = undefined;
  }

  /** Again, as after more of a tab is there. */
  search(): void {
    if (!this.input.value.trim()) {
      if (this.page) this.end();
      return;
    }
    if (!this.page) {
      this.page = h("div", { "data-testid": "settings-found" }, this.none, ...this.panels().map(([name, panel]) => h("div", { class: "sae-found", "data-name": name }, panel)));
      this.show(this.page);
    }
    const all = [...this.page.querySelectorAll<HTMLElement>(ONE)].filter((node) => !node.parentElement!.closest(ONE) && !node.closest(".sae-card-controls"));
    const hits = found(this.input.value, all.map(texts));
    all.forEach((node, index) => node.classList.toggle(HIDDEN, !!hits && !hits[index]));
    for (const node of this.page.querySelectorAll<HTMLElement>(AROUND)) {
      const inside = all.filter((one) => node.contains(one));
      if (!inside.length || inside.includes(node)) continue;
      const some = inside.some((one) => !one.classList.contains(HIDDEN));
      node.classList.toggle(HIDDEN, !some);
      if (node instanceof HTMLDetailsElement) node.open = some && !!hits;
    }
    this.none.textContent = hits && !hits.includes(true) ? t`Nothing found.` : "";
  }
}

/** The words a thing is found by: its own, and those of its card and tab. */
function texts(node: HTMLElement): string {
  const title = node.closest(".sae-card")?.querySelector(".sae-card-title");
  const names = [...node.querySelectorAll("input,textarea")].map((one) => (one as HTMLInputElement).value);
  return [node.closest<HTMLElement>(".sae-found")!.dataset.name, title, node].map((part) => (typeof part === "string" ? part : spoken(part))).concat(names).join(" ");
}

/** With a space between two elements, so that the end of one and the start of the next make no word. */
function spoken(node: Element | null | undefined): string {
  if (!node) return "";
  const said: string[] = [];
  const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) if (!walker.currentNode.parentElement!.closest(".sae-card-controls")) said.push(walker.currentNode.textContent!);
  return said.join(" ");
}
