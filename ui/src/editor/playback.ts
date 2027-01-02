// Playback in a field (F-PLY-01..05, F-CHO-04): where it starts and ends, its passes, and what the browser does by itself.
//
// The runtime in core.ts is one of these: it has the fields, their status line and the menus.
import type { BridgeCommand, QuickSettings, StatusKind } from "../shared/contracts";
import { t } from "../shared/t";
import { BUTTONS } from "./buttons";
import { icon } from "./icons";
import { playbackWindow, type Range } from "./region";
import { END_UNTOLD_MS, JUST_STARTED_MS, type FieldControls, type Mark, type Menus, type PlayState } from "./shared";

const REST_MS = 60; // of an <audio> that has just played, before it gets another file

const TEXT = { play: BUTTONS.play[0], pause: t`Pause`, noAudio: t`No [sound:...] reference found in the current field.` };
// The clips Qt WebEngine plays wrong even as a whole: after a seek, and some at their first or last few ms. They play from
// a WAV copy whenever there can be one; the others only from a cursor or to a selection's end (seekable.ts).
export const NO_SEEK = /\.(ogg|oga|opus)$/i;

const LOADED = 1; // HTMLMediaElement.HAVE_METADATA, which is 30 letters in the page's script (P12)

export abstract class Playback {
  abstract note: string;
  abstract send(command: BridgeCommand): void;
  protected menus: Menus | null = null; // once editor-lazy.js has arrived
  protected fields = new Map<number, FieldControls>();

  abstract quickValue<Key extends keyof QuickSettings>(ord: number, key: Key): QuickSettings[Key];
  abstract setStatus(field: FieldControls, kind: StatusKind, text: string, more?: { code?: string }): void;
  protected abstract prepare(field: FieldControls): HTMLAudioElement | null;
  protected abstract setSource(field: FieldControls, audio: HTMLAudioElement, url: string): void;
  protected abstract copyOf(field: FieldControls): string | null;
  protected abstract makeCopy(field: FieldControls, part?: boolean): void;
  protected abstract explainError(field: FieldControls, audio: HTMLAudioElement): void;

  mark(field: FieldControls): Mark {
    const key = field.filename ?? "";
    let mark = field.marks.get(key);
    if (!mark) field.marks.set(key, (mark = { cursorMs: 0 }));
    return mark;
  }

  // The selection when it is a part of the clip: what repeat loops, and where playback finishes.
  partial(field: FieldControls): Range | null {
    const track = field.track;
    const selection = track && track.filename === field.filename ? (this.mark(field).selection ?? null) : null;
    return selection && track && (selection.startMs > 0 || selection.endMs < track.duration_ms) ? selection : null;
  }

  // What Play plays: from the cursor to the end of the selection or clip; after an edit from the region's start. A
  // field without a drawn graph for its file plays the whole file.
  private windowOf(field: FieldControls, fromRegionStart: boolean): Range | null {
    const track = field.track;
    if (!track || track.filename !== field.filename) return null;
    const mark = field.marks.get(field.filename ?? "");
    const selection = mark?.selection ?? null;
    return playbackWindow(fromRegionStart || mark?.fromStart ? 0 : (mark?.cursorMs ?? 0), selection, track.duration_ms);
  }

  // The same, and where the sound has to end for it.
  protected setWindow(field: FieldControls, fromRegionStart: boolean): Range | null {
    const region = this.windowOf(field, fromRegionStart);
    field.windowEnd = region && region.endMs < (field.track?.duration_ms ?? 0) ? region.endMs : Infinity;
    return region;
  }

  // Auto-advance holds from one start of playback to the next: a repeated selection of a drawn graph (F-CHO-04).
  private countPasses(field: FieldControls): void {
    const { ord } = field;
    const selected = field.track?.filename === field.filename && this.mark(field).selection;
    field.passes = field.repeat && selected && this.quickValue(ord, "chorusing_auto_advance_by_default") ? { done: 0, of: this.quickValue(ord, "chorusing_auto_advance_repeats") } : null;
  }

  suspend(field: FieldControls): boolean {
    this.menus?.stopTake(field);
    if (field.state !== "playing") return false;
    field.due = field.wait !== null; // the next pass was on its way
    this.clearWait(field);
    field.held = true;
    this.hush(field);
    return true;
  }

