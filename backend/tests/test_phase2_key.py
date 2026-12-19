"""Phase 2: pitch maths, Sa naming tables, shruti matching, pitch shift, tonic, key, API."""

from __future__ import annotations

import make_test_audio as mta
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.audio import key, pitch_shift, tonic
from app.transcription import pitch

# ---- tables ---------------------------------------------------------------------------------


def test_kattai_table() -> None:
    expected = {"1": "C", "1½": "C#", "2": "D", "2½": "D#", "3": "E", "4": "F", "4½": "F#", "5": "G",
                "5½": "G#", "6": "A", "6½": "A#", "7": "B"}
    for k, note in expected.items():
        assert pitch.NOTE_NAMES[pitch.parse_pitch_class(k)] == note
    assert pitch.parse_pitch_class("5 kattai") == 7 and pitch.parse_pitch_class("4.5") == 6


def test_hindustani_table() -> None:
    expected = {"White 1": "C", "Black 1": "C#", "White 2": "D", "Black 2": "D#", "White 3": "E", "White 4": "F",
                "Black 3": "F#", "White 5": "G", "Black 4": "G#", "White 6": "A", "Black 5": "A#", "White 7": "B"}
    for k, note in expected.items():
        assert pitch.NOTE_NAMES[pitch.parse_pitch_class(k)] == note
    assert pitch.parse_pitch_class("white5") == 7


def test_western_names_and_flats() -> None:
    assert pitch.parse_pitch_class("Bb") == 10 and pitch.parse_pitch_class("g#") == 8
    with pytest.raises(ValueError):
        pitch.parse_pitch_class("H")


def test_cents_and_midi() -> None:
    assert pitch.cents(880, 440) == pytest.approx(1200)
    assert pitch.cents(440 * 2 ** (702 / 1200), 440) == pytest.approx(702)
    assert pitch.hz_to_midi(440) == 69 and pitch.midi_to_hz(60) == pytest.approx(261.6256, abs=1e-3)


def test_describe_sa() -> None:
    d = pitch.describe_sa(196.0)  # G3
    assert (d.western, d.kattai, d.hindustani) == ("G3", "5", "White 5")
    assert abs(d.deviation_cents) < 1
    d = pitch.describe_sa(196.0 * 2 ** (30 / 1200))
    assert d.western == "G3" and d.deviation_cents == pytest.approx(30, abs=0.5)


# ---- shruti matching --------------------------------------------------------------------------


def test_shruti_match_up_and_down_nearest_first() -> None:
    # song Sa = D (2 kattai), user Sa = G (5 kattai): up 5 semitones or down 7
    opts = pitch.shruti_match(pitch.midi_to_hz(50), 7)
    assert [(o.semitones, o.cents, o.direction) for o in opts] == [(5, 0, "up"), (-7, 0, "down")]
    # song Sa = A, user Sa = G: down 2 nearest, then up 10
    opts = pitch.shruti_match(pitch.midi_to_hz(57), 7)
    assert [(o.semitones, o.direction) for o in opts] == [(-2, "down"), (10, "up")]


def test_shruti_match_with_cents_and_same_key() -> None:
    song = pitch.midi_to_hz(55.2)  # G + 20 cents
    opts = pitch.shruti_match(song, 7)
    assert (opts[0].semitones, opts[0].cents) == (0, -20)
    assert pitch.shruti_match(pitch.midi_to_hz(55), 7)[0].direction == "none"
    o = pitch.split_cents(-170)
    assert (o.semitones, o.cents) == (-2, 30)


# ---- pitch shift -----------------------------------------------------------------------------


