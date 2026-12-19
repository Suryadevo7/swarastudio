import { useEffect, useRef, useState } from "react";
import { formatTime } from "../lib/api";
import { StemPlayer } from "../lib/stemPlayer";
import { Timeline } from "./Timeline";
import { Button, ErrorBox, ProgressBar } from "./ui";

export const STEM_LABELS: Record<string, string> = {
  vocals: "🎤 Voice",
  instrumental: "🎻 Music (no voice)",
  drums: "🥁 Drums",
  bass: "🎸 Bass",
  other: "🎹 Other instruments",
  mix: "🎵 Full song",
};

interface Props {
  urls: Record<string, string>; // stem -> playable URL
  downloads?: Record<string, string>; // stem -> download URL
  peaks: number[];
  initialGains?: Record<string, number>;
  onTime?: (t: number) => void;
  seekTo?: { t: number; n: number } | null;
}

/** Stem mixer: per-stem volume, mute/solo, play/pause, seek, A–B loop, downloads. */
export function Mixer({ urls, downloads, peaks, initialGains, onTime, seekTo }: Props) {
  const player = useRef<StemPlayer | null>(null);
  const [loaded, setLoaded] = useState(0);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [loop, setLoop] = useState<[number, number] | null>(null);
  const [pendingA, setPendingA] = useState<number | null>(null);
  const [, force] = useState(0);
  const key = JSON.stringify(urls);

  useEffect(() => {
    const p = new StemPlayer();
    player.current = p;
    setReady(false);
    setLoaded(0);
    setPlaying(false);
    p.onEnded = () => setPlaying(false);
    p.load(urls, setLoaded)
      .then(() => {
        for (const [k, v] of Object.entries(initialGains ?? {})) p.setState(k, { gain: v });
        setReady(true);
      })
      .catch((e) => setError(`Could not load the audio: ${e.message}`));
    return () => p.destroy();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  useEffect(() => {
    let raf = 0;
    const tick = () => {
      const p = player.current;
      if (p) {
        setTime(p.currentTime);
        onTime?.(p.currentTime);
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [onTime]);

  useEffect(() => {
    if (seekTo && player.current) player.current.seek(seekTo.t);
  }, [seekTo]);

  if (error) return <ErrorBox message={error} />;
  if (!ready) return <ProgressBar value={loaded} label="Loading audio" />;
  const p = player.current!;

  const toggle = async () => {
    if (p.playing) p.pause();
    else await p.play();
    setPlaying(p.playing);
  };
  const markAB = () => {
    if (loop) {
      setLoop(null);
      p.setLoop(null);
      setPendingA(null);
    } else if (pendingA === null) {
      setPendingA(p.currentTime);
    } else {
      const ab: [number, number] = [Math.min(pendingA, p.currentTime), Math.max(pendingA, p.currentTime)];
      setLoop(ab);
      p.setLoop(ab);
      setPendingA(null);
    }
  };

  return (
    <div className="space-y-4">
      <Timeline peaks={peaks} duration={p.duration} time={time} loop={loop} onSeek={(t) => p.seek(t)} />
      <div className="flex flex-wrap items-center gap-2">
        <Button onClick={toggle} className="min-w-28 text-lg" aria-label={playing ? "Pause" : "Play"}>
          {playing ? "⏸ Pause" : "▶ Play"}
        </Button>
        <Button variant="secondary" onClick={() => p.seek(Math.max(0, p.currentTime - 5))} aria-label="Back 5 seconds">
          ⏪ 5s
        </Button>
        <Button variant="secondary" onClick={markAB}>
          {loop ? "Stop repeat" : pendingA === null ? "🔁 Repeat from here" : "🔁 …to here"}
        </Button>
        <span className="ml-auto font-mono text-slate-600">
          {formatTime(time)} / {formatTime(p.duration)}
        </span>
      </div>
      <div className="space-y-3">
        {p.stems().map((name) => {
          const s = p.getState(name);
          return (
            <div key={name} className="rounded-xl bg-brand-50 p-3">
              <div className="flex items-center gap-2">
                <span className="flex-1 font-semibold">{STEM_LABELS[name] ?? name}</span>
                <Button
                  variant={s.muted ? "primary" : "secondary"}
                  className="!min-h-10 !px-3 text-sm"
                  aria-pressed={s.muted}
                  onClick={() => {
                    p.setState(name, { muted: !s.muted });
                    force((x) => x + 1);
                  }}
                >
                  {s.muted ? "Muted" : "Mute"}
                </Button>
                <Button
                  variant={s.solo ? "primary" : "secondary"}
                  className="!min-h-10 !px-3 text-sm"
                  aria-pressed={s.solo}
                  onClick={() => {
                    p.setState(name, { solo: !s.solo });
                    force((x) => x + 1);
                  }}
                >
                  Only this
                </Button>
                {downloads?.[name] && (
                  <a href={downloads[name]} download className="rounded-lg px-2 py-2 text-brand-600" aria-label={`Download ${name}`}>
                    ⬇️
                  </a>
                )}
              </div>
              <input
                type="range"
                min={0}
                max={150}
                value={Math.round(s.gain * 100)}
                aria-label={`${name} volume`}
                className="mt-1 w-full"
                onChange={(e) => {
                  p.setState(name, { gain: Number(e.target.value) / 100 });
                  force((x) => x + 1);
                }}
              />
            </div>
          );
        })}
      </div>
    </div>
  );
}