  moved(field: FieldControls, patch: { cursorMs?: number; selection?: Range | null; stepped?: boolean }, resume: boolean): void {
    const mark = this.mark(field);
    if (patch.stepped || patch.cursorMs !== undefined) mark.fromStart = patch.stepped;
    if (patch.cursorMs !== undefined) mark.cursorMs = patch.cursorMs;
    if (patch.selection !== undefined) {
      mark.selection = patch.selection;
      mark.stepped = patch.stepped;
      if (!patch.selection) {
        field.passStart = 0; // a cleared selection leaves the whole clip to repeat
        field.passes = null; // and no marker to advance to
      }
    }
    if (mark.selection || mark.cursorMs > 0) this.makeCopy(field, true); // ready before Play is pressed
    const audio = field.audio;
    if (!audio) return;
    const region = this.setWindow(field, false);
    const start = region?.startMs ?? mark.cursorMs;
    if (resume && field.state === "playing") {
      this.clearWait(field);
      this.countPasses(field);
      field.passStart = start;
      this.playFrom(field, audio, start, false);
      this.tick(field);
    } else if (field.state === "paused") {
      field.moved = true; // the next Play starts there
    }
  }

  resume(field: FieldControls): void {
    const { audio } = field;
    if (field.state !== "playing" || !audio) return;
    field.held = false;
    if (field.awaited !== null) this.playFrom(field, audio, field.awaited, field.afterEdit);
    else if (field.due) this.playPass(field, audio);
    else if (audio.ended) this.onEnded(field, audio); // it was over before the page heard so
    else if (field.sourceEnd < field.windowEnd) this.playFrom(field, audio, audio.currentTime * 1000, false); // no selection ends it now
    else this.playAudio(field, audio);
    this.tick(field);
  }

  // The cursor line follows the audio, one frame at a time, while a graph is shown (F-GRA-01).
  protected tick(field: FieldControls): void {
    if (field.frame || !field.track) return;
    const step = () => {
      field.frame = 0;
      const audio = field.audio;
      if (field.state !== "playing" || !audio) return;
      if (!audio.paused) {
        this.menus?.progress(field, audio.currentTime * 1000);
        if (this.atWindowEnd(field, audio)) return;
      }
      field.frame = requestAnimationFrame(step);
    };
    field.frame = requestAnimationFrame(step);
  }

  // The selection's end, for a clip without a copy: it would play on, but not for us. A copy ends there by itself, to the
  // sample; looked at from here it would lose its last few ms.
  protected atWindowEnd(field: FieldControls, audio: HTMLAudioElement): boolean {
    if (field.sourceEnd === field.windowEnd) return false;
    if (field.state !== "playing" || audio.paused || audio.currentTime * 1000 < field.windowEnd) return false;
    this.passEnded(field, audio);
    return true;
  }

  // Without frames only the clip's own event says how far it is, every 250 ms: a timer sees an end before the next one.
  protected untilWindowEnd(field: FieldControls, audio: HTMLAudioElement): void {
    if (this.atWindowEnd(field, audio) || field.state !== "playing" || audio.paused || field.sourceEnd === field.windowEnd) return;
    const left = (field.windowEnd - audio.currentTime * 1000) / audio.playbackRate;
    if (left < 400) setTimeout(() => this.untilWindowEnd(field, audio), left);
  }

  // The toolbar's Play and the graph area's (F-GRA-03).
  private setPlayState(field: FieldControls, state: PlayState): void {
    if (field.state === state) return;
    field.state = state;
    if (state !== "playing" && field.frame) {
      cancelAnimationFrame(field.frame);
      field.frame = 0;
    }
    if (state === "stopped") this.menus?.progress(field, null); // the line goes back to the placed cursor
    this.showPlayState(field);
  }

  protected showPlayState(field: FieldControls): void {
    const { state } = field;
    const label = state === "playing" ? TEXT.pause : TEXT.play;
    field.root.querySelectorAll<HTMLButtonElement>('[data-sae-command="play"]').forEach((button) => {
      if (button.hasAttribute("aria-label")) {
        button.setAttribute("aria-label", label);
        button.innerHTML = icon(state === "playing" ? "pause" : "play");
      } else {
        button.textContent = label;
      }
    });
  }

