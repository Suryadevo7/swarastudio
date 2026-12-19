import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { DroneButton } from "../components/DroneButton";
import { JobStatus } from "../components/JobStatus";
import { Mixer } from "../components/Mixer";
import { SaPicker } from "../components/SaPicker";
import { Button, Card, ErrorBox } from "../components/ui";
import { ApiError, fileUrl, get, post, put, type Job, type Song } from "../lib/api";
import { centsText, type Convention, describeSa, NOTE_NAMES, saHz, type SaName } from "../lib/shruti";
import { useJob } from "../lib/useJob";
import { useStems } from "./StemsTab";

interface Tonic {
  sa_hz: number;
  method: string;
  confidence: number;
  label: string;
  name: SaName;
  alternative_names: SaName[];
}
export interface AnalysisResp {
  analysis: { key: { key: string; confidence: number; alternatives: string[] }; tonic: Tonic; used_vocals: boolean; sa_manual?: { sa_hz: number } } | null;
  sa_hz: number | null;
  has_vocals: boolean;
}
interface ShiftOption { semitones: number; cents: number; total_cents: number; direction: string }
interface ShiftResult { files: Record<string, string>; semitones: number; cents: number; tempo: number; warning: string | null }

export function SaDisplay({ sa, convention }: { sa: SaName; convention: Convention }) {
  const main = convention === "kattai" ? `${sa.kattai} kattai` : convention === "hindustani" ? sa.hindustani : sa.western;
  return (
    <div>
      <p className="text-3xl font-bold text-brand-700">
        {main}
        <span className="text-lg font-normal text-slate-500">{centsText(sa.deviation_cents)}</span>
      </p>
      <p className="text-sm text-slate-600">
        {sa.western} · {sa.kattai} kattai · {sa.hindustani} · {sa.hz.toFixed(1)} Hz
      </p>
    </div>
  );
}

export function useConvention(): [Convention, (c: Convention) => void] {
  const [c, setC] = useState<Convention>(() => (localStorage.getItem("convention") as Convention) || "kattai");
  return [c, (v) => { localStorage.setItem("convention", v); setC(v); }];
}

const shiftText = (o: { semitones: number; cents: number }) => {
  if (o.semitones === 0 && o.cents === 0) return "No change";
  const dir = o.semitones + o.cents / 100 > 0 ? "Up" : "Down";
  const s = Math.abs(o.semitones);
  return `${dir} ${s} semitone${s === 1 ? "" : "s"}${o.cents ? ` ${o.cents > 0 ? "+" : "−"}${Math.abs(o.cents)}¢` : ""}`;
};

/** Song analysis: detected key & Sa, manual override, drone. Shared with the Swaras tab. */
export function SongSaCard({ song, convention, setConvention }: { song: Song; convention: Convention; setConvention: (c: Convention) => void }) {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["analysis", song.id], queryFn: () => get<AnalysisResp>(`/api/songs/${song.id}/analysis`) });
  const [jobId, setJobId] = useState<string | null>(null);
  const job = useJob(jobId);
  const [editing, setEditing] = useState(false);
  useEffect(() => {
    if (job?.status === "done") qc.invalidateQueries({ queryKey: ["analysis", song.id] });
  }, [job?.status, qc, song.id]);
  const analyze = async () => setJobId((await post<Job>(`/api/songs/${song.id}/analyze`)).id);
  const setSa = async (pc: number, cents: number) => {
    await put(`/api/songs/${song.id}/sa`, { sa_hz: saHz(pc, cents) });
    qc.invalidateQueries({ queryKey: ["analysis", song.id] });
  };
  const clearSa = async () => {
    await put(`/api/songs/${song.id}/sa`, {});
    qc.invalidateQueries({ queryKey: ["analysis", song.id] });
  };
  if (!data) return null;
  const a = data.analysis;
  const sa = data.sa_hz ? describeSa(data.sa_hz) : null;
  const busy = job && (job.status === "queued" || job.status === "running");
  return (
    <Card className="space-y-3">
      <h2 className="text-xl font-semibold">The song's key</h2>
      {!a && !busy && (
        <>
          {!data.has_vocals && <p className="text-sm text-slate-600">Tip: separate the voice first (Stems tab) for a better Sa guess.</p>}
          <Button onClick={analyze}>🔎 Find the key and Sa</Button>
        </>
      )}
      <JobStatus job={job} onRetry={analyze} />
      {a && (
        <p>
          Western key: <b>{a.key.key}</b> <span className="text-sm text-slate-500">(maybe {a.key.alternatives[0]})</span>
        </p>
      )}
      {sa && (
        <div className="space-y-2">
          <p className="font-medium">Sa (shruti) {a?.sa_manual ? "— chosen by you" : "— our guess"}:</p>
          <SaDisplay sa={sa} convention={convention} />
          {a && !a.sa_manual && (
            <p className="text-sm">
              Confidence: <b className={a.tonic.label === "High" ? "text-green-700" : a.tonic.label === "Medium" ? "text-amber-700" : "text-red-700"}>{a.tonic.label}</b>
              {a.tonic.alternative_names.length > 0 && (
                <> · Other possibilities: {a.tonic.alternative_names.map((n) => (convention === "kattai" ? `${n.kattai} kattai` : convention === "hindustani" ? n.hindustani : n.western)).join(", ")}</>
              )}
            </p>
          )}
          <DroneButton saHz={sa.hz} label="Sa drone" />
          <p className="text-sm text-slate-500">Play the drone with the song. If it doesn't sound like home, choose Sa yourself.</p>
        </div>
      )}
      {(a || sa) && (
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => setEditing(!editing)}>{editing ? "Done" : "✏️ Choose Sa myself"}</Button>
          {a?.sa_manual && <Button variant="ghost" onClick={clearSa}>Use the detected Sa</Button>}
          {a && !busy && <Button variant="ghost" onClick={analyze}>Detect again</Button>}
        </div>
      )}
      {editing && (
        <SaPicker pc={sa?.pitch_class ?? null} cents={sa?.deviation_cents ?? 0} convention={convention} onConvention={setConvention}
          onChange={(pc, c) => setSa(pc, c)} />
      )}
    </Card>
  );
}

