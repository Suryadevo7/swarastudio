import type { Job } from "../lib/api";
import { ErrorBox, ProgressBar } from "./ui";

/** Shows progress for a running job, or its friendly error. */
export function JobStatus({ job, onRetry }: { job: Job<unknown> | null; onRetry?: () => void }) {
  if (!job) return null;
  if (job.status === "failed") return <ErrorBox message={job.error_message ?? "Something went wrong."} onRetry={onRetry} />;
  if (job.status === "done") return null;
  return <ProgressBar value={job.progress} label={job.message || (job.status === "queued" ? "Waiting to start…" : "Working…")} />;
}
