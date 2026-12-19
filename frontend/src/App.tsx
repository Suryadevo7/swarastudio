import { useQuery } from "@tanstack/react-query";
import { Link, Route, Routes } from "react-router";
import { get, type SystemInfo } from "./lib/api";
import Library from "./pages/Library";
import Models from "./pages/Models";
import SongPage from "./pages/SongPage";
import Settings from "./pages/Settings";

export default function App() {
  const { data: sys } = useQuery({ queryKey: ["system"], queryFn: () => get<SystemInfo>("/api/system") });
  return (
    <div className="mx-auto min-h-screen max-w-5xl pb-16">
      <header className="sticky top-0 z-20 flex items-center gap-3 bg-brand-700 px-4 py-3 text-white shadow">
        <Link to="/" className="text-xl font-bold tracking-tight">
          🎵 SwaraStudio
        </Link>
        <nav className="ml-auto flex gap-1 text-sm">
          <Link className="rounded-lg px-3 py-2 hover:bg-white/10" to="/">
            My songs
          </Link>
          <Link className="rounded-lg px-3 py-2 hover:bg-white/10" to="/settings">
            Settings
          </Link>
        </nav>
      </header>
      {sys && !sys.models_ready && (
        <Link to="/models" className="block bg-saffron-400 px-4 py-3 text-center font-semibold text-brand-700">
          First time here? Tap to download the sound models (one time only) →
        </Link>
      )}
      {sys?.fake_models && (
        <p className="bg-amber-200 px-4 py-1 text-center text-sm">Test mode: models are simulated (SWARA_FAKE_MODELS=1)</p>
      )}
      <main className="px-3 py-4 sm:px-6">
        <Routes>
          <Route path="/" element={<Library />} />
          <Route path="/models" element={<Models />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/song/:id/*" element={<SongPage />} />
        </Routes>
      </main>
    </div>
  );
}
