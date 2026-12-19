import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { Card } from "../components/ui";
import { get, type SystemInfo } from "../lib/api";

export default function Settings() {
  const { data: sys } = useQuery({ queryKey: ["system"], queryFn: () => get<SystemInfo>("/api/system") });
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold text-brand-700">Settings</h1>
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
