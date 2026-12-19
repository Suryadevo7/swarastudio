# SwaraStudio: Plan

Local-first web app for Indian singers and musicians: stem splitting, key/shruti change,
karaoke, Western sheet music, and Indian swara notation from uploaded audio files.

Status: **plan for review** (no code yet). Versions below were checked on 2026-12-19 against
PyPI/npm and, where marked ✅, installed and smoke-tested on Linux x86_64, CPU only, Python 3.11.18.

---

## 1. Architecture

```
 Browser (phone or laptop, same Wi-Fi)
   React + Vite + TS + Tailwind
   wavesurfer.js · Web Audio mixer · OSMD · uPlot
        │  REST (JSON, file download)  +  SSE /api/jobs/{id}/events
        ▼
 FastAPI (uvicorn, 0.0.0.0:8000)   ──enqueue──▶  Huey consumer (SqliteHuey, 1 GPU worker)
   api/  schemas/  core/                           audio/*, transcription/* pipelines
        │                                              │
        └──── SQLite (SQLModel): songs, jobs, artifacts, swara edits ◀──── progress %, status
              data/ (uploads, outputs, models, db)    content-hash cache on disk
                                                       │
                                     subprocess ──▶ .venvs/basic-pitch (isolated, see §3)
                                     subprocess ──▶ ffmpeg, rubberband, (musescore)
```

- **One Python package** `backend/app`, two processes: the API server and the Huey consumer.
  The API never runs heavy work; anything over ~1 s is a job.
- **Jobs**: a `Job` row (id, kind, song_id, params JSON, status queued/running/done/failed,
  progress 0–100, message, result JSON, error code + friendly text). Huey tasks update the row;
  the API streams it over SSE (with a polling fallback endpoint). Huey's own result store is
  not used for state, so the DB is the single truth and survives restarts.
- **Cache**: every derived file path is a pure function of `(song content sha256, step, params)`:
  `outputs/<song>/stems/<model>/vocals.wav`,
  `outputs/<song>/shifted/<stem>/<semitones>_<cents>_<tempo>.wav`,
  `outputs/<song>/f0/<stem>/<model>_<hop>.npz`, `outputs/<song>/transcribe/<stem>/<paramhash>.json` …
  A job first checks the target path; if present it completes instantly. Writes go to a temp
  file and are renamed atomically, so a crashed job never leaves a half file in the cache.
- **Audio in**: ffmpeg decodes mp3/wav/m4a/flac/ogg → `source.wav` 44.1 kHz stereo float32.
  Uploads are deduplicated by sha256 of the original bytes.
- **Device**: `core/config.py` picks `cuda` → `mps` → `cpu` once (override via `SWARA_DEVICE`);
  the UI shows which one is in use and warns about CPU speed before long jobs.
- **Serving**: in dev, Vite (5173, `host: true`) proxies `/api` to 8000. `make serve` builds
  the frontend and FastAPI serves it as static files, so the phone only needs
  `http://<laptop-ip>:8000`. Startup prints the LAN URL (and a QR code in the terminal).

### Backend modules (pure functions where possible)
| Module | Responsibility |
|---|---|
| `audio/io.py` | ffmpeg probe/decode/encode (wav, mp3 320k, m4a/aac), soundfile read/write, loudness (pyloudnorm) |
| `audio/separation.py` | audio-separator wrapper, model registry (2-stem / 4-stem / fast), progress callback |
| `audio/pitch_shift.py` | Rubber Band CLI via pyrubberband (R3 `--fine`, `--formant` for vocals) → pedalboard → librosa fallback chain |
| `audio/tonic.py` | Essentia TonicIndianArtMusic + histogram fallback + our own confidence score |
| `audio/f0.py` | torchcrepe (full, 10 ms, periodicity voicing) → librosa.pyin fallback |
| `audio/karaoke.py` | mix instrumental + guide vocal, normalize to -14 LUFS, tanpura drone synth |
| `transcription/swara.py` | cents↔swarasthana maths, naming, octave marks, scripts |
| `transcription/ragas.py` | 72 melakartas (generated), 10 thaats, custom ragas, scale ranking |
| `transcription/segmentation.py` | stable-region note segmentation, gamaka/meend flags |
| `transcription/western.py` | melody (crepe→notes) & accompaniment (basic-pitch subprocess), quantize, music21 score |
| `transcription/notation.py` | tala grouping, bar lines, prolongation marks, text output |
| `transcription/render.py` | MusicXML, MIDI, verovio SVG, PDF (fpdf2) |

