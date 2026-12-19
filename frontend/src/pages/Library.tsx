import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type DragEvent } from "react";
import { Link } from "react-router";
import { PeaksWaveform } from "../components/Waveform";
import { Button, Card, ErrorBox, ProgressBar } from "../components/ui";
import { ApiError, del, formatTime, get, uploadSong, type Song } from "../lib/api";

const ACCEPT = ".mp3,.wav,.m4a,.flac,.ogg,audio/*";

function SongCard({ song }: { song: Song }) {
  const qc = useQueryClient();
  const { data: peaks } = useQuery({ queryKey: ["peaks", song.id], queryFn: () => get<number[]>(song.peaks_url) });
  const remove = useMutation({
    mutationFn: () => del(`/api/songs/${song.id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["songs"] }),
  });
  return (
    <Card className="flex flex-col gap-2">
      <div className="flex items-start gap-3">
        <Link to={`/song/${song.id}`} className="min-w-0 flex-1">
          <h3 className="truncate text-lg font-semibold text-brand-700">{song.title}</h3>
          <p className="text-sm text-slate-500">{formatTime(song.duration)}</p>
        </Link>
        <Button
          variant="danger"
          className="!px-3"
          aria-label={`Delete ${song.title}`}
          onClick={() => window.confirm(`Delete “${song.title}” and everything made from it?`) && remove.mutate()}
        >
          🗑
        </Button>
      </div>
      <Link to={`/song/${song.id}`} aria-label={`Open ${song.title}`}>
        {peaks && <PeaksWaveform peaks={peaks} duration={song.duration} />}
      </Link>
      <Link to={`/song/${song.id}`}>
        <Button className="w-full">Open</Button>
      </Link>
    </Card>
  );
}

export default function Library() {
  const qc = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  const [uploads, setUploads] = useState<{ name: string; pct: number }[]>([]);
  const [error, setError] = useState<string | null>(null);
  const { data: songs, isLoading, error: listError } = useQuery({
    queryKey: ["songs"],
    queryFn: () => get<Song[]>("/api/songs"),
  });

  async function handleFiles(files: FileList | File[]) {
    setError(null);
    for (const file of Array.from(files)) {
      setUploads((u) => [...u, { name: file.name, pct: 0 }]);
      try {
        await uploadSong(file, (pct) =>
          setUploads((u) => u.map((x) => (x.name === file.name ? { ...x, pct } : x))),
        );
      } catch (e) {
        setError(e instanceof ApiError ? e.message : String(e));
      } finally {
        setUploads((u) => u.filter((x) => x.name !== file.name));
        qc.invalidateQueries({ queryKey: ["songs"] });
      }
    }
  }

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDrag(false);
    handleFiles(e.dataTransfer.files);
  };

  return (
    <div className="space-y-4">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={onDrop}
        className={`rounded-2xl border-4 border-dashed p-6 text-center transition-colors ${drag ? "border-saffron-500 bg-saffron-400/10" : "border-brand-500/40 bg-white"}`}
      >
        <p className="mb-3 text-lg">Add a song from this phone or computer</p>
        <Button onClick={() => input.current?.click()} className="w-full sm:w-auto">
          ➕ Choose a song
        </Button>
        <p className="mt-2 text-sm text-slate-500">MP3, WAV, M4A, FLAC or OGG. You can also drag files here.</p>
        <input
          ref={input}
          type="file"
          accept={ACCEPT}
          multiple
          hidden
          data-testid="file-input"
          onChange={(e) => e.target.files && handleFiles(e.target.files)}
        />
      </div>
      {uploads.map((u) => (
        <Card key={u.name}>
          <p className="mb-2 truncate">{u.name}</p>
          <ProgressBar value={u.pct} label={u.pct >= 100 ? "Preparing the song…" : "Uploading"} />
        </Card>
      ))}
      {error && <ErrorBox message={error} />}
      {listError && <ErrorBox message={(listError as Error).message} />}
      {isLoading && <p>Loading your songs…</p>}
      {songs && songs.length === 0 && <p className="text-center text-slate-500">No songs yet. Add one above.</p>}
      <div className="grid gap-4 sm:grid-cols-2">
        {songs?.map((s) => <SongCard key={s.id} song={s} />)}
      </div>
    </div>
  );
}
