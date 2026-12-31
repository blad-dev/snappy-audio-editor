// The graph's time viewport (F-GRA-04): the pure model, ported from the original's time-viewport.ts.
import { describe, expect, it } from "vitest";

import {
  canPan,
  fullViewport,
  isFull,
  panViewport,
  passStart,
  sameViewport,
  visibleSlice,
  wheelZoomFactor,
  zoomAround,
  zoomToRange,
  zoomViewport,
} from "../src/editor/viewport";

describe("the zoom model", () => {
  it("starts as the whole clip", () => {
    expect(fullViewport(4000)).toEqual({ startMs: 0, endMs: 4000, durationMs: 4000 });
    expect(fullViewport(-5)).toEqual({ startMs: 0, endMs: 0, durationMs: 0 });
  });

  it("zooms in by 1.25 around the anchor, which keeps its place in the view", () => {
    const view = zoomViewport(fullViewport(4000), 2000, 1.25);
    expect(view).toEqual({ startMs: 400, endMs: 3600, durationMs: 4000 });
    const near = zoomViewport(fullViewport(4000), 1000, 1.25); // a quarter in stays a quarter in
    expect((1000 - near.startMs) / (near.endMs - near.startMs)).toBeCloseTo(0.25, 2);
  });

  it("keeps the anchor's place in a view that is zoomed in already", () => {
    expect(zoomViewport({ startMs: 1000, endMs: 3000, durationMs: 4000 }, 1500, 2)).toEqual({ startMs: 1250, endMs: 2250, durationMs: 4000 });
  });

  it("stays as it is for a factor that is no zoom", () => {
    const view = { startMs: 1000, endMs: 3000, durationMs: 4000 };
    for (const factor of [1, 0, -2, Number.NaN]) expect(zoomViewport(view, 1500, factor)).toEqual(view);
  });

  it("goes back to the whole clip from a view without any width", () => {
    const none = { startMs: 1000, endMs: 1000, durationMs: 4000 };
    expect(zoomViewport(none, 1000, 1.25)).toEqual(fullViewport(4000));
    expect(panViewport(none, 100)).toEqual(fullViewport(4000));
  });

  it("knows the whole clip from a part of it, whichever end is missing", () => {
    expect(isFull(fullViewport(4000))).toBe(true);
    expect(canPan(fullViewport(4000))).toBe(false);
    for (const [startMs, endMs] of [[0, 3000], [1000, 4000], [1000, 3000]]) {
      const view = { startMs, endMs, durationMs: 4000 };
      expect([isFull(view), canPan(view)]).toEqual([false, true]);
    }
  });

  it("is another view as soon as one end or the clip's length differs", () => {
    const view = { startMs: 1000, endMs: 3000, durationMs: 4000 };
    expect(sameViewport(view, { ...view })).toBe(true);
    for (const other of [{ startMs: 900 }, { endMs: 3100 }, { durationMs: 5000 }]) expect(sameViewport(view, { ...view, ...other })).toBe(false);
  });

  it("never shows less than 250 ms", () => {
    let view = fullViewport(4000);
    for (let index = 0; index < 40; index++) view = zoomViewport(view, 1000, 1.25);
    expect(view.endMs - view.startMs).toBe(250);
    expect(view.startMs).toBeGreaterThanOrEqual(0);
  });

  it("zooms out again, and never past the whole clip", () => {
    const zoomed = zoomViewport(fullViewport(4000), 2000, 1.25);
    expect(zoomViewport(zoomed, 2000, 1 / 1.25)).toEqual(fullViewport(4000));
    expect(zoomViewport(fullViewport(4000), 2000, 1 / 1.25)).toEqual(fullViewport(4000));
    expect(zoomViewport(fullViewport(100), 50, 1.25)).toEqual(fullViewport(100)); // a clip under 250 ms
  });

  it("shows a long clip as a whole again after as many steps out as in, and jumps at none", () => {
    const steps = [fullViewport(600000)];
    for (let index = 0; index < 5; index++) steps.push(zoomViewport(steps[index], 400000, 1.25));
    expect(steps[1]).toEqual({ startMs: 80000, endMs: 560000, durationMs: 600000 });
    let view = steps[5];
    for (let index = 4; index >= 0; index--) expect(Math.abs((view = zoomViewport(view, 400000, 0.8)).startMs - steps[index].startMs)).toBeLessThan(5);
    expect(isFull(view)).toBe(true);
  });

  it("pans, stops at both ends, and does nothing on the whole clip", () => {
    const zoomed = zoomViewport(fullViewport(4000), 2000, 1.25);
    expect(panViewport(zoomed, 100)).toMatchObject({ startMs: 500, endMs: 3700 });
    expect(panViewport(zoomed, 5000)).toMatchObject({ startMs: 800, endMs: 4000 });
    expect(panViewport(zoomed, -5000)).toMatchObject({ startMs: 0, endMs: 3200 });
    expect(panViewport(fullViewport(4000), 300)).toEqual(fullViewport(4000));
  });

  it("zooms around a ratio of the plot, as the wheel does", () => {
    const view = zoomAround(fullViewport(4000), 0.25, 1.25);
    expect((1000 - view.startMs) / (view.endMs - view.startMs)).toBeCloseTo(0.25, 2);
  });

  it("fits a range with 10 % of padding on both sides, and keeps it inside the clip", () => {
    expect(zoomToRange(1000, 3000, 4000)).toEqual({ startMs: 800, endMs: 3200, durationMs: 4000 });
    expect(zoomToRange(3000, 1000, 4000)).toEqual({ startMs: 800, endMs: 3200, durationMs: 4000 });
    expect(zoomToRange(0, 400, 4000)).toEqual({ startMs: 0, endMs: 480, durationMs: 4000 });
    expect(zoomToRange(3900, 3950, 4000)).toEqual({ startMs: 3750, endMs: 4000, durationMs: 4000 }); // 250 ms at least
  });

  it("turns a wheel delta into a zoom factor, with the delta capped at 300", () => {
    expect(wheelZoomFactor(0)).toBe(1);
    expect(wheelZoomFactor(-100)).toBeCloseTo(Math.exp(0.15), 6);
    expect(wheelZoomFactor(-9999)).toBeCloseTo(Math.exp(0.45), 6);
    expect(wheelZoomFactor(9999)).toBeCloseTo(Math.exp(-0.45), 6);
    expect(wheelZoomFactor(Number.NaN)).toBe(1);
  });
});

