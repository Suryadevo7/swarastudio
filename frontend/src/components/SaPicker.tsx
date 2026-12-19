import { useState } from "react";
import { type Convention, saLabel } from "../lib/shruti";
import { Button } from "./ui";

interface Props {
  pc: number | null;
  cents: number;
  onChange: (pc: number, cents: number) => void;
  convention: Convention;
  onConvention: (c: Convention) => void;
}

/** Choose a Sa: 12 big buttons in kattai / Hindustani / Western names, plus ±50 cent fine tuning. */
export function SaPicker({ pc, cents, onChange, convention, onConvention }: Props) {
  const [fine, setFine] = useState(cents !== 0);
  return (
    <div className="space-y-3">
      <div className="flex gap-1 rounded-xl bg-brand-100 p-1 text-sm" role="tablist">
        {(["kattai", "hindustani", "western"] as const).map((c) => (
          <button
            key={c}
            role="tab"
            aria-selected={convention === c}
            className={`min-h-10 flex-1 rounded-lg font-semibold ${convention === c ? "bg-white text-brand-700 shadow" : "text-brand-600"}`}
            onClick={() => onConvention(c)}
          >
            {c === "kattai" ? "Kattai" : c === "hindustani" ? "White/Black" : "C D E…"}
          </button>
        ))}
      </div>
      <div className="grid grid-cols-4 gap-2 sm:grid-cols-6">
        {Array.from({ length: 12 }, (_, i) => (
          <button
            key={i}
            aria-pressed={pc === i}
            onClick={() => onChange(i, cents)}
            className={`min-h-12 rounded-xl border-2 px-1 text-sm font-semibold ${
              pc === i ? "border-brand-600 bg-brand-600 text-white" : [1, 3, 6, 8, 10].includes(i) ? "border-slate-300 bg-slate-800 text-white" : "border-brand-100 bg-white"
            }`}
          >
            {saLabel(i, convention).replace(" kattai", "")}
          </button>
        ))}
      </div>
      {fine ? (
        <label className="block">
          <span className="text-sm">Fine tune: {cents > 0 ? "+" : ""}{cents} cents</span>
          <input type="range" min={-50} max={50} value={cents} className="w-full" aria-label="Fine tune cents"
            onChange={(e) => pc !== null && onChange(pc, Number(e.target.value))} />
        </label>
      ) : (
        <Button variant="ghost" className="text-sm" onClick={() => setFine(true)}>Fine tune (cents)…</Button>
      )}
    </div>
  );
}
