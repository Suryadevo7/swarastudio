import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";
import { JobStatus } from "../components/JobStatus";
import { LyricsView, type LyricLine } from "../components/LyricsView";
import { Mixer } from "../components/Mixer";
import { Button, Card, ErrorBox } from "../components/ui";
import { ApiError, fileUrl, get, post, put, type Job, type Song } from "../lib/api";
import { NOTE_NAMES } from "../lib/shruti";
import { useJob } from "../lib/useJob";
import type { AnalysisResp } from "./KeyTab";
import { SeparateButtons, useStems } from "./StemsTab";

interface KaraokeResult { file: string; format: string; lufs: number; wav: string; duration: number }

function Step({ n, title, done, children }: { n: number; title: string; done?: boolean; children: React.ReactNode }) {
  return (
    <Card className="space-y-3">
      <h2 className="flex items-center gap-3 text-xl font-semibold">
        <span className={`flex h-9 w-9 items-center justify-center rounded-full text-white ${done ? "bg-green-600" : "bg-brand-600"}`}>{done ? "✓" : n}</span>
        {title}
      </h2>
      {children}
    </Card>
  );
}

function LyricsEditor({ song }: { song: Song }) {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["lyrics", song.id], queryFn: () => get<{ lines: LyricLine[] }>(`/api/songs/${song.id}/lyrics`) });
  const { data: peaks } = useQuery({ queryKey: ["peaks", song.id], queryFn: () => get<number[]>(song.peaks_url) });
  const [text, setText] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [lines, setLines] = useState<LyricLine[]>([]);
  const [next, setNext] = useState(0);
  const [time, setTime] = useState(0);
  const timeRef = useRef(0);
  const onTime = useCallback((t: number) => {
    timeRef.current = t;
    setTime(t);
  }, []);
  useEffect(() => {
    if (data) setLines(data.lines);
  }, [data]);

  const saveText = async () => {
    await put(`/api/songs/${song.id}/lyrics`, { text: text ?? "" });
    setText(null);
    qc.invalidateQueries({ queryKey: ["lyrics", song.id] });
  };
  const saveSync = async (ls: LyricLine[]) => {
    await put(`/api/songs/${song.id}/lyrics`, { lines: ls });
    qc.invalidateQueries({ queryKey: ["lyrics", song.id] });
  };
  const tap = () => {
    if (next >= lines.length) return;
    const ls = lines.map((l, i) => (i === next ? { ...l, time: Math.round(timeRef.current * 100) / 100 } : l));
    setLines(ls);
    setNext(next + 1);
    if (next + 1 >= lines.length) void saveSync(ls);
  };
  const undo = () => {
    if (next === 0) return;
    setLines(lines.map((l, i) => (i === next - 1 ? { ...l, time: null } : l)));
    setNext(next - 1);
  };
  const synced = lines.filter((l) => l.time !== null).length;
  if (!data) return null;

  return (
    <Card className="space-y-3">
      <h2 className="text-xl font-semibold">📝 Lyrics (optional)</h2>
      {text !== null || lines.length === 0 ? (
        <>
          <textarea
            className="min-h-40 w-full rounded-xl border-2 border-brand-100 p-3"
            placeholder="Paste the lyrics here, one line per line…"
            aria-label="Lyrics"
            value={text ?? lines.map((l) => l.text).join("\n")}
            onChange={(e) => setText(e.target.value)}
          />
          <Button onClick={saveText} disabled={!text?.trim()}>Save lyrics</Button>
        </>
      ) : (
        <>
          <p className="text-slate-600">{lines.length} lines · {synced} synced</p>
          {!syncing ? (
            <div className="flex flex-wrap gap-2">
              <Button onClick={() => { setSyncing(true); setNext(0); }}>👆 Tap to sync</Button>
              <Button variant="secondary" onClick={() => setText(lines.map((l) => l.text).join("\n"))}>Edit text</Button>
              {synced > 0 && <a className="flex min-h-12 items-center px-3 text-brand-600 underline" href={`/api/songs/${song.id}/lyrics.lrc`} download>Download .lrc</a>}
            </div>
          ) : (
            <div className="space-y-3">
              <p className="text-slate-600">Press Play. Each time a line starts, tap the big button.</p>
              {peaks && <Mixer peaks={peaks} urls={{ mix: song.audio_url }} onTime={onTime} />}
              <div className="rounded-xl bg-brand-50 p-3 text-center">
                <p className="text-sm text-slate-500">Next line:</p>
                <p className="text-xl font-semibold">{lines[next]?.text ?? "All done! 🎉"}</p>
              </div>
              <Button className="h-24 w-full text-2xl" onClick={tap} disabled={next >= lines.length} data-testid="tap">👆 TAP</Button>
              <div className="flex gap-2">
                <Button variant="secondary" onClick={undo} disabled={next === 0}>↩ Undo</Button>
                <Button variant="secondary" onClick={() => { void saveSync(lines); setSyncing(false); }}>Save &amp; close</Button>
              </div>
              <LyricsView lines={lines} time={time} />
            </div>
          )}
        </>
      )}
    </Card>
  );
}

