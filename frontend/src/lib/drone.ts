/**
 * Tanpura-style drone synthesised in the browser: a repeating Pa–Sa'–Sa'–Sa pluck cycle with
 * bright, slowly decaying harmonics (a simple "jawari" buzz from many harmonics).
 */
export class Drone {
  private ctx: AudioContext | null = null;
  private master: GainNode | null = null;
  private timer: ReturnType<typeof setInterval> | null = null;
  private next = 0;
  private step = 0;
  saHz = 146.83;
  usePa = true; // Pa (fifth); some ragas use Ma instead
  volume = 0.5;

  get playing(): boolean {
    return this.timer !== null;
  }

  private pluck(freq: number, when: number, gain: number) {
    const ctx = this.ctx!;
    const g = ctx.createGain();
    g.gain.setValueAtTime(0, when);
    g.gain.linearRampToValueAtTime(gain, when + 0.02);
    g.gain.exponentialRampToValueAtTime(0.0008, when + 4.5);
    g.connect(this.master!);
    for (let h = 1; h <= 12; h++) {
      const o = ctx.createOscillator();
      o.frequency.value = freq * h * (1 + (h > 1 ? 0.0006 * h : 0)); // tiny inharmonicity → shimmer
      const hg = ctx.createGain();
      hg.gain.value = (h === 1 ? 1 : 0.55 / h) * (h % 2 === 0 ? 1.1 : 1);
      o.connect(hg).connect(g);
      o.start(when);
      o.stop(when + 4.6);
    }
  }

  private schedule = () => {
    const ctx = this.ctx!;
    const beat = 1.1;
    while (this.next < ctx.currentTime + 0.5) {
      const sa = this.saHz;
      const first = this.usePa ? sa * 0.75 : sa * (2 ** (5 / 12)) / 2; // lower Pa or lower Ma
      const cycle = [first, sa, sa, sa / 2]; // lower Pa, Sa, Sa, lower Sa
      const f = cycle[this.step % 4];
      this.pluck(f, this.next, this.step % 4 === 3 ? 0.35 : 0.25);
      this.step += 1;
      this.next += this.step % 4 === 0 ? beat * 1.6 : beat;
    }
  };

  start(): void {
    if (this.timer) return;
    const Ctx = window.AudioContext ?? (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    this.ctx = this.ctx ?? new Ctx();
    void this.ctx.resume();
    this.master = this.ctx.createGain();
    this.master.gain.value = this.volume * 0.25;
    this.master.connect(this.ctx.destination);
    this.next = this.ctx.currentTime + 0.05;
    this.step = 0;
    this.schedule();
    this.timer = setInterval(this.schedule, 200);
  }

  setVolume(v: number): void {
    this.volume = v;
    if (this.master && this.ctx) this.master.gain.setTargetAtTime(v * 0.25, this.ctx.currentTime, 0.05);
  }

  stop(): void {
    if (this.timer) clearInterval(this.timer);
    this.timer = null;
    if (this.master && this.ctx) {
      this.master.gain.setTargetAtTime(0, this.ctx.currentTime, 0.1);
      const m = this.master;
      setTimeout(() => m.disconnect(), 600);
    }
    this.master = null;
  }
}
