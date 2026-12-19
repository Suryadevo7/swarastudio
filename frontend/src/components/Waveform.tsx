import { useEffect, useRef } from "react";
import WaveSurfer from "wavesurfer.js";

/** Lightweight waveform from precomputed peaks (no audio decoding on the phone). */
export function PeaksWaveform({ peaks, duration, height = 56 }: { peaks: number[]; duration: number; height?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current || peaks.length === 0) return;
    const ws = WaveSurfer.create({
      container: ref.current,
      height,
      waveColor: "#a78bfa",
      progressColor: "#6d4bc4",
      cursorWidth: 0,
      interact: false,
      peaks: [peaks],
      duration,
      barWidth: 2,
      barGap: 1,
      barRadius: 2,
    });
    return () => ws.destroy();
  }, [peaks, duration, height]);
  return <div ref={ref} className="w-full" />;
}
