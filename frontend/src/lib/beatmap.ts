/** Map audio seconds ↔ score quarter-note offsets using the beat map from the backend. */
export type BeatMap = [number, number][]; // [quarterOffset, seconds]

function interp(x: number, xs: number[], ys: number[]): number {
  const n = xs.length;
  if (n === 0) return 0;
  if (n === 1) return ys[0];
  let i = 1;
  if (x <= xs[0]) i = 1;
  else if (x >= xs[n - 1]) i = n - 1;
  else while (xs[i] < x) i++;
  const [x0, x1, y0, y1] = [xs[i - 1], xs[i], ys[i - 1], ys[i]];
  return x1 === x0 ? y0 : y0 + ((x - x0) * (y1 - y0)) / (x1 - x0);
}

export const secondsToQuarters = (t: number, map: BeatMap) => interp(t, map.map((m) => m[1]), map.map((m) => m[0]));
export const quartersToSeconds = (q: number, map: BeatMap) => interp(q, map.map((m) => m[0]), map.map((m) => m[1]));

/** Index of the last entry in sorted `times` that is ≤ t (−1 if none). */
export function lastIndexAtOrBefore(times: number[], t: number): number {
  let lo = 0;
  let hi = times.length - 1;
  let ans = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (times[mid] <= t + 1e-6) {
      ans = mid;
      lo = mid + 1;
    } else hi = mid - 1;
  }
  return ans;
}
