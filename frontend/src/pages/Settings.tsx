import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { useState } from "react";
import { Card, Field, selectCls } from "../components/ui";
import { get, type SystemInfo } from "../lib/api";

export default function Settings() {
  const { data: sys } = useQuery({ queryKey: ["system"], queryFn: () => get<SystemInfo>("/api/system") });
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold text-brand-700">Settings</h1>
      <Card className="space-y-3">
        <h2 className="text-xl font-semibold">My preferences</h2>
        <Pref k="convention" label="How I name Sa" init="kattai"
          options={[["kattai", "Kattai (1, 1½, 2 …)"], ["hindustani", "White / black keys"], ["western", "Western (C, C#, D …)"]]} />
        <Pref k="swaraTradition" label="Music style for swaras" json init="carnatic"
          options={[["carnatic", "Carnatic"], ["hindustani", "Hindustani"]]} />
        <Pref k="swaraScript" label="Script for swaras" json init="latin"
          options={[["latin", "English letters"], ["devanagari", "देवनागरी"], ["malayalam", "മലയാളം"], ["tamil", "தமிழ்"], ["kannada", "ಕನ್ನಡ"], ["telugu", "తెలుగు"]]} />
        <p className="text-sm text-slate-500">Saved on this phone or computer.</p>
      </Card>
      {sys && (
        <Card className="space-y-2">
          <p>
            Running on: <b>{sys.device === "cpu" ? "CPU (slower)" : sys.device.toUpperCase()}</b>
          </p>
          <p>Open on your phone (same Wi-Fi):</p>
          <ul className="list-inside list-disc font-mono text-brand-700">
            {sys.lan_urls.map((u) => (
              <li key={u}>{u}</li>
            ))}
          </ul>
          <p className="text-sm text-slate-500">
            Tools:{" "}
            {Object.entries(sys.tools)
              .map(([k, v]) => `${k} ${v ? "✓" : "✗"}`)
              .join(" · ")}
          </p>
          <Link className="text-brand-600 underline" to="/models">
            Manage sound models
          </Link>
        </Card>
      )}
    </div>
  );
}

/** A preference stored in this browser (the same keys the song pages use). */
function Pref({ k, label, options, init, json = false }: { k: string; label: string; options: [string, string][]; init: string; json?: boolean }) {
  const read = () => {
    const s = localStorage.getItem(k);
    if (s === null) return init;
    return json ? (JSON.parse(s) as string) : s;
  };
  const [v, setV] = useState(read);
  return (
    <Field label={label}>
      <select className={selectCls} value={v} aria-label={label}
        onChange={(e) => { localStorage.setItem(k, json ? JSON.stringify(e.target.value) : e.target.value); setV(e.target.value); }}>
        {options.map(([val, l]) => <option key={val} value={val}>{l}</option>)}
      </select>
    </Field>
  );
}
