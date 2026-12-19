import { useQuery } from "@tanstack/react-query";
import { lazy, Suspense } from "react";
import { NavLink, Route, Routes, useParams } from "react-router";
import { ErrorBox } from "../components/ui";
import { formatTime, get, type Song } from "../lib/api";
import KaraokeTab from "./KaraokeTab";
import KeyTab from "./KeyTab";
import StemsTab from "./StemsTab";

const SheetTab = lazy(() => import("./SheetTab"));
const SwarasTab = lazy(() => import("./SwarasTab"));

const TABS = [
  { path: "", label: "🎚 Stems" },
  { path: "key", label: "🎼 Key & Shruti" },
  { path: "karaoke", label: "🎤 Karaoke" },
  { path: "sheet", label: "📄 Sheet music" },
  { path: "swaras", label: "🕉 Swaras" },
];

export default function SongPage() {
  const { id = "" } = useParams();
  const { data: song, error } = useQuery({ queryKey: ["song", id], queryFn: () => get<Song>(`/api/songs/${id}`) });
  if (error) return <ErrorBox message={(error as Error).message} />;
  if (!song) return <p>Loading…</p>;
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold text-brand-700">{song.title}</h1>
        <p className="text-slate-500">{formatTime(song.duration)}</p>
      </div>
      <nav className="flex flex-wrap gap-2" aria-label="Song tools">
        {TABS.map((t) => (
          <NavLink
            key={t.path}
            end
            to={`/song/${id}/${t.path}`}
            className={({ isActive }) =>
              `min-h-12 rounded-xl px-3 py-3 font-semibold sm:px-4 ${isActive ? "bg-brand-600 text-white" : "bg-white text-brand-700"}`
            }
          >
            {t.label}
          </NavLink>
        ))}
      </nav>
      <Routes>
        <Route index element={<StemsTab song={song} />} />
        <Route path="key" element={<KeyTab song={song} />} />
        <Route path="karaoke" element={<KaraokeTab song={song} />} />
        <Route path="sheet" element={<Suspense fallback={<p>Loading…</p>}><SheetTab song={song} /></Suspense>} />
        <Route path="swaras" element={<Suspense fallback={<p>Loading…</p>}><SwarasTab song={song} /></Suspense>} />
        <Route path="*" element={<p>Coming soon.</p>} />
      </Routes>
    </div>
  );
}
