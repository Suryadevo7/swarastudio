# SwaraStudio

A local-first music helper for Indian singers (Carnatic, Hindustani, film and light music) and other musicians.
It runs on your own computer, and you can use it from your phone on the same Wi-Fi.

What it does with a song file you upload (MP3, WAV, M4A, FLAC or OGG):

| Tab | What you get |
|---|---|
| 🎚 **Stems** | Splits the voice from the music (karaoke track); optional 4 stems (voice, drums, bass, other). A mixer with mute / solo / volume / A–B repeat. |
| 🎼 **Key & Shruti** | Finds the song's key and Sa (kattai, white/black keys, Western names) with a confidence level. Change key (±12 semitones and fine cents) without changing speed, "match my shruti", tanpura drone, practice tempo 50–120 %. |
| 🎤 **Karaoke** | Step by step: remove the voice → choose the key → optional quiet guide voice → loudness evened out → MP3 / WAV / M4A. Paste lyrics and tap along to sync them (LRC), shown highlighted while playing; MP4 video with lyrics. |
| 📄 **Sheet music** | Western staff notation of the sung melody (or a piano-style accompaniment) with key, time signature and tempo; follows the music while playing; MusicXML, MIDI, PDF. |
| 🕉 **Swaras** | Indian notation relative to your Sa: Carnatic or Hindustani names, octave dots, gamaka/meend marks, tala bar lines (Adi, Rupakam, Misra/Khanda Chapu, Teentaal, Ektaal, Jhaptaal, Rupak, Keherwa, Dadra), 72 melakartas, 10 thaats, your own raga, scale suggestions. English letters, देवनागरी, മലയാളം, தமிழ், ಕನ್ನಡ, తెలుగు. Pitch graph, notation that follows playback, tap-to-correct. Text, PDF, MIDI, MusicXML. |

> **Every transcription is an automatic draft: please check it by ear.** Raga suggestions are only suggestions:
> many ragas share the same notes, and a raga is much more than its scale.

There are no accounts, nothing is uploaded to the internet, and there are no YouTube or streaming downloaders.
Use songs you are allowed to use.

---

## Install

You need about **6 GB** of free disk space (≈1.3 GB of sound models plus the Python packages).
A GPU (NVIDIA CUDA or Apple Silicon) makes voice separation much faster, but the CPU works too.

### Linux (Ubuntu / Debian)

```bash
sudo apt update
sudo apt install -y ffmpeg rubberband-cli git make curl
curl -LsSf https://astral.sh/uv/install.sh | sh        # Python manager (installs Python 3.11 for you)
# Node.js 22 LTS: https://nodejs.org (or: curl -fsSL https://deb.nodesource.com/setup_22.x | sudo bash - && sudo apt install -y nodejs)

git clone <this repository> swarastudio && cd swarastudio
make setup      # Python envs, npm packages, test audio (picks the GPU build of PyTorch if nvidia-smi works)
make models     # downloads the sound models and fonts once (~1.3 GB); you can also do this from the app
make serve      # starts SwaraStudio on port 8000
```

### macOS (Apple Silicon or Intel)

```bash
xcode-select --install                    # git and make
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"   # Homebrew
brew install ffmpeg rubberband node@22 uv
git clone <this repository> swarastudio && cd swarastudio
make setup && make models && make serve
```

Apple Silicon GPUs (MPS) are used automatically.

### Windows 10/11 (through WSL2)

SwaraStudio runs inside WSL2 (a Linux system built into Windows).

1. Open **PowerShell as Administrator** and run `wsl --install -d Ubuntu`, then restart.
2. Open **Ubuntu** from the Start menu and follow the **Linux** steps above (inside Ubuntu).
3. NVIDIA GPU: install the normal Windows NVIDIA driver; WSL2 shares it (check with `nvidia-smi` in Ubuntu).
4. **Phone access**: WSL2 is behind its own network. On Windows 11 22H2+, create `%UserProfile%\.wslconfig` with

   ```ini
   [wsl2]
   networkingMode=mirrored
   ```

   then run `wsl --shutdown` and start Ubuntu again. Allow Python through the Windows Firewall when asked.
   (Older Windows: `netsh interface portproxy add v4tov4 listenport=8000 listenaddress=0.0.0.0 connectport=8000 connectaddress=<WSL IP>`.)

Essentia (used for the best Sa detection) has no Windows build; inside WSL2 it works normally.

---

## Use it

```bash
make serve
```

Open **http://localhost:8000** on the computer. The terminal also prints addresses like
`http://192.168.1.23:8000`: open that on a phone or tablet on the **same Wi-Fi**.
The first time, tap the yellow banner to download the sound models.

