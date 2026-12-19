/** Sa naming tables (mirror of backend transcription/pitch.py) and helpers. */

export const NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
export const KATTAI = ["1", "1½", "2", "2½", "3", "4", "4½", "5", "5½", "6", "6½", "7"];
export const HINDUSTANI = ["White 1", "Black 1", "White 2", "Black 2", "White 3", "White 4", "Black 3", "White 5",
  "Black 4", "White 6", "Black 5", "White 7"];

export type Convention = "kattai" | "hindustani" | "western";

export function saLabel(pc: number, conv: Convention): string {
  if (conv === "kattai") return `${KATTAI[pc]} kattai`;
  if (conv === "hindustani") return HINDUSTANI[pc];
  return NOTE_NAMES[pc];
}

export const midiToHz = (m: number) => 440 * 2 ** ((m - 69) / 12);
export const hzToMidi = (f: number) => 69 + 12 * Math.log2(f / 440);

/** Sa in Hz for a pitch class + cents, placed in the usual singing range (C3..B3 → 130–247 Hz). */
export function saHz(pc: number, cents = 0, octave = 3): number {
  return midiToHz(12 * (octave + 1) + pc + cents / 100);
}

export interface SaName {
  hz: number;
  pitch_class: number;
  western: string;
  deviation_cents: number;
  kattai: string;
  hindustani: string;
}

export function describeSa(hz: number): SaName {
  const m = hzToMidi(hz);
  const n = Math.round(m);
  const pc = ((n % 12) + 12) % 12;
  return {
    hz,
    pitch_class: pc,
    western: `${NOTE_NAMES[pc]}${Math.floor(n / 12) - 1}`,
    deviation_cents: Math.round((m - n) * 1000) / 10,
    kattai: KATTAI[pc],
    hindustani: HINDUSTANI[pc],
  };
}

export const centsText = (c: number) => (Math.abs(c) < 3 ? "" : ` ${c > 0 ? "+" : "−"}${Math.abs(Math.round(c))} cents`);
