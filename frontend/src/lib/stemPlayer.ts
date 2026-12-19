/**
 * Sample-accurate multi-stem player on the Web Audio API.
 * All stems are decoded into AudioBuffers and started at the same context time, so they never drift.
 * Supports per-stem gain, mute/solo, seek and an A–B loop.
 */

export interface StemState {
  gain: number; // 0..1.5
  muted: boolean;
  solo: boolean;
}

const isPhone = typeof navigator !== "undefined" && /Android|iPhone|iPad|Mobile/i.test(navigator.userAgent);

export class StemPlayer {
  readonly ctx: AudioContext;
  private buffers = new Map<string, AudioBuffer>();
  private gains = new Map<string, GainNode>();
  private sources = new Map<string, AudioBufferSourceNode>();
  private state = new Map<string, StemState>();
  private startCtxTime = 0;
  private startOffset = 0;
  private loop: [number, number] | null = null;
  playing = false;
  duration = 0;
  onEnded?: () => void;

  constructor() {
    // A lower sample rate on phones halves memory use for long songs.
    const Ctx = window.AudioContext ?? (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    this.ctx = new Ctx(isPhone ? { sampleRate: 24000 } : undefined);
  }

  /** Download and decode stems; onProgress gets 0..100. */
  async load(urls: Record<string, string>, onProgress?: (pct: number) => void): Promise<void> {
    const names = Object.keys(urls);
    let done = 0;
    await Promise.all(
      names.map(async (name) => {
        const res = await fetch(urls[name]);
        if (!res.ok) throw new Error(`Could not load ${name}`);
        const buf = await this.ctx.decodeAudioData(await res.arrayBuffer());
        this.buffers.set(name, buf);
        const g = this.ctx.createGain();
        g.connect(this.ctx.destination);
        this.gains.set(name, g);
        if (!this.state.has(name)) this.state.set(name, { gain: 1, muted: false, solo: false });
        done += 1;
        onProgress?.((100 * done) / names.length);
      }),
    );
    this.duration = Math.max(...[...this.buffers.values()].map((b) => b.duration));
    this.applyGains();
  }

  stems(): string[] {
    return [...this.buffers.keys()];
  }

  getState(name: string): StemState {
    return this.state.get(name) ?? { gain: 1, muted: false, solo: false };
  }

  setState(name: string, patch: Partial<StemState>): void {
    this.state.set(name, { ...this.getState(name), ...patch });
    this.applyGains();
  }

  private applyGains(): void {
    const anySolo = [...this.state.values()].some((s) => s.solo);
    for (const [name, g] of this.gains) {
      const s = this.getState(name);
      const audible = !s.muted && (!anySolo || s.solo);
      g.gain.setTargetAtTime(audible ? s.gain : 0, this.ctx.currentTime, 0.015);
    }
  }

  get currentTime(): number {
    if (!this.playing) return this.startOffset;
    const t = this.startOffset + (this.ctx.currentTime - this.startCtxTime);
    if (this.loop) {
      const [a, b] = this.loop;
      if (t >= b) return a + ((t - a) % (b - a));
    }
    return Math.min(t, this.duration);
  }

  async play(): Promise<void> {
    if (this.playing) return;
    if (this.ctx.state === "suspended") await this.ctx.resume();
    let offset = this.startOffset >= this.duration - 0.01 ? 0 : this.startOffset;
    if (this.loop && (offset < this.loop[0] || offset >= this.loop[1])) offset = this.loop[0];
    const when = this.ctx.currentTime + 0.05;
    for (const [name, buf] of this.buffers) {
      const src = this.ctx.createBufferSource();
      src.buffer = buf;
      if (this.loop) {
        src.loop = true;
        src.loopStart = this.loop[0];
        src.loopEnd = this.loop[1];
      }
      src.connect(this.gains.get(name)!);
      src.start(when, offset);
      this.sources.set(name, src);
    }
    const first = this.sources.values().next().value;
    if (first) {
      first.onended = () => {
        if (this.playing && !this.loop) {
          this.stopSources();
          this.playing = false;
          this.startOffset = 0;
          this.onEnded?.();
        }
      };
    }
    this.startCtxTime = when;
    this.startOffset = offset;
    this.playing = true;
  }

  pause(): void {
    if (!this.playing) return;
    this.startOffset = this.currentTime;
    this.playing = false;
    this.stopSources();
  }

  seek(t: number): void {
    const wasPlaying = this.playing;
    if (wasPlaying) this.pause();
    this.startOffset = Math.max(0, Math.min(t, this.duration));
    if (wasPlaying) void this.play();
  }

  setLoop(loop: [number, number] | null): void {
    const wasPlaying = this.playing;
    const t = this.currentTime;
    if (wasPlaying) this.pause();
    this.loop = loop && loop[1] - loop[0] > 0.2 ? loop : null;
    this.startOffset = t;
    if (wasPlaying) void this.play();
  }

  getLoop(): [number, number] | null {
    return this.loop;
  }

  private stopSources(): void {
    for (const s of this.sources.values()) {
      s.onended = null;
      try {
        s.stop();
      } catch {
        /* already stopped */
      }
      s.disconnect();
    }
    this.sources.clear();
  }

  destroy(): void {
    this.stopSources();
    void this.ctx.close();
  }
}
