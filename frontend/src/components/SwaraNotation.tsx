import { useEffect, useRef } from "react";
import { formatTime } from "../lib/api";
import { cycleAt, noteAt, type Notation, type SwaraNote } from "../lib/swara";

/** One swara: letter (underlined if komal), octave dots above/below, variant marker, ~ for ornaments. */
export function SwaraGlyph({ note, className = "" }: { note: Pick<SwaraNote, "letter" | "variant" | "swara">; className?: string }) {
  const { octave, komal, ornament, short } = note.swara;
  const dots = (n: number) => (
    <span className="flex h-1.5 justify-center gap-0.5" aria-hidden>
      {Array.from({ length: n }, (_, i) => <span key={i} className="h-1.5 w-1.5 rounded-full bg-current" />)}
    </span>
  );
  const label = `${note.letter}${note.variant}${octave > 0 ? " upper" : octave < 0 ? " lower" : ""}${komal ? " komal" : ""}`;
  return (
    <span className={`inline-flex items-end ${short ? "opacity-60" : ""} ${className}`} aria-label={label}>
      <span className="inline-flex flex-col items-center leading-none">
        {dots(Math.max(0, octave))}
        <span className={`px-px ${komal ? "underline decoration-2 underline-offset-4" : ""}`}>{note.letter}</span>
        {dots(Math.max(0, -octave))}
      </span>
      {(note.variant || ornament) && (
        <span className="mb-1.5 text-[0.65em] leading-none">{note.variant}{ornament ? "~" : ""}</span>
      )}
    </span>
  );
}

interface Props {
  data: Notation;
  time: number;
  follow: boolean;
  selected: number | null;
  onPick: (noteIndex: number) => void;
}

/** Tala-grouped notation, synced to playback: the current cycle and swara are highlighted. */
export function SwaraNotation({ data, time, follow, selected, onPick }: Props) {
  const cur = noteAt(data.notes, time);
  const cyc = cycleAt(data.cycles, time);
  const rows = useRef<(HTMLDivElement | null)[]>([]);
  useEffect(() => {
    if (follow && cyc >= 0) rows.current[cyc]?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [cyc, follow]);
  const hind = data.tradition === "hindustani";

  return (
    <div className="space-y-1" data-testid="swara-notation">
      {data.cycles.map((c, ci) => (
        <div key={ci} ref={(el) => { rows.current[ci] = el; }}
          className={`flex items-start gap-2 rounded-lg px-1 py-1 ${ci === cyc ? "bg-saffron-500/15" : ""}`}>
          <span className="w-10 shrink-0 pt-3 text-right text-xs text-slate-400">{formatTime(Math.max(0, c.start))}</span>
          {c.gap ? (
            <span className="py-2 text-slate-400">( music )</span>
          ) : (
            <div className="flex flex-wrap items-end gap-y-2 text-2xl">
              {c.angas.map((anga, ai) => (
                <div key={ai} className="flex items-end">
                  <div className="flex flex-col">
                    {hind && <span className="h-4 pl-1 text-xs font-semibold text-saffron-600">{anga.mark}</span>}
                    <div className="flex items-end">
                      {anga.beats.map((beat, bi) => (
                        <span key={bi} className="mx-1 inline-flex items-end gap-1 border-b border-slate-200 px-0.5">
                          {beat.map((s, si) => {
                            if (s.kind === "note") {
                              return (
                                <span key={si} className="inline-flex">
                                  {s.notes.map((ni) => (
                                    <button key={ni} type="button" onClick={() => onPick(ni)}
                                      className={`min-h-10 min-w-7 rounded-md px-0.5 ${ni === cur ? "bg-brand-600 text-white" : ""} ${ni === selected ? "ring-2 ring-saffron-500" : ""}`}>
                                      <SwaraGlyph note={data.notes[ni]} />
                                    </button>
                                  ))}
                                </span>
                              );
                            }
                            const held = s.kind === "hold" && s.note !== null;
                            return (
                              <button key={si} type="button" disabled={!held} onClick={() => held && onPick(s.note!)}
                                className={`min-h-10 min-w-5 text-slate-400 ${held && s.note === cur ? "text-brand-600" : ""}`}>
                                {s.kind === "hold" ? data.prolong : data.rest}
                              </button>
                            );
                          })}
                        </span>
                      ))}
                    </div>
                  </div>
                  <span className="px-1 pb-1 text-slate-500">{ai === c.angas.length - 1 ? "||" : "|"}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