  protected startPlayback(field: FieldControls, fromStart: boolean, afterEdit: boolean, atRegionStart = afterEdit): void {
    const audio = this.prepare(field);
    this.clearWait(field);
    if (field.filename === null || !audio) {
      this.setStatus(field, "error", TEXT.noAudio, { code: "AQE-MEDIA-001" });
      return;
    }
    for (const other of this.fields.values()) if (other !== field) this.stopPlayback(other); // one at a time
    field.afterEdit = afterEdit;
    field.moved = false;
    // The file may have come since, with a sync; else the error comes again, and is explained then.
    if (audio.error) this.setSource(field, audio, audio.getAttribute("src") ?? "");
    if (fromStart && !atRegionStart) this.menus?.placeStart(field, true);
    const region = this.setWindow(field, atRegionStart);
    this.setPlayState(field, "playing");
    if (fromStart) {
      this.countPasses(field);
      field.passStart = region?.startMs ?? 0;
      this.playFrom(field, audio, field.passStart, afterEdit);
    } else if (field.awaited !== null || field.next !== null) this.playFrom(field, audio, field.awaited ?? 0, false); // paused before it could start
    else this.playAudio(field, audio);
    this.send({ cmd: "playing", note: this.note, filename: field.filename });
    this.tick(field);
  }

  // Plays from ``ms`` to the window's end. A part plays from the clip's copy, and waits for one being made; so does an
  // edited Ogg clip. Without a copy an Ogg clip is loaded anew before a seek, which mostly works. A clip that played to
  // its end is loaded anew first; one still loading waits for its metadata before it seeks.
  private playFrom(field: FieldControls, audio: HTMLAudioElement, ms: number, afterEdit: boolean): void {
    const part = ms > 0 || field.windowEnd < Infinity || (afterEdit && NO_SEEK.test(field.filename ?? ""));
    if (part) this.makeCopy(field, true);
    if (part && field.copy?.made && field.copy.filename === field.filename) {
      let wanted = true;
      this.hush(field); // not on with what played before
      field.awaited = ms;
      field.ready = () => (wanted = false);
      void field.copy.made.then(() => {
        if (!wanted || field.audio !== audio || field.state !== "playing") return;
        field.ready = null;
        this.playFrom(field, audio, ms, afterEdit);
      });
      return;
    }
    const copy = this.copyOf(field);
    const next = copy ?? field.next;
    if (next !== null && audio.getAttribute("src") !== next) {
      const rest = this.rest(field);
      if (rest > 0) {
        let wanted = true;
        field.awaited = ms;
        field.ready = () => (wanted = false);
        setTimeout(() => {
          if (!wanted || field.audio !== audio || field.state !== "playing") return;
          field.ready = null;
          this.playFrom(field, audio, ms, afterEdit);
        }, rest);
        return;
      }
      this.setSource(field, audio, next);
    }
    const away = () => audio.readyState >= LOADED && Math.abs(audio.currentTime * 1000 - ms) > 1;
    // Of a sound that is over a busy browser can still tell an older place. Sent to just that place it stays at the end,
    // and plays from 0.
    const untold = audio.ended && !away();
    if (untold || (copy !== audio.getAttribute("src") && (field.exhausted || (away() && NO_SEEK.test(field.filename ?? ""))))) audio.load?.();
    field.exhausted = false;
    if (audio.readyState < LOADED && (afterEdit || ms > 0)) {
      this.playWhenLoaded(field, audio, ms);
      return;
    }
    if (away()) audio.currentTime = ms / 1000;
    this.playAudio(field, audio);
  }

  // An edited file plays once the browser knows its duration and format, as in the original (F-PLY-03); a user's
  // Play click plays at once instead, inside its gesture.
  private playWhenLoaded(field: FieldControls, audio: HTMLAudioElement, ms: number): void {
    const loaded = () => {
      field.ready = null;
      if (field.audio !== audio || field.state !== "playing") return;
      if (ms > 0) audio.currentTime = ms / 1000;
      this.playAudio(field, audio);
    };
    audio.addEventListener("loadedmetadata", loaded, { once: true });
    field.awaited = ms;
    field.ready = () => audio.removeEventListener("loadedmetadata", loaded);
  }

