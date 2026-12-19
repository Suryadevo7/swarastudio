import { useEffect, useMemo, useRef, useState } from "react";
import type { GridLabel, SwaraNote } from "../lib/swara";

export interface Contour { times: number[]; cents: (number | null)[] }

interface Props {
  contour: Contour;
  notes: SwaraNote[];
  grid: GridLabel[];
  time: number;
  selected: number | null;
  onSeek: (t: number) => void;
  windowSec?: number;
}

/** Scrolling pitch line (cents above Sa) over the raga's swara grid, with note boxes and a play cursor.
 *  Tap to jump to that moment. */
export function PitchContour({ contour, notes, grid, time, selected, onSeek, windowSec = 8 }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [width, setWidth] = useState(600);
  const left = 46;

  const range = useMemo(() => {
    const semis = notes.map((n) => n.semitone);
    const lo = semis.length ? Math.min(...semis) - 1.5 : -3;
    const hi = semis.length ? Math.max(...semis) + 1.5 : 14;
    return [lo, Math.max(hi, lo + 8)] as const;
  }, [notes]);
  const height = Math.round(Math.min(520, Math.max(240, (range[1] - range[0]) * 22)));

  useEffect(() => {
    const el = canvas.current?.parentElement;
    if (!el) return;
    const ro = new ResizeObserver(() => setWidth(el.clientWidth));
    ro.observe(el);
    setWidth(el.clientWidth);
    return () => ro.disconnect();
  }, []);

  const t0 = Math.max(0, time - windowSec * 0.3);
  useEffect(() => {
    const c = canvas.current;
    if (!c) return;
    const dpr = window.devicePixelRatio || 1;
    c.width = width * dpr;
    c.height = height * dpr;
    const g = c.getContext("2d")!;
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, width, height);
    const [lo, hi] = range;
    const plotW = width - left;
    const x = (t: number) => left + ((t - t0) / windowSec) * plotW;
    const y = (semi: number) => height - 8 - ((semi - lo) / (hi - lo)) * (height - 16);

    // swara grid lines with labels (octave dots drawn as small circles)
    g.font = "13px system-ui, sans-serif";
    g.textBaseline = "middle";
    for (let oct = Math.floor(lo / 12) - 1; oct <= Math.ceil(hi / 12); oct++) {
      for (const gl of grid) {
        const s = gl.pc + 12 * oct;
        if (s < lo || s > hi) continue;
        const yy = y(s);
        g.strokeStyle = gl.pc === 0 ? "#b45309" : gl.pc === 7 ? "#d6a35c" : "#e2e8f0";
        g.lineWidth = gl.pc === 0 ? 1.5 : 1;
        g.beginPath();
        g.moveTo(left, yy);
        g.lineTo(width, yy);
        g.stroke();
        g.fillStyle = gl.pc === 0 ? "#b45309" : "#475569";
        g.fillText(gl.text, 4, yy);
        const tw = g.measureText(gl.text).width;
        if (gl.komal) g.fillRect(4, yy + 8, tw, 1.5);
        for (let k = 0; k < Math.abs(oct); k++) {
          g.beginPath();
          g.arc(4 + tw / 2 + (k - (Math.abs(oct) - 1) / 2) * 5, oct > 0 ? yy - 10 : yy + 12, 1.8, 0, Math.PI * 2);
          g.fill();
        }
      }
    }

    // note boxes
    for (let i = 0; i < notes.length; i++) {
      const n = notes[i];
      if (n.end < t0 || n.start > t0 + windowSec) continue;
      const on = time >= n.start && time < n.end;
      g.fillStyle = i === selected ? "rgba(245, 158, 11, 0.45)" : on ? "rgba(91, 33, 182, 0.35)" : "rgba(91, 33, 182, 0.15)";
      const yy = y(n.semitone);
      g.fillRect(x(n.start), yy - 7, Math.max(2, x(n.end) - x(n.start)), 14);
    }

    // pitch line
    g.strokeStyle = "#1e293b";
    g.lineWidth = 2;
    g.beginPath();
    let pen = false;
    const { times, cents } = contour;
    let i0 = 0;
    while (i0 < times.length && times[i0] < t0) i0++;
    for (let i = Math.max(0, i0 - 1); i < times.length && times[i] <= t0 + windowSec + 0.1; i++) {
      const c = cents[i];
      if (c === null) {
        pen = false;
        continue;
      }
      const px = x(times[i]);
      const py = y(c / 100);
      if (pen) g.lineTo(px, py);
      else g.moveTo(px, py);
      pen = true;
    }
    g.stroke();

    // cursor
    g.strokeStyle = "#f59e0b";
    g.lineWidth = 2;
    g.beginPath();
    g.moveTo(x(time), 0);
    g.lineTo(x(time), height);
    g.stroke();
  }, [contour, notes, grid, time, selected, width, height, range, t0, windowSec]);

  const click = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const px = e.clientX - r.left;
    if (px < left) return;
    onSeek(Math.max(0, t0 + ((px - left) / (width - left)) * windowSec));
  };

  return (
    <div className="w-full">
      <canvas ref={canvas} onClick={click} style={{ width, height }} className="cursor-pointer rounded-xl bg-white"
        aria-label="Pitch of the voice over the swara lines. Tap to jump there." data-testid="pitch-contour" />
    </div>
  );
}
