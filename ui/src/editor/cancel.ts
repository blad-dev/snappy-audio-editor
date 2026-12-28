// The selection cancelled, and brought back by the toolbar's own Undo (SPEC C67). The step stands first in the page's
// copy of the file's history, so the button, its shortcut and its menu know it; Python's next word on the history, after
// an edit, replaces that copy and the step with it.
import { svgIcon } from "./icons";
import type { Range } from "./region";
import type { FieldControls, MenuHost } from "./shared";
import type { HistoryDirection } from "../shared/contracts";
import { t } from "../shared/t";

export const CANCEL = t`Cancel selection`;
export const CANCEL_TITLE = t`The sound stays as it is, and Undo brings the selection back (Esc)`;
export const CROSS = svgIcon("x", '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>');

const steps = new WeakMap<FieldControls["history"], { at: HistoryDirection; range: Range }>();

/** Which button the step waits behind. */
export const cancelStep = (field: FieldControls): HistoryDirection | undefined => steps.get(field.history)?.at;

function put(host: MenuHost, field: FieldControls, step: { at: HistoryDirection; range: Range } | null): void {
  const { history } = field;
  const old = steps.get(history);
  if (old) history[old.at].shift();
  if (step) {
    history[step.at].unshift(CANCEL);
    steps.set(history, step);
  } else steps.delete(history);
  host.updateHistoryButtons(field);
}

/** As if nothing had been selected; false when no part of the clip is. */
export function cancelSelection(host: MenuHost, field: FieldControls): boolean {
  const range = host.partial(field);
  if (!range || host.busy) return false;
  // What plays now ends where the selection did. In a comparison it may: the user's attempt follows it.
  const resume = field.state === "playing" && !field.once && host.suspend(field);
  host.moved(field, { selection: null }, false);
  host.mark(field).selection = { startMs: 0, endMs: field.track!.duration_ms };
  if (resume) host.resume(field);
  put(host, field, { at: "undo", range });
  return true;
}

/** Undo or Redo was pressed: true when the step was the next one that way. */
export function recallSelection(host: MenuHost, field: FieldControls, direction: HistoryDirection): boolean {
  const step = steps.get(field.history);
  if (!step || step.at !== direction) return false;
  if (direction === "redo") return cancelSelection(host, field);
  host.moved(field, { selection: step.range }, false);
  put(host, field, { at: "redo", range: step.range });
  return true;
}

/** The selection may have changed: a step that no longer fits it is over. */
export function settleSelection(host: MenuHost, field: FieldControls): void {
  const step = steps.get(field.history);
  const part = host.partial(field);
  if (step && (step.at === "undo" ? part : part?.startMs !== step.range.startMs || part.endMs !== step.range.endMs)) put(host, field, null);
}
