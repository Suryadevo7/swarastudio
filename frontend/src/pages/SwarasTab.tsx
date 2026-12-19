import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { JobStatus } from "../components/JobStatus";
import { Mixer } from "../components/Mixer";
import { type Contour, PitchContour } from "../components/PitchContour";
import { SwaraGlyph, SwaraNotation } from "../components/SwaraNotation";
import { Button, Card, DraftBadge, ErrorBox, Field, selectCls } from "../components/ui";
import { ApiError, del, fileUrl, get, post, put, type Job, type Song, type SystemInfo } from "../lib/api";
import { type Notation, type ScaleInfo, type SwaraMeta, type SwaraNote, type Tradition, viewQuery, type ViewOptions } from "../lib/swara";
import { useJob } from "../lib/useJob";
import { SongSaCard, useConvention } from "./KeyTab";
import { useStems } from "./StemsTab";

function useLocal<T>(key: string, init: T): [T, (v: T) => void] {
  const [v, setV] = useState<T>(() => {
    const s = localStorage.getItem(key);
    return s === null ? init : (JSON.parse(s) as T);
  });
  return [v, (x: T) => { localStorage.setItem(key, JSON.stringify(x)); setV(x); }];
}

const scaleLabel = (s: ScaleInfo) => (s.kind === "melakarta" ? `${s.key.split(":")[1]}. ${s.name}` : s.name);

