import { describe, expect, it } from "vitest";
import { lastIndexAtOrBefore, quartersToSeconds, secondsToQuarters, type BeatMap } from "./beatmap";

const map: BeatMap = [[0, 1.0], [1, 1.5], [2, 2.0], [3, 3.0]];

describe("beat map", () => {
  it("interpolates and extrapolates", () => {
    expect(secondsToQuarters(1.25, map)).toBeCloseTo(0.5);
    expect(secondsToQuarters(2.5, map)).toBeCloseTo(2.5);
    expect(secondsToQuarters(0.5, map)).toBeCloseTo(-1);
    expect(quartersToSeconds(2.5, map)).toBeCloseTo(2.5);
  });
  it("finds the current note", () => {
    expect(lastIndexAtOrBefore([0, 1, 2, 4], 3.5)).toBe(2);
    expect(lastIndexAtOrBefore([0, 1, 2, 4], -1)).toBe(-1);
    expect(lastIndexAtOrBefore([0, 1, 2, 4], 4)).toBe(3);
  });
});