export default function KeyTab({ song }: { song: Song }) {
  const [convention, setConvention] = useConvention();
  const { data: stems } = useStems(song.id);
  const { data: analysisResp } = useQuery({ queryKey: ["analysis", song.id], queryFn: () => get<AnalysisResp>(`/api/songs/${song.id}/analysis`) });
  const { data: mySaSetting } = useQuery({ queryKey: ["setting", "my_sa"], queryFn: () => get<{ pc?: number; cents?: number }>("/api/settings/my_sa") });
  const { data: peaks } = useQuery({ queryKey: ["peaks", song.id], queryFn: () => get<number[]>(song.peaks_url) });
  const [myPc, setMyPc] = useState<number | null>(null);
  const [myCents, setMyCents] = useState(0);
  const [options, setOptions] = useState<ShiftOption[]>([]);
  const [semis, setSemis] = useState(0);
  const [cents, setCents] = useState(0);
  const [tempo, setTempo] = useState(100);
  const [wide, setWide] = useState(false);
  const [target, setTarget] = useState<"mix" | "instrumental" | "stems">("mix");
  const [jobId, setJobId] = useState<string | null>(null);
  const job = useJob<ShiftResult>(jobId);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (mySaSetting && mySaSetting.pc !== undefined && myPc === null) {
      setMyPc(mySaSetting.pc);
      setMyCents(mySaSetting.cents ?? 0);
    }
  }, [mySaSetting, myPc]);

  const songSa = analysisResp?.sa_hz ?? null;
  useEffect(() => {
    if (myPc === null || !songSa) return setOptions([]);
    get<{ options: ShiftOption[] }>(`/api/shruti/match?song_sa_hz=${songSa}&user_sa=${encodeURIComponent(NOTE_NAMES[myPc])}&user_cents=${myCents}`)
      .then((r) => setOptions(r.options))
      .catch(() => setOptions([]));
  }, [myPc, myCents, songSa]);

  const sep = stems?.separations["2stem"] ?? stems?.separations["2stem_fast"] ?? stems?.separations["4stem"];
  const stemNames = sep ? Object.keys(sep.stems).filter((s) => !(stems?.separations["4stem"] === sep && s === "instrumental")) : [];

  const make = async () => {
    setError(null);
    const list = target === "mix" ? ["mix"] : target === "instrumental" ? ["instrumental"] : stemNames;
    try {
      setJobId((await post<Job>(`/api/songs/${song.id}/shift`, { semitones: semis, cents, tempo: tempo / 100, stems: list })).id);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    }
  };
  const saveMySa = (pc: number, c: number) => {
    setMyPc(pc);
    setMyCents(c);
    void put("/api/settings/my_sa", { pc, cents: c });
  };
  const range = wide ? 12 : 7;
  const result = job?.status === "done" ? job.result : null;

  return (
    <div className="space-y-4">
      <SongSaCard song={song} convention={convention} setConvention={setConvention} />

      <Card className="space-y-3">
        <h2 className="text-xl font-semibold">Match my shruti</h2>
        <p className="text-slate-600">Tap your own Sa. We'll find how much to raise or lower the song.</p>
        <SaPicker pc={myPc} cents={myCents} onChange={saveMySa} convention={convention} onConvention={setConvention} />
        {myPc !== null && <DroneButton saHz={saHz(myPc, myCents)} label="my Sa" />}
        {myPc !== null && !songSa && <p className="text-amber-800">First find the song's Sa (above).</p>}
        {options.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {options.map((o, i) => (
              <Button key={o.total_cents} variant={i === 0 ? "primary" : "secondary"} onClick={() => {
                if (Math.abs(o.semitones) > 7) setWide(true);
                setSemis(o.semitones);
                setCents(o.cents);
              }}>
                {shiftText(o)} {i === 0 && options.length > 1 ? "(closest)" : ""}
              </Button>
            ))}
          </div>
        )}
      </Card>

      <Card className="space-y-4">
        <h2 className="text-xl font-semibold">Change key and speed</h2>
        <label className="block">
          <span className="font-medium">Key: {shiftText({ semitones: semis, cents })}</span>
          <div className="flex items-center gap-2">
            <Button variant="secondary" className="!px-4 text-xl" aria-label="Lower" onClick={() => setSemis(Math.max(-range, semis - 1))}>−</Button>
            <input type="range" min={-range} max={range} value={semis} aria-label="Semitones" className="flex-1" onChange={(e) => setSemis(Number(e.target.value))} />
            <Button variant="secondary" className="!px-4 text-xl" aria-label="Higher" onClick={() => setSemis(Math.min(range, semis + 1))}>+</Button>
          </div>
          {!wide && <button className="text-sm text-brand-600 underline" onClick={() => setWide(true)}>Need more than 7? Show ±12</button>}
        </label>
        <label className="block">
          <span className="text-sm">Fine: {cents > 0 ? "+" : ""}{cents} cents</span>
          <input type="range" min={-50} max={50} value={cents} aria-label="Cents" className="w-full" onChange={(e) => setCents(Number(e.target.value))} />
        </label>
        <label className="block">
          <span className="font-medium">Practice speed: {tempo}%</span>
          <input type="range" min={50} max={120} step={5} value={tempo} aria-label="Speed" className="w-full" onChange={(e) => setTempo(Number(e.target.value))} />
          <span className="text-sm text-slate-500">Slower for learning; the pitch stays the same.</span>
        </label>
        <fieldset className="space-y-1">
          <legend className="font-medium">Apply to</legend>
          {([["mix", "The whole song"], ["instrumental", "Music only (karaoke)"], ["stems", "Each part separately (for the mixer)"]] as const).map(([v, l]) => (
            <label key={v} className={`flex min-h-12 items-center gap-3 rounded-xl px-2 ${v !== "mix" && !sep ? "opacity-40" : ""}`}>
              <input type="radio" name="target" className="h-6 w-6" checked={target === v} disabled={v !== "mix" && !sep} onChange={() => setTarget(v)} />
              {l}
            </label>
          ))}
          {!sep && <p className="text-sm text-slate-500">Separate the voice first (Stems tab) to use the other options.</p>}
        </fieldset>
        <Button className="w-full text-lg" onClick={make} disabled={!!job && (job.status === "running" || job.status === "queued")}>
          ✨ Make it
        </Button>
        {error && <ErrorBox message={error} />}
        <JobStatus job={job} onRetry={make} />
        {result?.warning && <p className="rounded-lg bg-amber-100 p-2 text-sm">{result.warning}</p>}
        {result && peaks && (
          <div className="space-y-2">
            <p className="font-semibold">Ready: {shiftText(result)} · speed {Math.round(result.tempo * 100)}%</p>
            <Mixer
              peaks={peaks}
              urls={Object.fromEntries(Object.entries(result.files).map(([k, v]) => [k, fileUrl(song.id, v)]))}
              downloads={Object.fromEntries(Object.entries(result.files).map(([k, v]) => [k, fileUrl(song.id, v, true)]))}
            />
          </div>
        )}
      </Card>
    </div>
  );
}