  // Every pause of ours. Chromium gives the sound output back a moment later; an <audio> that gets another file before
  // that leaves it open until Anki ends (1 of 1,000), with two more open files.
  protected hush(field: FieldControls): void {
    const { audio } = field;
    if (audio && !audio.paused) field.hushed = performance.now();
    audio?.pause();
  }

  /** How long the field's <audio> still has to rest before it gets another file, in ms. */
  protected rest(field: FieldControls): number {
    if (field.audio && !field.audio.paused) this.hush(field);
    return field.hushed + REST_MS - performance.now();
  }

  // A refused play (no autoplay without a gesture) leaves the field stopped; an AbortError is our own pause.
  private playAudio(field: FieldControls, audio: HTMLAudioElement): void {
    audio.playbackRate = this.quickValue(field.ord, "playback_speed_percent") / 100;
    field.asked = performance.now();
    field.awaited = null;
    void audio.play()?.catch((error: unknown) => {
      if ((error as Error | null)?.name === "NotAllowedError" && field.audio === audio) this.stopPlayback(field);
    });
  }

  protected pausePlayback(field: FieldControls): void {
    if (field.wait !== null) field.moved = true; // the pass is over: the next Play starts one
    this.clearWait(field);
    this.hush(field);
    this.menus?.paused(field);
    this.setPlayState(field, "paused");
  }

  // Repeat was switched off: a pass that waits for its pause does not come any more.
  endWait(field: FieldControls): void {
    if (field.wait !== null) this.stopPlayback(field);
  }

  protected stopPlayback(field: FieldControls): void {
    this.clearWait(field);
    this.hush(field);
    this.setPlayState(field, "stopped");
  }

  // Every start, pause and stop of a field's playback comes through here, so its recording falls silent here too.
  private clearWait(field: FieldControls): void {
    field.held = false;
    field.once = null;
    this.menus?.stopTake(field);
    if (field.wait !== null) {
      clearTimeout(field.wait);
      this.menus?.countdown(field, 0);
    }
    field.wait = null;
    field.ready?.();
    field.ready = null;
  }

  // The browser may pause by itself (another program takes the sound, a media key): the button says so, and plays on.
  // Rarely Chromium does so a few hundredths of a second after our own start: then it is started again, once.
  protected onPaused(field: FieldControls, audio: HTMLAudioElement): void {
    if (audio.paused) field.hushed = performance.now();
    if (field.audio !== audio || field.state !== "playing" || !audio.paused || field.held || field.wait !== null || field.ready) return;
    if (audio.ended) setTimeout(() => audio.ended && !field.ready && this.onEnded(field, audio), END_UNTOLD_MS);
    else if (performance.now() - field.asked < JUST_STARTED_MS) {
      this.playAudio(field, audio);
      field.asked = -JUST_STARTED_MS;
    } else this.setPlayState(field, "paused");
  }

  protected onEnded(field: FieldControls, audio: HTMLAudioElement): void {
    if (field.audio !== audio) return;
    field.exhausted = true;
    this.passEnded(field, audio);
  }

  // A pass reached its end, the clip's or the selection's. Without repeat playback stops, with the cursor where the next
  // one starts; with it that comes after the field's pause (F-PLY-02).
  private passEnded(field: FieldControls, audio: HTMLAudioElement): void {
    if (field.state !== "playing" || field.wait !== null) return; // or its end was seen already
    this.hush(field);
    const { once } = field;
    if (once) {
      this.stopPlayback(field);
      once();
      return;
    }
    let repeats = field.repeat;
    const { passes } = field;
    if (repeats && passes && ++passes.done >= passes.of) {
      passes.done = 0;
      repeats = this.menus?.advance(field) ?? false; // the practice ends after the first marker's passes
    }
    this.menus?.placeStart(field);
    if (!repeats) {
      this.setPlayState(field, "stopped");
      return;
    }
    if (field.pause > 0) this.menus?.countdown(field, field.pause);
    field.wait = setTimeout(() => {
      this.clearWait(field);
      if (field.state !== "playing") return;
      this.playPass(field, audio);
      this.tick(field);
    }, field.pause * 1000);
  }

  // Another pass: of the selection, or from where Play began.
  private playPass(field: FieldControls, audio: HTMLAudioElement): void {
    const start = this.menus?.placeStart(field);
    this.setWindow(field, false);
    this.playFrom(field, audio, start ?? (this.mark(field).fromStart ? 0 : field.passStart), false);
  }
}
