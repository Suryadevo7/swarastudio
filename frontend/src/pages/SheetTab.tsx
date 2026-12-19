import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { JobStatus } from "../components/JobStatus";
import { Mixer } from "../components/Mixer";
import { ScoreView } from "../components/ScoreView";
import { Button, Card, DraftBadge, ErrorBox, Field, selectCls } from "../components/ui";
import { ApiError, fileUrl, get, post, type Job, type Song, type SystemInfo } from "../lib/api";
import type { BeatMap } from "../lib/beatmap";
import { useJob } from "../lib/useJob";
import { SeparateButtons, useStems } from "./StemsTab";

interface SheetInfo {
  mode: string;
  bpm: number;
  key: string;
  time_sig: string;
  transpose: number;
  notes: number;
  files: { musicxml: string; midi: string; pdf: string };
  beat_map: BeatMap;
}

export default function SheetTab({ song }: { song: Song }) {
  const { data: stems } = useStems(song.id);
  const { data: sys } = useQuery({ queryKey: ["system"], queryFn: () => get<SystemInfo>("/api/system") });
  const { data: peaks } = useQuery({ queryKey: ["peaks", song.id], queryFn: () => get<number[]>(song.peaks_url) });
  const [mode, setMode] = useState<"melody" | "accompaniment">("melody");
  const [grid, setGrid] = useState(16);
  const [timeSig, setTimeSig] = useState("4/4");
  const [transpose, setTranspose] = useState(0);
  const [method, setMethod] = useState("crepe");
  const [quick, setQuick] = useState(false);
  const [jobId, setJobId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [time, setTime] = useState(0);
  const job = useJob<SheetInfo>(jobId);

  if (!stems) return <p>Loading…</p>;
  const separated = Object.keys(stems.separations).length > 0;
  const make = async () => {
    setError(null);
    try {
      setJobId((await post<Job>(`/api/songs/${song.id}/sheet`, {
        mode, grid, time_sig: timeSig, transpose, method, model: quick ? "tiny" : null,
      })).id);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    }
  };
  const info = job?.status === "done" ? job.result : null;

  return (
    <div className="space-y-4">
      {!separated && (
        <Card>
          <h2 className="mb-2 text-xl font-semibold">First, separate the voice from the music</h2>
          <SeparateButtons song={song} info={stems} />
        </Card>
      )}
      <Card className="space-y-4">
        <h2 className="text-xl font-semibold">Make sheet music</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="What to write down">
            <select className={selectCls} value={mode} onChange={(e) => setMode(e.target.value as "melody" | "accompaniment")}>
              <option value="melody">The tune that is sung (melody)</option>
              <option value="accompaniment">The music (accompaniment, piano style)</option>
            </select>
          </Field>
          <Field label="Shortest note">
            <select className={selectCls} value={grid} onChange={(e) => setGrid(Number(e.target.value))}>
              <option value={8}>Eighth notes (simpler)</option>
              <option value={16}>Sixteenth notes (more detail)</option>
            </select>
          </Field>
          <Field label="Time signature">
            <select className={selectCls} value={timeSig} onChange={(e) => setTimeSig(e.target.value)}>
              {["4/4", "3/4", "2/4", "6/8"].map((t) => <option key={t}>{t}</option>)}
            </select>
          </Field>
          <Field label={`Transpose: ${transpose > 0 ? "+" : ""}${transpose} semitones`} hint="Match the key you chose in Key & Shruti">
            <input type="range" min={-12} max={12} value={transpose} className="w-full" aria-label="Transpose" onChange={(e) => setTranspose(Number(e.target.value))} />
          </Field>
        </div>
        <details>
          <summary className="cursor-pointer text-brand-600">More options</summary>
          <div className="mt-2 space-y-2">
            {mode === "melody" && (
              <Field label="Melody method">
                <select className={selectCls} value={method} onChange={(e) => setMethod(e.target.value)}>
                  <option value="crepe">Pitch tracking (best for singing)</option>
                  <option value="basic-pitch">Note detector (try if the first one struggles)</option>
                </select>
              </Field>
            )}
            {sys?.device === "cpu" && (
              <label className="flex min-h-12 items-center gap-3">
                <input type="checkbox" className="h-6 w-6" checked={quick} onChange={(e) => setQuick(e.target.checked)} />
                Quick draft (about 8× faster on this computer, a little less accurate)
              </label>
            )}
          </div>
        </details>
        <Button className="w-full text-lg" onClick={make} disabled={!separated || (!!job && ["queued", "running"].includes(job.status))}>
          🎼 Write the notes
        </Button>
        {error && <ErrorBox message={error} />}
        <JobStatus job={job} onRetry={make} />
      </Card>
      {info && (
        <Card className="space-y-3">
          <DraftBadge />
          <p>
            Key <b>{info.key}</b> · {info.time_sig} · about <b>{Math.round(info.bpm)}</b> beats per minute · {info.notes} notes
            {info.transpose !== 0 && <> · transposed {info.transpose > 0 ? "+" : ""}{info.transpose}</>}
          </p>
          <div className="flex flex-wrap gap-2">
            <a href={fileUrl(song.id, info.files.pdf, true)} download><Button variant="secondary">⬇️ PDF</Button></a>
            <a href={fileUrl(song.id, info.files.musicxml, true)} download><Button variant="secondary">⬇️ MusicXML</Button></a>
            <a href={fileUrl(song.id, info.files.midi, true)} download><Button variant="secondary">⬇️ MIDI</Button></a>
          </div>
          {peaks && <Mixer peaks={peaks} urls={{ mix: song.audio_url }} onTime={setTime} />}
          {info.transpose !== 0 && <p className="text-sm text-slate-500">The audio plays in the original key.</p>}
          <ScoreView xmlUrl={fileUrl(song.id, info.files.musicxml)} beatMap={info.beat_map} time={time} />
        </Card>
      )}
    </div>
  );
}