### Frontend screens
Library (upload, waveform, delete) · Song page with tabs: **Stems** (mixer) · **Key & Shruti**
(shift, drone, tempo) · **Karaoke** (wizard + LRC sync + player) · **Sheet music** (OSMD) ·
**Swaras** (contour, notation, edit) · first-run **Model download** screen · Settings
(notation script, Carnatic/Hindustani style, default Sa).
Plain-language labels ("Remove the singer's voice", "Make it higher/lower"), ≥48 px touch
targets, one primary action per screen.

---

## 2. Verified dependencies

### Main backend venv (`backend/.venv`, Python 3.11, uv)
| Package | Version | Notes |
|---|---|---|
| python | 3.11.x | Spec constraint. Forces older numpy/scipy/librosa lines (their latest need ≥3.12/3.13), all still fine. |
| fastapi | 0.168.3 | ✅ |
| uvicorn[standard] | 0.58.0 | ✅ |
| pydantic | 2.14.4 | ✅ |
| sqlmodel | 0.0.51 | ✅ |
| huey | 3.5.5 | SqliteHuey |
| python-multipart | 0.0.37 | uploads |
| sse-starlette | 4.0.1 | SSE |
| numpy | **2.4.6** | latest for 3.11 (2.5 needs 3.12) ✅ |
| scipy | **1.17.1** | latest for 3.11 ✅ |
| librosa | **0.11.0** | latest for 3.11 (1.1.0 needs 3.13) ✅ |
| soundfile | 0.14.0 | ✅ |
| audio-separator[cpu\|gpu] | 0.49.1 | ✅ model list works; extras chosen by setup per machine |
| onnxruntime | 1.32.0 | ✅ |
| torch / torchvision | **2.14.1 / 0.29.2** | ✅ pinned pair (torchvision lags torch; 2.16 broke real separation). CPU index for the `cpu` extra |
| torchcrepe | 0.0.24 | ✅ 440 Hz tone → 441.4 Hz (tiny model) |
| torchaudio | **excluded** | see §3 |
| ~~pyrubberband~~ | dropped | we call the `rubberband` CLI 3.x directly (pitch+tempo in one pass) |
| pedalboard | 0.9.26 | ✅ proposed fallback, bundles Rubber Band (see §4) |
| essentia | 2.1b6.dev1389 | ✅ cp311 wheels: Linux x86_64, macOS x86_64/arm64. **No Windows, no Linux arm64.** Optional extra. |
| music21 | 10.5.2 | ✅ |
| pretty_midi | 0.2.11.post0 | ✅ |
| verovio | 6.4.1 | ✅ SVG rendering |
| pyloudnorm | 0.2.0 | ✅ |
| fpdf2 + uharfbuzz | 2.9.0 / 0.57.0 | ✅ proposed for PDF (see §4) |
| resvg-py | 0.5.0 | ✅ SVG→PNG for score pages in PDF |
| dev: pytest, pytest-asyncio, httpx, ruff, mypy | latest | |

### Isolated basic-pitch venv (`.venvs/basic-pitch`, Python 3.11)
basic-pitch 0.4.0 (installed `--no-deps`) + onnxruntime 1.32.0, librosa 0.11.0,
mir-eval, pretty-midi, resampy 0.4.3, scikit-learn, scipy, numpy 2.4.6.
✅ Verified: auto-selects bundled `nmp.onnx`, 440 Hz → MIDI 69, no TensorFlow, ~500 MB.

### System tools
| Tool | Version | Linux | macOS | Windows |
|---|---|---|---|---|
| ffmpeg | any 6/7 | apt | brew | winget / WSL2 |
| rubberband CLI | 3.3.0 ✅ | `apt install rubberband-cli` | `brew install rubberband` | binary from breakfastquay.com, else pedalboard fallback |
| MuseScore 4 (optional) | 4.x | detected if on PATH, used for nicer staff PDFs |
| Node | 22 LTS ✅ (22.23) | | | |

### Frontend (npm)
react / react-dom 19.3.1 · vite 8.4.4 · @vitejs/plugin-react 6.3.1 ·
**typescript 6.0.3** (7.x exists but typescript-eslint 8.76 supports only <6.1) ·
tailwindcss + @tailwindcss/vite 4.3.5 · wavesurfer.js 8.1.2 · opensheetmusicdisplay 3.0.0 (BSD-3) ·
uplot 1.6.32 · @tanstack/react-query 5.108.9 · react-router 8.5.5 · eslint 10.17 + typescript-eslint 8.76 ·
vitest 5.1.2 · @playwright/test 1.66.1.

