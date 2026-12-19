import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { JobStatus } from "../components/JobStatus";
import { Button, Card } from "../components/ui";
import { get, post, type Job, type ModelInfo } from "../lib/api";
import { useJob } from "../lib/useJob";

/** First-run screen: download separation models with progress. */
export default function Models() {
  const qc = useQueryClient();
  const { data: models } = useQuery({ queryKey: ["models"], queryFn: () => get<ModelInfo[]>("/api/models") });
  const [jobId, setJobId] = useState<string | null>(null);
  const job = useJob(jobId);

  useEffect(() => {
    if (job?.status === "done") {
      qc.invalidateQueries({ queryKey: ["models"] });
      qc.invalidateQueries({ queryKey: ["system"] });
    }
  }, [job?.status, qc]);

  const start = async (names: string[]) => setJobId((await post<Job>("/api/models/download", { models: names })).id);
  const missing = models?.filter((m) => !m.downloaded) ?? [];
  const busy = job && (job.status === "queued" || job.status === "running");

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold text-brand-700">Sound models</h1>
      <p>
        SwaraStudio needs these files to separate voices from music. They download once and stay on this computer.
      </p>
      <Card className="space-y-3">
        {models?.map((m) => (
          <div key={m.name} className="flex items-center gap-3">
            <span className="text-2xl">{m.downloaded ? "✅" : "⬇️"}</span>
            <div className="flex-1">
              <p className="font-medium">{m.label}</p>
              <p className="text-sm text-slate-500">about {m.size_mb} MB</p>
            </div>
            {!m.downloaded && !busy && (
              <Button variant="secondary" onClick={() => start([m.name])}>
                Download
              </Button>
            )}
          </div>
        ))}
      </Card>
      {missing.length > 0 && !busy && (
        <Button className="w-full" onClick={() => start([])}>
          Download all ({missing.reduce((a, m) => a + m.size_mb, 0)} MB)
        </Button>
      )}
      <JobStatus job={job} onRetry={() => start([])} />
      {models && missing.length === 0 && <p className="text-lg font-semibold text-green-700">All set! 🎉</p>}
    </div>
  );
}
