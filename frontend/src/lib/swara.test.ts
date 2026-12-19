import { describe, expect, it } from "vitest";
import { cycleAt, noteAt, viewQuery } from "./swara";

describe("swara helpers", () => {
  const notes = [{ start: 0, end: 1 }, { start: 1, end: 1.5 }, { start: 2, end: 3 }];
  it("finds the sounding note", () => {
    expect(noteAt(notes, 0.5)).toBe(0);
    expect(noteAt(notes, 1.2)).toBe(1);
    expect(noteAt(notes, 1.7)).toBe(-1);
    expect(noteAt(notes, 2)).toBe(2);
    expect(noteAt(notes, -1)).toBe(-1);
  });
  it("finds the cycle and builds queries", () => {
    const c = [{ start: 0, end: 4, gap: false, angas: [] }, { start: 4, end: 8, gap: true, angas: [] }];
    expect(cycleAt(c, 5)).toBe(1);
    expect(cycleAt(c, 9)).toBe(-1);
    expect(viewQuery({ tradition: "carnatic", script: "tamil", tala: "adi", subdiv: 2, sam_shift: -1, numbers: true })).toBe(
      "tradition=carnatic&script=tamil&tala=adi&subdiv=2&sam_shift=-1&numbers=true",
    );
  });
});