### Models (downloaded by `scripts/download_models.py` into `data/models/`, with progress)
| Purpose | Default | Notes |
|---|---|---|
| 2-stem vocals | `vocals_mel_band_roformer.ckpt` (Kim Mel-Band RoFormer, vocals SDR 12.6, top of `-l --list_filter=vocals`) | Outputs vocals + "other" (= instrumental). Configurable. |
| 2-stem fast | `UVR-MDX-NET-Voc_FT.onnx` (SDR 10.2) | For CPU-only machines: much faster. |
| 4-stem | `htdemucs_ft.yaml` via audio-separator | No separate demucs package needed. |
| f0 | torchcrepe `full` | Weights ship inside the pip package. |
| polyphonic | basic-pitch `nmp.onnx` | Ships inside the pip package. |
| fonts | Noto Sans (Latin, Devanagari, Malayalam, Tamil, Kannada, Telugu) | OFL; for PDFs. |

---

## 3. Spec issues found while verifying (please confirm)

1. **basic-pitch cannot share the main venv.** 0.4.0 declares `tensorflow<2.15.1` for
   Linux/Windows + Python ≥3.11 (TF 2.15 → numpy<2), while audio-separator 0.49 needs numpy≥2.
   uv's cross-platform resolver silently fell back to basic-pitch 0.2.0 (TF-only) or downgraded
   audio-separator to 0.30. Dependency overrides fight the tensorflow-macos marker.
   **Decision:** isolated venv `.venvs/basic-pitch`, installed `--no-deps` with its real runtime
   deps, called via `python -I runner.py in.wav out.json`. This is the path you allowed.
2. **torchaudio is excluded.** PyPI torchaudio stops at 2.11.1 (maintenance mode) and its binary
   fails to load against torch 2.16. torchcrepe only uses it inside `torchcrepe.load.audio()`,
   which we never call (we load with soundfile). **Decision:** `override-dependencies` removes it
   and `audio/f0.py` registers an empty `torchaudio` stub module before `import torchcrepe`.
   Verified working. Alternative if you dislike the stub: pin torch 2.11 + torchaudio 2.11, but
   that breaks audio-separator on Apple Silicon (it needs torch ≥2.13 there).
3. **resampy**: basic-pitch caps it `<0.4.3`, but 0.4.2 imports `pkg_resources`, which current
   setuptools removed. 0.4.3 works with basic-pitch (verified), so the isolated venv uses 0.4.3.
4. **Essentia gives no confidence value.** `TonicIndianArtMusic` returns only a frequency.
   I will compute confidence ourselves: (a) agreement between Essentia and the histogram
   estimator (within 30 cents → high), and (b) Sa+Pa peak salience in the folded vocal
   histogram. Shown as High / Medium / Low plus the number, never as a fact. Verified accuracy on a
   synthetic drone: 147.07 Hz vs 146.83 true (2.8 cents). Film songs without a drone will be
   less reliable; the manual picker is always one tap away.
5. **Essentia platforms**: no Windows or Linux-arm64 wheels. It is an optional extra
   (`essentia; sys_platform != 'win32'`); the app runs the fallback estimator when it is missing
   and says so. Windows users who want it use WSL2.
6. **PDF output**: Verovio produces SVG, not PDF; MuseScore is often absent; and ReportLab does not
   shape Indic scripts correctly. **Decision:** fpdf2 with HarfBuzz text shaping + Noto fonts for
   swara PDFs (verified: Devanagari matras and Malayalam conjuncts render correctly), and Verovio
   SVG → resvg PNG at 300 dpi embedded in fpdf2 for staff PDFs. Uses MuseScore CLI instead when
   it is installed (vector output).
7. **OSMD transposition**: the transpose plugin is not reliably available in open-source OSMD.
   **Decision:** transpose the score server-side with music21 and reload the MusicXML.
8. **CPU separation time**: the RoFormer default can take roughly 10–30 min per 4-min song on a
   4-core CPU. The UI shows an estimate and offers "Fast" (MDX-Net Voc FT) on CPU machines.
   Default stays "Best". (Estimate to be measured in Phase 1 and recorded in CLAUDE.md.)
9. **Python 3.11**: now that basic-pitch is isolated, only it truly needs 3.11. I'll still keep
   the main venv on 3.11 as you specified (Essentia cp311 wheels verified; 3.11 is supported
   until Oct 2027). Option: move the main venv to 3.12 later for numpy 2.5 / librosa 1.x.

Spec items I checked and agree with: the melakarta formula (chakra/position tables give the
right scales for 15/22/29/65, to be asserted in tests), the thaat list, the kattai and
white/black tables, the tala structures, and the swarasthana table.

