import { useEffect, useRef } from "react";

export interface LyricLine {
  text: string;
  time: number | null;
}

/** Index of the line being sung at time t (times already scaled to playback speed). */
export function currentLine(lines: LyricLine[], t: number, scale = 1): number {
  let idx = -1;
  lines.forEach((l, i) => {
    if (l.time !== null && l.time / scale <= t + 0.05) idx = i;
  });
  return idx;
}

/** Big, highlighted, auto-scrolling lyrics. `scale` = playback tempo (times are stored at original speed). */
export function LyricsView({ lines, time, scale = 1, onSeek }: { lines: LyricLine[]; time: number; scale?: number; onSeek?: (t: number) => void }) {
  const idx = currentLine(lines, time, scale);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = box.current?.querySelector<HTMLElement>(`[data-line="${idx}"]`);
    el?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [idx]);
  if (lines.length === 0) return null;
  return (
    <div ref={box} className="max-h-72 overflow-y-auto rounded-xl bg-brand-700 p-4 text-center" data-testid="lyrics-view">
      {lines.map((l, i) => (
        <p
          key={i}
          data-line={i}
          onClick={() => l.time !== null && onSeek?.(l.time / scale)}
          className={`cursor-pointer py-1 transition-all ${i === idx ? "text-2xl font-bold text-saffron-400" : i < idx ? "text-lg text-white/40" : "text-lg text-white/80"}`}
        >
          {l.text}
        </p>
      ))}
    </div>
  );
}