export default function KaraokeTab({ song }: { song: Song }) {
  const { data: stems } = useStems(song.id);
  const { data: analysisResp } = useQuery({ queryKey: ["analysis", song.id], queryFn: () => get<AnalysisResp>(`/api/songs/${song.id}/analysis`) });
  const { data: mySa } = useQuery({ queryKey: ["setting", "my_sa"], queryFn: () => get<{ pc?: number; cents?: number }>("/api/settings/my_sa") });
  const { data: caps } = useQuery({ queryKey: ["karaoke-caps", song.id], queryFn: () => get<{ formats: string[] }>(`/api/songs/${song.id}/karaoke/capabilities`) });
  const { data: lyricsData } = useQuery({ queryKey: ["lyrics", song.id], queryFn: () => get<{ lines: LyricLine[] }>(`/api/songs/${song.id}/lyrics`) });
  const { data: peaks } = useQuery({ queryKey: ["peaks", song.id], queryFn: () => get<number[]>(song.peaks_url) });
  const [semis, setSemis] = useState(0);
  const [cents, setCents] = useState(0);
  const [tempo, setTempo] = useState(100);
  const [guide, setGuide] = useState(0);
  const [format, setFormat] = useState("mp3");
  const [match, setMatch] = useState<{ semitones: number; cents: number }[]>([]);
  const [jobId, setJobId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [time, setTime] = useState(0);
  const [seek, setSeek] = useState<{ t: number; n: number } | null>(null);
  const job = useJob<KaraokeResult>(jobId);

  const songSa = analysisResp?.sa_hz;
  useEffect(() => {
    if (!songSa || mySa?.pc === undefined) return;
    get<{ options: { semitones: number; cents: number }[] }>(`/api/shruti/match?song_sa_hz=${songSa}&user_sa=${encodeURIComponent(NOTE_NAMES[mySa.pc])}&user_cents=${mySa.cents ?? 0}`).then((r) => setMatch(r.options));
  }, [songSa, mySa]);

  if (!stems) return <p>Loading…</p>;
  const separated = !!(stems.separations["2stem"] || stems.separations["2stem_fast"] || stems.separations["4stem"]);
  const lines = lyricsData?.lines ?? [];
  const hasSync = lines.some((l) => l.time !== null);
  const make = async () => {
    setError(null);
    try {
      setJobId((await post<Job>(`/api/songs/${song.id}/karaoke`, { semitones: semis, cents, tempo: tempo / 100, guide: guide / 100, format })).id);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    }
  };
  const result = job?.status === "done" ? job.result : null;
  const shiftLabel = semis === 0 && cents === 0 ? "Original key" : `${semis + cents / 100 > 0 ? "Up" : "Down"} ${Math.abs(semis)}${cents ? ` ${cents > 0 ? "+" : "−"}${Math.abs(cents)}¢` : ""}`;

  return (
    <div className="space-y-4">
      <Step n={1} title="Remove the singer's voice" done={separated}>
        {separated ? <p className="text-green-700">Done. The music without the voice is ready.</p> : <SeparateButtons song={song} info={stems} />}
      </Step>

      <Step n={2} title="Choose your key">
        {match.length > 0 && (
          <div className="flex flex-wrap gap-2">
            <span className="w-full text-sm text-slate-600">To match your Sa:</span>
            {match.map((o) => (
              <Button key={`${o.semitones}${o.cents}`} variant="secondary" onClick={() => { setSemis(Math.max(-12, Math.min(12, o.semitones))); setCents(o.cents); }}>
                {o.semitones + o.cents / 100 > 0 ? "Up" : o.semitones + o.cents / 100 < 0 ? "Down" : "Same"} {Math.abs(o.semitones)}
              </Button>
            ))}
          </div>
        )}
        {match.length === 0 && <p className="text-sm text-slate-500">Tip: set your Sa and the song's Sa in the Key &amp; Shruti tab to get a suggestion.</p>}
        <p className="font-medium">{shiftLabel}</p>
        <div className="flex items-center gap-2">
          <Button variant="secondary" className="!px-4 text-xl" aria-label="Lower" onClick={() => setSemis(Math.max(-12, semis - 1))}>−</Button>
          <input type="range" min={-7} max={7} value={semis} aria-label="Semitones" className="flex-1" onChange={(e) => setSemis(Number(e.target.value))} />
          <Button variant="secondary" className="!px-4 text-xl" aria-label="Higher" onClick={() => setSemis(Math.min(12, semis + 1))}>+</Button>
        </div>
        <label className="block text-sm">
          Speed: {tempo}%
          <input type="range" min={50} max={120} step={5} value={tempo} aria-label="Speed" className="w-full" onChange={(e) => setTempo(Number(e.target.value))} />
        </label>
      </Step>

      <Step n={3} title="Guide voice">
        <p className="text-slate-600">A faint copy of the original singer helps you stay on track. 0% = pure karaoke.</p>
        <label className="block">
          <span className="font-medium">{guide}%</span>
          <input type="range" min={0} max={30} value={guide} aria-label="Guide voice" className="w-full" onChange={(e) => setGuide(Number(e.target.value))} />
        </label>
      </Step>

      <Step n={4} title="Make the karaoke file" done={!!result}>
        <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Format">
          {(caps?.formats ?? ["mp3", "wav", "m4a"]).map((f) => (
            <Button key={f} role="radio" aria-checked={format === f} variant={format === f ? "primary" : "secondary"} className="!min-h-10"
              disabled={f === "mp4" && !hasSync} onClick={() => setFormat(f)}>
              {f === "mp4" ? "Video with lyrics" : f.toUpperCase()}
            </Button>
          ))}
        </div>
        <p className="text-sm text-slate-500">MP3 works everywhere. WAV is best quality. {caps?.formats.includes("mp4") && !hasSync && "Sync the lyrics below to make a video."}</p>
        <Button className="w-full text-lg" disabled={!separated || (!!job && (job.status === "running" || job.status === "queued"))} onClick={make}>
          🎤 Make karaoke
        </Button>
        {error && <ErrorBox message={error} />}
        <JobStatus job={job} onRetry={make} />
        {result && peaks && (
          <div className="space-y-3">
            <a href={fileUrl(song.id, result.file, true)} download data-testid="karaoke-download">
              <Button className="w-full bg-green-600 text-lg hover:bg-green-700">⬇️ Download {result.format.toUpperCase()}</Button>
            </a>
            <p className="text-sm text-slate-500">Loudness: {result.lufs} LUFS (good for phones and speakers)</p>
            <Mixer peaks={peaks} urls={{ mix: fileUrl(song.id, result.wav) }} onTime={setTime} seekTo={seek} />
            <LyricsView lines={lines} time={time} scale={tempo / 100} onSeek={(t) => setSeek({ t, n: Date.now() })} />
          </div>
        )}
      </Step>

      <LyricsEditor song={song} />
    </div>
  );
}