Typical flow: **upload a song → Stems (separate the voice) → Key & Shruti (check Sa with the drone) →
Karaoke / Sheet music / Swaras.** Long jobs show progress and keep running if you close the page.

How long separation takes on a 4-minute song: ~11 minutes on a 4-core CPU with the best model, ~4 minutes with
the "fast" model, and much faster on a GPU (not measured yet). Swaras and sheet music take about 1.7× the song's length on a
CPU, once per song (tick **Quick draft** to make it about 8× faster).

### Developers

```bash
make dev        # API with auto-reload (:8000) + worker + Vite dev server (:5173, also on the LAN)
make test       # fast tests (ML mocked) + typecheck + lint + frontend unit tests
make test-slow  # real models end to end (needs `make models`)
make e2e        # Playwright smoke tests on desktop and phone viewports
make lint
```

Read `CLAUDE.md` (conventions and dependency decisions) and `PLAN.md` (architecture) before changing things.
Always run Python through `scripts/uvrun` or the make targets, not plain `uv run` (it would swap the PyTorch build).

### Settings (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `SWARA_DATA_DIR` | `./data` | Uploads, results, models and the database |
| `SWARA_DEVICE` | `auto` | `cuda`, `mps` or `cpu` |
| `SWARA_MODEL_2STEM` / `_2STEM_FAST` / `_4STEM` | RoFormer / MDX-Net / htdemucs_ft | Separation models (audio-separator names) |
| `SWARA_CREPE_MODEL` | `full` | Pitch tracker size: `full` or `tiny` (faster, a bit less accurate) |
| `SWARA_MAX_UPLOAD_MB` | `300` | Largest upload |
| `SWARA_GPU` | `auto` | For `make setup`: `1` forces the CUDA build of PyTorch, `0` the CPU build |

Everything you make is cached by song and settings, so repeating a step is instant. To free space, delete songs in
the app (or remove `data/outputs/<song>`).

---

## When something goes wrong

The app explains errors in plain words and offers **Try again**. Common cases:

- **"The computer ran out of memory"**: use the *fast* separation option, close other programs, or try a shorter song.
- **"The disk is full"**: delete old songs in the app.
- **"The sound model … isn't downloaded"** or downloads fail: check the internet and open *Models*.
- **"A helper program (ffmpeg) is missing"**: install ffmpeg (see Install) and run `make setup` again.
- **The phone can't connect**: same Wi-Fi as the computer? Use the address printed by `make serve`, allow port 8000
  in the firewall; on Windows see the WSL2 networking note.
- **Sa looks wrong**: play the drone; if it doesn't sound like home, choose Sa yourself (kattai or white/black key,
  plus the cents slider). Swaras use the Sa you choose.

---

## Licences

SwaraStudio's own code has no licence chosen yet (pick one before sharing it). It builds on these projects
(thank you!):

| Component | Licence | Notes |
|---|---|---|
| **Essentia** (Sa detection) | **AGPL-3.0** | Optional (not installed on Windows); if you distribute a modified SwaraStudio that includes it over a network, AGPL obligations apply. |
| **Rubber Band** (CLI) and **pedalboard** (bundles Rubber Band) | **GPL-3.0** / GPL | Key and tempo changes. |
| audio-separator | MIT | Voice separation runner. |
| Separation model weights (RoFormer, MDX-Net, Demucs) | mixed / unclear | Downloaded for **personal, local use only**; never committed or redistributed. |
| torchcrepe | MIT | Pitch tracking. |
| basic-pitch (Spotify) | Apache-2.0 | Note detection (isolated environment, ONNX model). |
| PyTorch, NumPy, SciPy, librosa, soundfile | BSD / ISC | |
| music21 | BSD-3 | Scores and keys. |
| pretty_midi | MIT | MIDI. |
| Verovio | LGPL-3.0 | Score engraving for PDFs. |
| fpdf2 | LGPL-3.0 | PDFs. |
| uharfbuzz / HarfBuzz | Apache-2.0 / MIT | Indian-script text shaping. |
| resvg-py | MIT / Apache-2.0 | SVG rendering. |
| pyloudnorm | MIT | Loudness (−14 LUFS). |
| FFmpeg | LGPL / GPL (depends on build) | Decoding / encoding. |
| FastAPI, Pydantic, SQLModel, Huey | MIT | Server and jobs. |
| React, Vite, Tailwind CSS, TanStack Query | MIT | Interface. |
| OpenSheetMusicDisplay | BSD-3 | Staff notation in the browser. |
| wavesurfer.js | BSD-3 | Waveforms. |
| Noto fonts | SIL OFL 1.1 | Indian scripts in PDFs and videos. |