export default function SwarasTab({ song }: { song: Song }) {
  const qc = useQueryClient();
  const [convention, setConvention] = useConvention();
  const { data: meta } = useQuery({ queryKey: ["swaraMeta"], queryFn: () => get<SwaraMeta>("/api/swara/meta"), staleTime: Infinity });
  const { data: sys } = useQuery({ queryKey: ["system"], queryFn: () => get<SystemInfo>("/api/system") });
  const { data: stems } = useStems(song.id);
  const { data: peaks } = useQuery({ queryKey: ["peaks", song.id], queryFn: () => get<number[]>(song.peaks_url) });

  const [tradition, setTradition] = useLocal<Tradition>("swaraTradition", convention === "hindustani" ? "hindustani" : "carnatic");
  const [script, setScript] = useLocal("swaraScript", "latin");
  const [scale, setScale] = useState("all");
  const [custom, setCustom] = useState("");
  const [mode, setMode] = useState<"simple" | "detailed">("simple");
  const [quick, setQuick] = useState(false);
  const [run, setRun] = useLocal<string | null>(`swaraRun:${song.id}`, null);
  const [tala, setTala] = useState(tradition === "hindustani" ? "teentaal" : "adi");
  const [subdiv, setSubdiv] = useState(2);
  const [samShift, setSamShift] = useState(0);
  const [numbers, setNumbers] = useState(true);
  const [jobId, setJobId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [time, setTime] = useState(0);
  const [seek, setSeek] = useState<{ t: number; n: number } | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [follow, setFollow] = useState(true);
  const job = useJob<{ run: string }>(jobId);

  useEffect(() => {
    if (job?.status === "done" && job.result) {
      setRun(job.result.run);
      setSelected(null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job?.status, job?.result]);

  const opts: ViewOptions = { tradition, script, tala, subdiv, sam_shift: samShift, numbers };
  const q = viewQuery(opts);
  const notation = useQuery({
    queryKey: ["swaras", song.id, run, q],
    queryFn: () => get<Notation>(`/api/songs/${song.id}/swaras/${run}?${q}`),
    enabled: !!run,
    retry: false,
    placeholderData: (prev) => prev,
  });
  const contour = useQuery({
    queryKey: ["contour", song.id, run],
    queryFn: () => get<Contour>(`/api/songs/${song.id}/swaras/${run}/contour`),
    enabled: !!run,
    staleTime: Infinity,
  });
  useEffect(() => {
    if (notation.error instanceof ApiError && notation.error.status === 404) setRun(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [notation.error]);

  const urls = useMemo<Record<string, string>>(() => {
    const sep = stems && Object.values(stems.separations).find((s) => s.stems.vocals);
    const out: Record<string, string> = {};
    if (sep?.stems.vocals && sep.stems.instrumental) {
      out.vocals = fileUrl(song.id, sep.stems.vocals);
      out.instrumental = fileUrl(song.id, sep.stems.instrumental);
    } else out.mix = song.audio_url;
    return out;
  }, [stems, song.id, song.audio_url]);

  if (!meta) return <p>Loading…</p>;
  const data = notation.data;

  const start = async (scaleKey = scale) => {
    setError(null);
    try {
      if (scaleKey === "custom") await post("/api/swara/parse", { text: custom });
      const j = await post<Job>(`/api/songs/${song.id}/swaras`, {
        scale: scaleKey, custom: scaleKey === "custom" ? custom : null, mode, model: quick ? "tiny" : null,
      });
      setJobId(j.id);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    }
  };
  const applySuggestion = (key: string) => {
    setScale(key);
    void start(key);
  };

  const saveNotes = async (notes: SwaraNote[]) => {
    if (!run) return;
    const body = notes.map(({ start, end, semitone, cents_mean, short, ornament, stable_end }) => ({ start, end, semitone, cents_mean, short, ornament, stable_end }));
    try {
      await put(`/api/songs/${song.id}/swaras/${run}/notes`, { notes: body });
      await qc.invalidateQueries({ queryKey: ["swaras", song.id, run] });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    }
  };
  const resetNotes = async () => {
    if (!run || !confirm("Undo all your corrections and go back to the automatic swaras?")) return;
    await del(`/api/songs/${song.id}/swaras/${run}/notes`);
    setSelected(null);
    await qc.invalidateQueries({ queryKey: ["swaras", song.id, run] });
  };
  const pick = (i: number) => {
    setSelected(i);
    if (data) setSeek({ t: data.notes[i].start, n: Date.now() });
  };
  const chooseTradition = (t: Tradition) => {
    setTradition(t);
    setTala(t === "hindustani" ? "teentaal" : "adi");
    if (t === "hindustani" && !["latin", "devanagari"].includes(script)) setScript("devanagari");
  };
  const busy = !!job && ["queued", "running"].includes(job.status);
  const separated = !!stems && Object.values(stems.separations).some((s) => s.stems.vocals);
  const exportUrl = (fmt: string) => `/api/songs/${song.id}/swaras/${run}/export.${fmt}?${q}`;

  return (
    <div className="space-y-4">
      <SongSaCard song={song} convention={convention} setConvention={setConvention} />

      <Card className="space-y-4">
        <h2 className="text-xl font-semibold">Write the swaras</h2>
        {!separated && <p className="text-sm text-amber-800">Tip: separate the voice first (Stems tab). Swaras are much better from the voice alone.</p>}
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Music style">
            <select className={selectCls} value={tradition} onChange={(e) => chooseTradition(e.target.value as Tradition)}>
              <option value="carnatic">Carnatic</option>
              <option value="hindustani">Hindustani</option>
            </select>
          </Field>
          <Field label="Raga / scale" hint="If you know the raga, choose it: the swaras will only use its notes.">
            <select className={selectCls} value={scale} onChange={(e) => setScale(e.target.value)} aria-label="Raga or scale">
              <option value="all">I don't know (use all 12 notes)</option>
              <optgroup label="Melakarta ragas">
                {meta.melakartas.map((s) => <option key={s.key} value={s.key}>{scaleLabel(s)}</option>)}
              </optgroup>
              <optgroup label="Thaats">
                {meta.thaats.map((s) => <option key={s.key} value={s.key}>{s.name}</option>)}
              </optgroup>
              <optgroup label="Popular ragas">
                {meta.ragas.map((s) => <option key={s.key} value={s.key}>{s.name}</option>)}
              </optgroup>
              <option value="custom">My own raga (type the swaras)…</option>
            </select>
          </Field>
        </div>
        {scale === "custom" && (
          <Field label="Arohanam / Avarohanam" hint="Example: S R2 G3 P D2 S' / S' N3 D2 P M1 G3 R2 S   (Hindustani: S R g M' P d N S')">
            <input className={selectCls} value={custom} onChange={(e) => setCustom(e.target.value)} placeholder="S R2 G3 P D2 S' / S' D2 P G3 R2 S" />
          </Field>
        )}
        <details>
          <summary className="cursor-pointer text-brand-600">More options</summary>
          <div className="mt-2 space-y-2">
            <Field label="Detail">
              <select className={selectCls} value={mode} onChange={(e) => setMode(e.target.value as "simple" | "detailed")}>
                <option value="simple">Simple: main swaras only</option>
                <option value="detailed">Detailed: also very short touches</option>
              </select>
            </Field>
            {sys?.device === "cpu" && (
              <label className="flex min-h-12 items-center gap-3">
                <input type="checkbox" className="h-6 w-6" checked={quick} onChange={(e) => setQuick(e.target.checked)} />
                Quick draft (much faster on this computer, a little less accurate)
              </label>
            )}
          </div>
        </details>
        <Button className="w-full text-lg" onClick={() => start()} disabled={busy}>🪕 Write the swaras</Button>
        {error && <ErrorBox message={error} />}
        <JobStatus job={job} onRetry={() => start()} />
      </Card>

      {data && (
        <>
          <Card className="space-y-3">
            <DraftBadge />
            <p>
              Sa = <b>{data.sa.western}</b> ({data.sa.kattai} kattai · {data.sa.hindustani}) ·{" "}
              {data.scale.kind === "chromatic" ? "all 12 notes" : <b>{data.scale.name}</b>} · {data.notes.length} swaras
              {data.edited && <span className="ml-2 rounded bg-green-100 px-2 text-sm text-green-800">with your corrections</span>}
            </p>
            {data.suggestions.length > 0 && (
              <div>
                <p className="font-medium">Which raga could this be? These are only suggestions from the notes we heard — please check by ear:</p>
                <ol className="mt-1 space-y-1">
                  {data.suggestions.map((s, i) => (
                    <li key={s.keys.join()} className="flex flex-wrap items-center gap-2">
                      <span className="text-slate-500">{i + 1}.</span>
                      <span>{s.names.join(" · ")}</span>
                      <span className="text-sm text-slate-500">({Math.round(s.score * 100)}% fit)</span>
                      {!s.keys.includes(data.scale.key) && (
                        <Button variant="ghost" className="min-h-10 py-1 text-sm" disabled={busy} onClick={() => applySuggestion(s.keys[0])}>Use these swaras</Button>
                      )}
                    </li>
                  ))}
                </ol>
              </div>
            )}
          </Card>

          <Card className="space-y-3">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <Field label="Script">
                <select className={selectCls} value={script} onChange={(e) => setScript(e.target.value)} aria-label="Script">
                  {meta.scripts.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
                </select>
              </Field>
              <Field label="Tala">
                <select className={selectCls} value={tala} onChange={(e) => { setTala(e.target.value); setSamShift(0); }} aria-label="Tala">
                  {meta.talas.filter((t) => t.tradition === tradition || t.tradition === "none").map((t) => <option key={t.key} value={t.key}>{t.name}</option>)}
                </select>
              </Field>
              <Field label="Slots per beat">
                <select className={selectCls} value={subdiv} onChange={(e) => setSubdiv(Number(e.target.value))}>
                  {[1, 2, 4].map((n) => <option key={n} value={n}>{n}</option>)}
                </select>
              </Field>
              <Field label="First beat (sam)">
                <div className="flex gap-1">
                  <Button variant="secondary" className="px-3" onClick={() => setSamShift(samShift - 1)} aria-label="Move the first beat earlier">◀</Button>
                  <Button variant="secondary" className="px-3" onClick={() => setSamShift(samShift + 1)} aria-label="Move the first beat later">▶</Button>
                </div>
              </Field>
            </div>
            {tradition === "carnatic" && (
              <label className="flex min-h-12 items-center gap-3">
                <input type="checkbox" className="h-6 w-6" checked={numbers} onChange={(e) => setNumbers(e.target.checked)} />
                Show swarasthana numbers (R1, G3…)
              </label>
            )}
            {peaks && <Mixer peaks={peaks} urls={urls} onTime={setTime} seekTo={seek} />}
            {contour.data && (
              <PitchContour contour={contour.data} notes={data.notes} grid={data.grid} time={time} selected={selected}
                onSeek={(t) => setSeek({ t, n: Date.now() })} />
            )}
          </Card>

          {selected !== null && data.notes[selected] && (
            <NoteEditor data={data} index={selected} onClose={() => setSelected(null)} onSave={saveNotes} />
          )}

          <Card className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-xl font-semibold">Notation</h2>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" className="h-5 w-5" checked={follow} onChange={(e) => setFollow(e.target.checked)} />
                Follow the music
              </label>
            </div>
            <p className="text-sm text-slate-500">
              Tap a swara to hear it and correct it. {data.prolong} = hold · _ = rest · ~ = gamaka/meend · | anga · || end of cycle
              {tradition === "hindustani" && " · underline = komal · ' = tivra"}
            </p>
            <SwaraNotation data={data} time={time} follow={follow} selected={selected} onPick={pick} />
            <div className="flex flex-wrap gap-2 pt-2">
              {[["pdf", "PDF"], ["txt", "Text"], ["musicxml", "MusicXML"], ["mid", "MIDI"]].map(([f, l]) => (
                <a key={f} href={exportUrl(f)} download><Button variant="secondary">⬇️ {l}</Button></a>
              ))}
              {data.edited && <Button variant="ghost" onClick={resetNotes}>↩️ Undo all my corrections</Button>}
            </div>
          </Card>
        </>
      )}
    </div>
  );
}

/** Correct one swara: choose another swara of the scale, change octave, mark/unmark gamaka, delete. */
function NoteEditor({ data, index, onClose, onSave }: { data: Notation; index: number; onClose: () => void; onSave: (n: SwaraNote[]) => Promise<void> }) {
  const n = data.notes[index];
  const octave = Math.floor(n.semitone / 12);
  const pc = ((n.semitone % 12) + 12) % 12;
  const change = (patch: Partial<SwaraNote>) => onSave(data.notes.map((m, i) => (i === index ? { ...m, ...patch } : m)));
  const remove = () => onSave(data.notes.filter((_, i) => i !== index)).then(onClose);
  return (
    <Card className="sticky bottom-2 z-10 space-y-3 border-2 border-saffron-500">
      <div className="flex items-center justify-between">
        <p className="text-lg">
          Correct this swara: <span className="text-3xl"><SwaraGlyph note={n} /></span>
        </p>
        <Button variant="ghost" onClick={onClose} aria-label="Close">✕</Button>
      </div>
      <div className="flex flex-wrap gap-2">
        {data.grid.map((g) => (
          <Button key={g.pc} variant={g.pc === pc ? "primary" : "secondary"} className="min-w-14 px-3 text-xl"
            onClick={() => change({ semitone: g.pc + 12 * octave })}>
            <SwaraGlyph note={{ letter: g.letter, variant: g.variant, swara: { ...g.swara, octave: 0 } }} />
          </Button>
        ))}
      </div>
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" onClick={() => change({ semitone: n.semitone - 12 })} disabled={octave <= -2}>⬇️ Lower octave</Button>
        <Button variant="secondary" onClick={() => change({ semitone: n.semitone + 12 })} disabled={octave >= 2}>⬆️ Higher octave</Button>
        <Button variant="secondary" onClick={() => change({ ornament: n.ornament ? null : "gamaka" })}>{n.ornament ? "Remove ~" : "Mark gamaka ~"}</Button>
        <Button variant="danger" onClick={remove}>🗑️ Delete</Button>
      </div>
    </Card>
  );
}
