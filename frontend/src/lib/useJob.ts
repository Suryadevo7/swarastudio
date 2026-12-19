import { useEffect, useState } from "react";
import { get, type Job } from "./api";

/** Follow a job via Server-Sent Events, falling back to polling. Returns the latest job state. */
export function useJob<R = Record<string, unknown>>(jobId: string | null | undefined): Job<R> | null {
  const [job, setJob] = useState<Job<R> | null>(null);
  useEffect(() => {
    setJob(null);
    if (!jobId) return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const poll = async () => {
      if (stopped) return;
      try {
        const j = await get<Job<R>>(`/api/jobs/${jobId}`);
        setJob(j);
        if (j.status === "done" || j.status === "failed") return;
      } catch {
        /* keep trying */
      }
      timer = setTimeout(poll, 1000);
    };
    let es: EventSource | null = null;
    if (typeof EventSource !== "undefined") {
      es = new EventSource(`/api/jobs/${jobId}/events`);
      es.onmessage = (e) => {
        const j = JSON.parse(e.data) as Job<R>;
        if (j && j.id) setJob(j);
      };
      es.addEventListener("end", () => es?.close());
      es.onerror = () => {
        es?.close();
        es = null;
        poll();
      };
    } else {
      poll();
    }
    return () => {
      stopped = true;
      es?.close();
      if (timer) clearTimeout(timer);
    };
  }, [jobId]);
  return job;
}
