import { useEffect, useRef, useState } from "react";
import type { OpenSheetMusicDisplay } from "opensheetmusicdisplay";
import { lastIndexAtOrBefore, secondsToQuarters, type BeatMap } from "../lib/beatmap";

/** Staff notation (OpenSheetMusicDisplay) with a cursor that follows the audio time. */
export function ScoreView({ xmlUrl, beatMap, time }: { xmlUrl: string; beatMap: BeatMap; time: number }) {
  const div = useRef<HTMLDivElement>(null);
  const osmd = useRef<OpenSheetMusicDisplay | null>(null);
  const stamps = useRef<number[]>([]);
  const cur = useRef(0);
  const [error, setError] = useState<string | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setReady(false);
    (async () => {
      try {
        const { OpenSheetMusicDisplay } = await import("opensheetmusicdisplay");
        const xml = await (await fetch(xmlUrl)).text();
        if (cancelled || !div.current) return;
        div.current.innerHTML = "";
        const o = new OpenSheetMusicDisplay(div.current, { autoResize: true, backend: "svg", drawTitle: true, followCursor: true, drawComposer: false, drawSubtitle: false });
        await o.load(xml);
        o.render();
        o.cursor.show();
        const ts: number[] = [];
        o.cursor.reset();
        while (!o.cursor.iterator.EndReached) {
          ts.push(o.cursor.iterator.currentTimeStamp.RealValue * 4);
          o.cursor.next();
        }
        o.cursor.reset();
        stamps.current = ts;
        cur.current = 0;
        osmd.current = o;
        setReady(true);
      } catch (e) {
        setError(`Could not show the score: ${(e as Error).message}`);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [xmlUrl]);

  useEffect(() => {
    const o = osmd.current;
    if (!ready || !o || beatMap.length === 0) return;
    const q = secondsToQuarters(time, beatMap);
    const target = Math.max(0, lastIndexAtOrBefore(stamps.current, q));
    if (target === cur.current) return;
    if (target < cur.current) {
      o.cursor.reset();
      cur.current = 0;
    }
    while (cur.current < target && !o.cursor.iterator.EndReached) {
      o.cursor.next();
      cur.current += 1;
    }
  }, [time, ready, beatMap]);

  if (error) return <p className="text-red-700">{error}</p>;
  return (
    <div className="overflow-x-auto rounded-xl bg-white">
      {!ready && <p className="p-4">Drawing the notes…</p>}
      <div ref={div} data-testid="score" />
    </div>
  );
}
