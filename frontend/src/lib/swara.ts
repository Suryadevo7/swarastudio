/** Types for the swara (Indian notation) API. */

export interface ScaleInfo {
  key: string;
  name: string;
  kind: "melakarta" | "thaat" | "raga" | "custom" | "chromatic";
  pcs: number[];
  variants: Record<string, number> | null;
  arohanam: number[];
  avarohanam: number[];
  tradition: string;
}
export interface TalaInfo { key: string; name: string; tradition: string; angas: number[]; marks: string[]; beats: number }
export interface SwaraMeta { melakartas: ScaleInfo[]; thaats: ScaleInfo[]; ragas: ScaleInfo[]; talas: TalaInfo[]; scripts: { key: string; label: string }[] }

export interface SwaraFlags { letter: number; octave: number; number: number | null; komal: boolean; tivra: boolean; ornament: boolean; short: boolean }
export interface SwaraNote {
  start: number;
  end: number;
  semitone: number;
  cents_mean: number;
  short: boolean;
  ornament: string | null;
  stable_end: number;
  duration: number;
  swara: SwaraFlags;
  letter: string;
  variant: string;
  text: string;
}
export interface SlotJ { kind: "note" | "hold" | "rest"; notes: number[]; note: number | null }
export interface CycleJ { start: number; end: number; gap: boolean; angas: { mark: string | null; beats: SlotJ[][] }[] }
export interface Suggestion { pcs: number[]; score: number; names: string[]; keys: string[] }
export interface GridLabel { pc: number; text: string; komal: boolean; letter: string; variant: string; swara: SwaraFlags }
export interface Notation {
  run: string;
  tradition: Tradition;
  script: string;
  tala: TalaInfo;
  subdiv: number;
  sam_shift: number;
  prolong: string;
  rest: string;
  edited: boolean;
  sa: { hz: number; western: string; kattai: string; hindustani: string; deviation_cents: number; pitch_class: number };
  sa_hz: number;
  tuning_cents: number;
  scale: ScaleInfo;
  suggestions: Suggestion[];
  notes: SwaraNote[];
  grid: GridLabel[];
  cycles: CycleJ[];
  lines: string[];
}
export type Tradition = "carnatic" | "hindustani";

export interface ViewOptions { tradition: Tradition; script: string; tala: string; subdiv: number; sam_shift: number; numbers: boolean }

export const viewQuery = (o: ViewOptions) =>
  new URLSearchParams({ tradition: o.tradition, script: o.script, tala: o.tala, subdiv: String(o.subdiv), sam_shift: String(o.sam_shift), numbers: String(o.numbers) }).toString();

/** Index of the note sounding at time t (or -1). Notes are sorted by start. */
export function noteAt(notes: { start: number; end: number }[], t: number): number {
  let lo = 0;
  let hi = notes.length - 1;
  let ans = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (notes[mid].start <= t) {
      ans = mid;
      lo = mid + 1;
    } else hi = mid - 1;
  }
  return ans >= 0 && t < notes[ans].end ? ans : -1;
}

/** Index of the tala cycle containing t (or -1). */
export const cycleAt = (cycles: CycleJ[], t: number) => cycles.findIndex((c) => t >= c.start && t < c.end);