describe("where a selection that has played starts again (SPEC C71)", () => {
  const part = { startMs: 1000, endMs: 9000 };
  const seen = (startMs: number, endMs: number) => ({ startMs, endMs, durationMs: 10000 });

  it.each([
    ["where the user clicked", "cursor", 4000, seen(3000, 6000), 4000],
    ["what is seen of it, when the click is out of view", "cursor", 1000, seen(3000, 6000), 3000],
    ["what is seen of it, when the click is outside the selection", "cursor", 500, seen(0, 10000), 1000],
    ["the start, when the click is too near the end to be heard", "cursor", 8960, seen(0, 10000), 1000],
    ["the start, when the selection is not in view", "cursor", 4000, seen(9500, 10000), 1000],
    ["the start, when only a sliver of its end is in view", "cursor", 4000, seen(8980, 9500), 1000],
    ["its start", "selection", 4000, seen(3000, 6000), 1000],
    ["what is seen of it, wherever the click was", "view", 4000, seen(3000, 6000), 3000],
    ["its start when all of it is seen", "view", 4000, seen(0, 10000), 1000],
  ] as const)("%s", (_name, way, cursorMs, view, expected) => {
    expect(passStart(way, part, cursorMs, view)).toBe(expected);
  });

  it("a moment before the end border, once that was moved", () => {
    expect(passStart("border", part, 4000, seen(3000, 6000), true)).toBe(7500);
    expect(passStart("border", part, 4000, seen(3000, 6000), false)).toBe(1000);
    expect(passStart("border", { startMs: 8000, endMs: 9000 }, 4000, seen(0, 10000), true)).toBe(8000);
  });
});

describe("the visible frames", () => {
  const times = [0, 10, 20, 30, 40, 50, 60, 70, 80, 90];

  it("keeps the frames in view and one beside each edge, so lines run out of the plot", () => {
    expect(visibleSlice(times, 25, 55)).toEqual([2, 7]); // 20 … 60
    expect(visibleSlice(times, 0, 90)).toEqual([0, 10]);
    expect(visibleSlice(times, 30, 30)).toEqual([2, 5]);
  });

  it("is empty beside the series and never reads outside it", () => {
    expect(visibleSlice(times, 200, 300)).toEqual([9, 10]);
    expect(visibleSlice([], 0, 100)).toEqual([0, 0]);
  });
});