## 4. Proposal (better library available, needs your OK)

- **pedalboard (Spotify, GPLv3) as the second-tier pitch/tempo engine**, before librosa.
  It bundles the Rubber Band library (R3 engine with `high_quality=True`) in wheels for
  Linux/macOS/Windows, so Windows users get Rubber Band quality with no CLI install.
  Verified: +2 st on 440 Hz gives the same result as the CLI. The chain becomes
  `rubberband CLI → pedalboard → librosa (with a visible warning)`.
  GPL is fine for a local app; it is noted alongside Essentia's AGPL in the README.

---

## 5. Phases (each ends with: all tests green, app started, manual check steps, commit)

| Phase | Deliverables | Tests |
|---|---|---|
| 0 Scaffolding | git init, uv projects (main + basic-pitch), Makefile (`setup dev serve test lint`), `scripts/setup.sh` (checks ffmpeg/rubberband/node, picks torch build), config/device detection, `download_models.py` + first-run download screen with progress, SQLModel DB, Huey jobs + SSE, upload/library (decode to 44.1k stereo, waveform, delete), `make_test_audio.py` | config, storage/hash cache, job lifecycle (immediate Huey mode), upload/list/delete API, unsupported-file error |
| 1 Stems | separation job (2/4 stem, fast), stems API, mixer (volume, mute/solo, seek, A-B loop), downloads | separation wrapper with mocked separator, cache hit, API |
| 2 Key/Shruti | pitch shift (full/instrumental/per stem, cents), Western key (music21/librosa chroma) + Sa detection, kattai/white-black display, match-my-shruti (up/down, nearest first), Sa–Pa drone (Web Audio + server WAV), practice tempo 50–120% | 440→493.9 Hz ±10 cents & duration ±1%, kattai/hindustani tables, shruti-match maths, tonic fallback on synthetic audio |
| 3 Karaoke | wizard, guide vocal 0–30%, -14 LUFS, MP3 320k/WAV/M4A, LRC tap-sync + highlighted player; stretch: MP4 lyrics video | loudness within ±0.5 LU, LRC format round-trip, export API; Playwright smoke (upload → stems → karaoke export) with a fake fast separator |
| 4 Western | melody (crepe→segments) & accompaniment (basic-pitch subprocess), tempo/beats, key, quantize 1/8 1/16, music21 score, OSMD view + cursor sync, transpose, MusicXML/MIDI/PDF | quantizer, score builder on synthetic notes, basic-pitch runner (mocked + @slow real) |
| 5 Swaras | tonic → f0 → cents → segmentation → raga snapping/naming → tala grouping → views (contour, synced text, editor) → exports (txt, PDF, MIDI, MusicXML with lyrics) | swara mapping & octaves, cents, melakarta 15/22/29/65, thaats, suggest-scale ranking, segmentation ≥90 % note accuracy on synthetic voice (vibrato, glides, silences), tala grouping, edits persisted; one @slow end-to-end |
| 6 Polish | mobile layout pass, script toggle everywhere, friendly error catalogue, README (Linux/macOS/Windows+WSL2), licence notes (models + libs) | frontend typecheck/lint, Playwright on a phone viewport |

## 6. Risks

| Risk | Mitigation |
|---|---|
| CPU-only separation is slow | Fast model option, time estimate, background job, cache |
| Model download fails / offline | Resumable download with checksum, clear retry screen, app works for already-downloaded features |
| Out of memory on long songs / small GPU | audio-separator chunking (`segment_size`, overlap), catch OOM → retry on CPU / smaller segments with a friendly message |
| Tonic wrong on film songs (no drone) | Confidence label, histogram cross-check, prominent manual picker + drone to check by ear |
| Gamaka-heavy Carnatic singing vs. "stable region" segmentation | Detailed mode keeps gamaka marks, tunable tolerance/min-duration, raga snapping, editor; always labelled "Auto draft" |
| Enharmonic naming (R2/G1 etc.) without a raga | Default names by most common usage (R2, G3 …); a chosen raga resolves them |
| Essentia/rubberband unavailable on Windows | Fallback estimator; pedalboard; WSL2 instructions |
| Licences (Essentia AGPL, pedalboard/Rubber Band GPL, model weights with mixed/unclear licences) | README licence section; personal local use; no redistribution of weights in the repo |
| GPU stack mismatch (CUDA version) | `setup.sh` detects nvidia-smi / macOS / none and selects the torch index; `SWARA_DEVICE` override |
