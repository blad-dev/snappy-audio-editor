import { describe, expect, it } from "vitest";
import { allowed, found, mistakes } from "../src/dialogs/matching";

const TEXTS = ["Playback speed", "Volume step (dB)", "Repeat playback by default", "Lautstärke", "Громкость", "再生速度", "Tốc độ phát"];
const hits = (typed: string): string[] => TEXTS.filter((_, index) => found(typed, TEXTS)![index]);

describe("a search in Settings", () => {
  it("shows all of them while nothing is typed", () => {
    for (const typed of ["", "  ", "–", "!"]) expect(found(typed, TEXTS)).toBeNull();
  });

  it("finds words in any order, whole or in part, in small or large letters", () => {
    expect(hits("speed play")).toEqual(["Playback speed"]);
    expect(hits("PLAYBACK")).toEqual(["Playback speed", "Repeat playback by default"]);
    expect(hits("back")).toEqual(["Playback speed", "Repeat playback by default"]);
    expect(hits("db")).toEqual(["Volume step (dB)"]);
    expect(hits("speed volume")).toEqual([]);
  });

  it("finds letters with an accent also without it", () => {
    expect(hits("lautstarke")).toEqual(["Lautstärke"]);
    expect(hits("toc do")).toEqual(["Tốc độ phát"]);
  });

  it("allows each word its own typing mistakes, only when nothing is found without", () => {
    expect(hits("sped")).toEqual(["Playback speed"]);
    expect(hits("palyback sped")).toEqual(["Playback speed"]);
    expect(hits("volmue")).toEqual(["Volume step (dB)"]);
    expect(hits("громкасть")).toEqual(["Громкость"]);
    expect(hits("step")).toEqual(["Volume step (dB)"]);
    expect(hits("stp")).toEqual([]);
  });

  it("takes Chinese and Japanese as they are written", () => {
    expect(hits("速度")).toEqual(["再生速度"]);
    expect(hits("再生測度")).toEqual([]);
  });

  it("counts a missing, an extra, a wrong letter and two swapped ones as one mistake each", () => {
    expect(["volme", "vollume", "vilume", "voulme", "vol", "volume"].map((typed) => mistakes(typed, "volume"))).toEqual([1, 1, 1, 1, 0, 0]);
    expect(["abc", "abcd", "abcdefg", "abcdefgh", "再生速度"].map(allowed)).toEqual([0, 1, 1, 2, 0]);
  });
});
