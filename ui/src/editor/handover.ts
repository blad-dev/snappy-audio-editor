// editor-handover.js: the user has chosen another language, and the page's scripts are about to come again in it (SPEC C15).
// What the user has set in the toolbars and not saved goes over to them: values of the menus, the picked file, the graph,
// its selection, markers and part in view. Python runs this right before the script that mounts the note again.
import type { FieldControls, Mark, MenuHost, Menus } from "./shared";
import type { QuickSettings } from "../shared/contracts";

interface Left {
  file: number;
  preset: number;
  repeat: boolean;
  graph: boolean;
  marks: Map<string, Mark>;
  view: readonly [startMs: number, endMs: number] | null;
}
interface Were {
  note: string;
  local: Map<number, Partial<QuickSettings>>;
  pauses: Map<number, number>;
  fields: Map<number, Left>;
}
type Runtime = MenuHost & {
  fields: Map<number, FieldControls>;
  local: Map<number, Partial<QuickSettings>>;
  pauses: Map<number, number>;
  menus: Menus | null;
  mount(data: { note: string; fields: [] }): void;
  pickFile(field: FieldControls, index: number): void;
  analyze(field: FieldControls, wait: boolean): void;
};
type Page = Window & Record<`__snappy${string}`, unknown> & { __snappy?: Runtime; __snappyTurn?: number; __snappyWere?: Were };

const page = window as unknown as Page;
const LOOK_MS = 20;
const LOOKS = 1500; // half a minute: a slow computer, or a clip that takes long to analyze

function left(old: Runtime): Were {
  const typed = document.activeElement;
  if (typed instanceof HTMLElement && typed.closest(".sae-popover")) typed.blur(); // a number counts once it is left
  const fields = new Map<number, Left>();
  for (const [ord, field] of old.fields) {
    const seen = field.track ? old.menus?.graphState(field) : null;
    fields.set(ord, {
      file: field.file,
      preset: field.preset,
      repeat: field.repeat,
      graph: field.graph,
      marks: new Map(field.marks),
      view: seen ? [seen.viewportStartMs, seen.viewportEndMs] : null,
    });
  }
  return { note: old.note, local: old.local, pauses: old.pauses, fields };
}

function when(there: () => boolean, then: () => void, looks = LOOKS): void {
  if (page.__snappyTurn !== turn) return; // yet another language
  if (there()) then();
  else if (looks) window.setTimeout(() => when(there, then, looks - 1), LOOK_MS);
}

function goOn(were: Were, now: Runtime): void {
  delete page.__snappyWere;
  for (const [ord, values] of were.local) now.local.set(ord, values);
  for (const [ord, pause] of were.pauses) now.pauses.set(ord, pause);
  for (const [ord, field] of now.fields) {
    field.pause = were.pauses.get(ord) ?? field.pause;
    const last = were.note === now.note ? were.fields.get(ord) : undefined;
    if (!last) continue;
    field.repeat = last.repeat;
    field.preset = last.preset;
    field.marks = last.marks;
    now.pickFile(field, last.file);
    if (!last.graph || field.graph || field.filename === null) continue;
    field.graph = true;
    now.analyze(field, false);
    const { filename } = field;
    const { view } = last;
    if (view) {
      const drawn = () => field.filename !== filename || !now.fields.has(ord) || (field.track !== null && !!now.menus?.graphState(field)?.hasTrack);
      when(drawn, () => field.filename === filename && field.track && now.menus?.setViewport(field, view[0], view[1]));
    }
  }
}

const old = page.__snappy;
if (old) {
  page.__snappyWere = left(old);
  old.mount({ note: "", fields: [] }); // its sound stops, and its toolbars go
}
const turn = (page.__snappyTurn = (page.__snappyTurn ?? 0) + 1); // from now on the old scripts hear nothing (shared.ts)
page.__snappyQ = [];
for (const name of ["", "L", "Lazy", "Help", "Test"] as const) delete page[`__snappy${name}`];
document.querySelectorAll(".sae-tooltip").forEach((node) => node.remove());
const were = page.__snappyWere;
if (were) when(() => !!page.__snappy?.note, () => goOn(were, page.__snappy!));
