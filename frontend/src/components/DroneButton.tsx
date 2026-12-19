import { useEffect, useRef, useState } from "react";
import { Drone } from "../lib/drone";
import { Button } from "./ui";

/** Play/stop a tanpura-style Sa–Pa drone at `saHz` so the user can check the Sa by ear. */
export function DroneButton({ saHz, label = "Tanpura" }: { saHz: number | null; label?: string }) {
  const drone = useRef(new Drone());
  const [on, setOn] = useState(false);
  const [usePa, setUsePa] = useState(true);
  useEffect(() => {
    if (saHz) drone.current.saHz = saHz;
  }, [saHz]);
  useEffect(() => {
    drone.current.usePa = usePa;
  }, [usePa]);
  useEffect(() => {
    const d = drone.current;
    return () => d.stop();
  }, []);
  if (!saHz) return null;
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Button
        variant={on ? "primary" : "secondary"}
        onClick={() => {
          if (on) drone.current.stop();
          else drone.current.start();
          setOn(!on);
        }}
      >
        {on ? "⏹ Stop" : "🪕 Play"} {label}
      </Button>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={!usePa} onChange={(e) => setUsePa(!e.target.checked)} className="h-5 w-5" />
        Ma instead of Pa
      </label>
    </div>
  );
}
