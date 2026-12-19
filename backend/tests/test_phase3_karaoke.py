"""Phase 3: lyrics/LRC, karaoke mix + loudness, export API (models mocked)."""

from __future__ import annotations

import io as _io
import subprocess
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from app.audio import io, karaoke, lyrics


def test_split_lines() -> None:
    assert lyrics.split_lines("  Line 1\r\n\n line 2 \n\n") == ["Line 1", "line 2"]


def test_lrc_roundtrip_and_tempo_scaling() -> None:
    lines = [lyrics.LyricLine("സ രി ഗ മ", 1.5), lyrics.LyricLine("not synced", None), lyrics.LyricLine("Two", 65.25)]
    text = lyrics.to_lrc(lines, "Song")
    assert "[ti:Song]" in text and "[00:01.50]സ രി ഗ മ" in text and "[01:05.25]Two" in text
    assert "not synced" not in text
    back = lyrics.parse_lrc(text)
    assert [(b.text, b.time) for b in back] == [("സ രി ഗ മ", 1.5), ("Two", 65.25)]
    slow = lyrics.parse_lrc(lyrics.to_lrc(lines, tempo=0.5))
    assert slow[0].time == pytest.approx(3.0)


def test_ass_has_current_and_next_lines() -> None:
    ass = lyrics.to_ass([lyrics.LyricLine("A {x}", 2.0), lyrics.LyricLine("B", 4.0)], 10.0, title="T")
    assert "Dialogue: 0,0:00:00.00,0:00:02.00,Title,,0,0,0,,T" in ass
    assert "Dialogue: 0,0:00:02.00,0:00:04.00,Now,,0,0,0,,A (x)" in ass
    assert "Dialogue: 0,0:00:02.00,0:00:04.00,Next,,0,0,0,,B" in ass
    assert "Dialogue: 0,0:00:04.00,0:00:10.00,Now,,0,0,0,,B" in ass


def test_mix_karaoke_loudness_and_guide() -> None:
    sr = 44100
    t = np.arange(sr * 5) / sr
    inst = np.stack([0.05 * np.sin(2 * np.pi * 220 * t)] * 2, axis=1).astype(np.float32)
    voc = np.stack([0.3 * np.sin(2 * np.pi * 660 * t)] * 2, axis=1).astype(np.float32)
    out = karaoke.mix_karaoke(inst, voc, 0.2, sr)
    assert abs(io.integrated_lufs(out, sr) - karaoke.TARGET_LUFS) < 0.5
    assert np.abs(out).max() <= 0.971
    spec = np.abs(np.fft.rfft(out[:, 0]))
    assert spec[660 * 5] > 0.1 * spec[220 * 5]  # the guide voice is audible
    no_guide = karaoke.mix_karaoke(inst, voc, 0.0, sr)
    spec0 = np.abs(np.fft.rfft(no_guide[:, 0]))
    assert spec0[660 * 5] < 1e-3 * spec0[220 * 5]


def test_karaoke_requires_stems(client: TestClient, fresh_song: dict) -> None:
    r = client.post(f"/api/songs/{fresh_song['id']}/karaoke", json={})
    assert r.status_code == 409 and r.json()["error"] == "needs_stems"


@pytest.mark.parametrize("fmt", ["mp3", "wav", "m4a"])
def test_karaoke_export(client: TestClient, uploaded: dict, fmt: str, tmp_path: Path) -> None:
    sid = uploaded["id"]
    client.post(f"/api/songs/{sid}/separate", json={"mode": "2stem"})
    job = client.post(f"/api/songs/{sid}/karaoke",
                      json={"semitones": 2, "guide": 0.1, "format": fmt, "tempo": 1.0}).json()
    assert job["status"] == "done", job
    res = job["result"]
    assert res["file"].endswith(f".{fmt}") and abs(res["lufs"] + 14) < 0.6
    r = client.get(f"/api/songs/{sid}/files/{res['file']}?download=true")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    f = tmp_path / f"k.{fmt}"
    f.write_bytes(r.content)
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                           capture_output=True)
    assert abs(float(probe.stdout) - uploaded["duration"]) < 0.2
    again = client.post(f"/api/songs/{sid}/karaoke", json={"semitones": 2, "guide": 0.1, "format": fmt}).json()
    assert again["result"].get("cached") is True


def test_lyrics_api_and_lrc(client: TestClient, uploaded: dict) -> None:
    sid = uploaded["id"]
    r = client.put(f"/api/songs/{sid}/lyrics", json={"text": "one\ntwo\n\nthree"}).json()
    assert [ln["text"] for ln in r["lines"]] == ["one", "two", "three"]
    r = client.put(f"/api/songs/{sid}/lyrics", json={"lines": [{"text": "one", "time": 0.5},
                                                                {"text": "two", "time": 2.0},
                                                                {"text": "three", "time": None}]}).json()
    r = client.put(f"/api/songs/{sid}/lyrics", json={"text": "one\ntwo\nthree\nfour"}).json()
    assert [ln["time"] for ln in r["lines"]] == [0.5, 2.0, None, None]  # existing sync kept
    lrc = client.get(f"/api/songs/{sid}/lyrics.lrc", params={"tempo": 0.8}).text
    assert "[00:00.62]one" in lrc and "[00:02.50]two" in lrc


def test_karaoke_mp4(client: TestClient, uploaded: dict) -> None:
    if not karaoke.ffmpeg_has_libass():
        pytest.skip("ffmpeg without libass")
    sid = uploaded["id"]
    client.post(f"/api/songs/{sid}/separate", json={"mode": "2stem"})
    lines = [{"text": "സ രി ഗ മ", "time": 0.5}, {"text": "पा", "time": 2}]
    client.put(f"/api/songs/{sid}/lyrics", json={"lines": lines})
    job = client.post(f"/api/songs/{sid}/karaoke", json={"format": "mp4"}).json()
    assert job["status"] == "done", job
    r = client.get(f"/api/songs/{sid}/files/{job['result']['file']}")
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", "-"],
                           input=r.content, capture_output=True, text=False)
    assert b"video" in probe.stdout and b"audio" in probe.stdout


def test_wav_export_is_readable(client: TestClient, uploaded: dict) -> None:
    sid = uploaded["id"]
    client.post(f"/api/songs/{sid}/separate", json={"mode": "2stem"})
    job = client.post(f"/api/songs/{sid}/karaoke", json={"format": "wav", "tempo": 0.8}).json()
    data, sr = sf.read(_io.BytesIO(client.get(f"/api/songs/{sid}/files/{job['result']['file']}").content))
    assert sr == 44100 and abs(len(data) / sr - uploaded["duration"] / 0.8) < 0.1
