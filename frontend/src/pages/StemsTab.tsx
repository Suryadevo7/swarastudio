import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { JobStatus } from "../components/JobStatus";
import { Mixer } from "../components/Mixer";
import { Button, Card } from "../components/ui";
import { fileUrl, get, post, type Job, type Song } from "../lib/api";
import { useJob } from "../lib/useJob";

export interface StemsInfo {
  separations: Record<string, { model: string; stems: Record<string, string> }>;
  estimates: Record<string, number>;
  device: string;
}

const MODE_LABEL: Record<string, string> = {
  "2stem": "Voice + Music (best quality)",
  "2stem_fast": "Voice + Music (fast)",
  "4stem": "Voice, Drums, Bass, Other",
};

const minutes = (s: number) => (s < 90 ? `about ${Math.max(1, Math.round(s / 60))} minute` : `about ${Math.round(s / 60)} minutes`);

export function useStems(songId: string) {
  return useQuery({ queryKey: ["stems", songId], queryFn: () => get<StemsInfo>(`/api/songs/${songId}/stems`) });
}

/** Start (or watch) a separation job; shared with the karaoke wizard. */
export function SeparateButtons({ song, info, onDone }: { song: Song; info: StemsInfo; onDone?: () => void }) {
  const qc = useQueryClient();
  const [jobId, setJobId] = useState<string | null>(null);
  const job = useJob(jobId);
  useEffect(() => {
    if (job?.status === "done") {
      qc.invalidateQueries({ queryKey: ["stems", song.id] });
      onDone?.();
    }
  }, [job?.status, qc, song.id, onDone]);
  useEffect(() => {
    // pick up a separation already running for this song (e.g. after a page reload)
    get<Job[]>(`/api/jobs?song_id=${song.id}&active=true`).then((jobs) => {
      const j = jobs.find((x) => x.kind === "separate");
      if (j) setJobId(j.id);
    });
  }, [song.id]);
  const start = async (mode: string) => setJobId((await post<Job>(`/api/songs/${song.id}/separate`, { mode })).id);
  const busy = job && (job.status === "queued" || job.status === "running");
  return (
    <div className="space-y-3">
      {!busy &&
        (["2stem", "2stem_fast", "4stem"] as const)
          .filter((m) => !info.separations[m])
          .map((m) => (
            <Button key={m} variant={m === "2stem" ? "primary" : "secondary"} className="w-full text-left" onClick={() => start(m)}>
              {MODE_LABEL[m]}
              <span className="block text-sm font-normal opacity-80">Takes {minutes(info.estimates[m])}</span>
            </Button>
          ))}
      {busy && info.device === "cpu" && (
        <p className="text-sm text-slate-600">This computer has no graphics card, so it takes a while. You can leave this page; it keeps working.</p>
      )}
      <JobStatus job={job} onRetry={() => job && start(String(job.params.mode))} />
    </div>
  );
}

export default function StemsTab({ song }: { song: Song }) {
  const { data: info } = useStems(song.id);
  const { data: peaks } = useQuery({ queryKey: ["peaks", song.id], queryFn: () => get<number[]>(song.peaks_url) });
  const modes = Object.keys(info?.separations ?? {});
  const [mode, setMode] = useState<string | null>(null);
  const active = mode && info?.separations[mode] ? mode : modes[0];

  if (!info || !peaks) return <p>Loading…</p>;
  const sep = active ? info.separations[active] : null;
  return (
    <div className="space-y-4">
      {sep ? (
        <Card className="space-y-3">
          {modes.length > 1 && (
            <div className="flex flex-wrap gap-2">
              {modes.map((m) => (
                <Button key={m} variant={m === active ? "primary" : "secondary"} className="!min-h-10 text-sm" onClick={() => setMode(m)}>
                  {MODE_LABEL[m]}
                </Button>
              ))}
            </div>
          )}
          <Mixer
            peaks={peaks}
            urls={Object.fromEntries(
              Object.entries(sep.stems)
                .filter(([k]) => !(active === "4stem" && k === "instrumental"))
                .map(([k, v]) => [k, fileUrl(song.id, v)]),
            )}
            downloads={Object.fromEntries(Object.entries(sep.stems).map(([k, v]) => [k, fileUrl(song.id, v, true)]))}
          />
        </Card>
      ) : (
        <Card>
          <h2 className="mb-1 text-xl font-semibold">Separate the voice from the music</h2>
          <p className="mb-3 text-slate-600">Choose one. You can do the others later.</p>
        </Card>
      )}
      <Card>
        {sep && <h3 className="mb-2 font-semibold">More options</h3>}
        <SeparateButtons song={song} info={info} />
        {sep && modes.length === 3 && <p className="text-slate-500">All separations are done.</p>}
      </Card>
    </div>
  );
}