def measured_freq(y: np.ndarray, sr: int) -> float:
    """Frequency of the strongest spectral peak, with parabolic interpolation (sub-bin accurate)."""
    seg = y[len(y) // 4: 3 * len(y) // 4]
    w = seg * np.hanning(len(seg))
    spec = np.abs(np.fft.rfft(w, n=len(w) * 4))
    i = int(np.argmax(spec))
    a, b, c = np.log(spec[i - 1:i + 2] + 1e-12)
    p = 0.5 * (a - c) / (a - 2 * b + c)
    return (i + p) * sr / (len(w) * 4)


@pytest.mark.parametrize("engine", pitch_shift.available_engines())
def test_pitch_shift_440_up_2(engine: str) -> None:
    sr = 44100
    y = mta.sine(440, 4.0, sr)
    out, used = pitch_shift.shift(y, sr, 2.0, engine=engine)
    assert used == engine
    f = measured_freq(out, sr)
    assert abs(pitch.cents(f, 493.883)) < 10, f
    assert abs(len(out) / len(y) - 1) < 0.01


@pytest.mark.parametrize("engine", [e for e in pitch_shift.available_engines() if e != "librosa"])
def test_tempo_change_keeps_pitch(engine: str) -> None:
    sr = 44100
    y = np.stack([mta.sine(330, 4.0, sr)] * 2, axis=1)
    out, _ = pitch_shift.shift(y, sr, 0.0, tempo=0.8, engine=engine)
    assert out.shape[1] == 2
    assert abs(len(out) / len(y) - 1 / 0.8) < 0.01
    assert abs(pitch.cents(measured_freq(out[:, 0], sr), 330)) < 10


def test_no_op_shift_returns_input() -> None:
    y = mta.sine(440, 0.5)
    out, used = pitch_shift.shift(y, 44100, 0.0, 1.0)
    assert used == "none" and out is y


# ---- tonic / key ----------------------------------------------------------------------------


def _melody_f0(sa: float) -> np.ndarray:
    """f0 frames of a melody dwelling on Sa and Pa (with other swaras) around a known Sa."""
    rng = np.random.default_rng(0)
    semis = [0] * 30 + [7] * 20 + [4] * 10 + [2] * 8 + [5] * 8 + [9] * 6 + [11] * 5 + [12] * 12
    f = np.concatenate([sa * 2 ** ((s * 100 + rng.normal(0, 8, 20)) / 1200) for s in semis])
    return np.concatenate([f, np.full(100, np.nan)])


@pytest.mark.parametrize("sa", [130.81, 146.83, 196.0, 233.08])
def test_histogram_tonic_finds_sa(sa: float) -> None:
    est, salience, _ = tonic.histogram_tonic(_melody_f0(sa))
    assert tonic.pc_distance(est, sa) < 15
    assert 100 <= est <= 375 and abs(pitch.cents(est, sa)) < 15  # right octave too
    assert 0 < salience <= 1


def test_detect_tonic_essentia_on_drone() -> None:
    sa = 146.83
    mix = mta.tanpura(sa, 20.0)
    res = tonic.detect_tonic(mix, 44100, _melody_f0(sa))
    if res.method == "essentia":
        assert tonic.pc_distance(res.essentia_hz or 0, sa) < 20 and res.label == "High"
    assert tonic.pc_distance(res.sa_hz, sa) < 20


def test_detect_tonic_without_essentia_uses_histogram() -> None:
    res = tonic.detect_tonic(None, 44100, _melody_f0(196.0), use_essentia=False)
    assert res.method == "histogram" and tonic.pc_distance(res.sa_hz, 196.0) < 15
    with pytest.raises(ValueError):
        tonic.detect_tonic(None, 44100, np.full(100, np.nan), use_essentia=False)


def test_key_from_chroma() -> None:
    # D major scale chroma: D E F# G A B C#
    c = np.zeros(12)
    c[[2, 4, 6, 7, 9, 11, 1]] = 1.0
    c[2] = c[9] = 2.0
    assert key.key_from_chroma(c)["key"] == "D major"


# ---- API ------------------------------------------------------------------------------------


def test_shruti_api(client: TestClient) -> None:
    r = client.get("/api/shruti/match", params={"song_sa_hz": pitch.midi_to_hz(50), "user_sa": "White 5"}).json()
    assert r["options"][0]["semitones"] == 5
    assert client.get("/api/shruti/match", params={"song_sa_hz": 200, "user_sa": "X9"}).status_code == 400
    assert client.get("/api/shruti/describe", params={"hz": 196}).json()["kattai"] == "5"


def test_shift_api_and_cache(client: TestClient, uploaded: dict) -> None:
    sid = uploaded["id"]
    job = client.post(f"/api/songs/{sid}/shift", json={"semitones": -2, "cents": 10, "tempo": 0.9}).json()
    assert job["status"] == "done", job
    rel = job["result"]["files"]["mix"]
    assert rel == "shifted/mix/-2_+10_t0.90.wav"
    assert client.get(f"/api/songs/{sid}/files/{rel}").status_code == 200
    assert client.post(f"/api/songs/{sid}/shift", json={"semitones": 20}).status_code == 422
    r = client.post(f"/api/songs/{sid}/shift", json={"semitones": 1, "stems": ["vocals"]})
    assert r.status_code in (200, 409)


def test_manual_sa_and_settings(client: TestClient, uploaded: dict) -> None:
    sid = uploaded["id"]
    r = client.put(f"/api/songs/{sid}/sa", json={"pitch_class": "5", "cents": 10}).json()
    assert r["sa_hz"] == pytest.approx(196.0 * 2 ** (10 / 1200), rel=1e-3)
    r = client.put(f"/api/songs/{sid}/sa", json={}).json()
    assert r["sa_hz"] is None or r["sa_hz"] > 0
    client.put("/api/settings/my_sa", json={"pitch_class": "White 5", "cents": 0})
    assert client.get("/api/settings/my_sa").json()["pitch_class"] == "White 5"


def test_analyze_job_with_stems(client: TestClient, uploaded: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.audio import f0 as f0mod

    monkeypatch.setattr(f0mod, "track", lambda y, sr, method="crepe", model=None, progress=None: f0mod.F0Track(
        np.arange(500) * 0.01, _melody_f0(146.83)[:500], np.ones(500), "mock"))
    sid = uploaded["id"]
    client.post(f"/api/songs/{sid}/separate", json={"mode": "2stem"})
    job = client.post(f"/api/songs/{sid}/analyze").json()
    assert job["status"] == "done", job
    res = job["result"]
    assert res["used_vocals"] and "key" in res["key"]
    assert tonic.pc_distance(res["tonic"]["sa_hz"], 146.83) < 30
    assert res["tonic"]["label"] in ("High", "Medium", "Low")


def test_crepe_tracks_synthetic_voice() -> None:
    """Real torchcrepe (tiny in tests): f0 of a synthetic voice is within a few cents of the truth."""
    from app.audio import f0 as f0mod

    y, truth = mta.synth_voice([(0, 0.8), (None, 0.3), (7, 0.8)], sa_hz=200.0, vibrato_cents=0)
    tr = f0mod.track(y, mta.SR)
    for note in truth:
        sel = (tr.times > note.start + 0.15) & (tr.times < note.end - 0.15)
        med = np.nanmedian(tr.f0[sel])
        assert abs(pitch.cents(med, 200.0 * 2 ** (note.semitone / 12))) < 15
    gap = (tr.times > 0.9) & (tr.times < 1.0)
    assert np.isnan(tr.f0[gap]).mean() > 0.8  # the silence is unvoiced
