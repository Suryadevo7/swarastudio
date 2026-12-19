import { useEffect, useRef } from "react";

interface Props {
  peaks: number[];
  duration: number;
  time: number;
  loop: [number, number] | null;
  onSeek: (t: number) => void;
  height?: number;
  markers?: { t: number; label?: string }[];
}

/** Canvas waveform with playback cursor, A–B loop shading and tap/drag to seek. */
export function Timeline({ peaks, duration, time, loop, onSeek, height = 72, markers = [] }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const dragging = useRef(false);

  useEffect(() => {
    const c = canvas.current;
    if (!c) return;
    const dpr = window.devicePixelRatio || 1;
    const w = c.clientWidth;
    c.width = w * dpr;
    c.height = height * dpr;
    const g = c.getContext("2d")!;
    g.scale(dpr, dpr);
    g.clearRect(0, 0, w, height);
    const x = (t: number) => (duration > 0 ? (t / duration) * w : 0);
    if (loop) {
      g.fillStyle = "rgba(234,138,18,0.18)";
      g.fillRect(x(loop[0]), 0, x(loop[1]) - x(loop[0]), height);
    }
    const n = peaks.length;
    const mid = height / 2;
    const played = x(time);
    for (let i = 0; i < w; i += 3) {
      const p = peaks[Math.floor((i / w) * n)] ?? 0;
      const h = Math.max(1, p * (height / 2 - 4));
      g.fillStyle = i < played ? "#6d4bc4" : "#c4b5fd";
      g.fillRect(i, mid - h, 2, 2 * h);
    }
    g.fillStyle = "#94a3b8";
    for (const m of markers) g.fillRect(x(m.t), 0, 1, 8);
    if (loop) {
      g.fillStyle = "#ea8a12";
      g.fillRect(x(loop[0]) - 1, 0, 3, height);
      g.fillRect(x(loop[1]) - 1, 0, 3, height);
    }
    g.fillStyle = "#1e1b4b";
    g.fillRect(played - 1, 0, 2, height);
  }, [peaks, duration, time, loop, height, markers]);

  const seekFromEvent = (clientX: number) => {
    const c = canvas.current;
    if (!c) return;
    const r = c.getBoundingClientRect();
    onSeek(Math.max(0, Math.min(1, (clientX - r.left) / r.width)) * duration);
  };

  return (
    <canvas
      ref={canvas}
      data-testid="timeline"
      className="w-full cursor-pointer touch-none rounded-xl bg-brand-50"
      style={{ height }}
      onPointerDown={(e) => {
        dragging.current = true;
        (e.target as HTMLCanvasElement).setPointerCapture(e.pointerId);
        seekFromEvent(e.clientX);
      }}
      onPointerMove={(e) => dragging.current && seekFromEvent(e.clientX)}
      onPointerUp={() => (dragging.current = false)}
    />
  );
}
