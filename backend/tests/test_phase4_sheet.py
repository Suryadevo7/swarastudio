"""Phase 4: segmentation, quantisation, score building, exports, basic-pitch runner (mocked + slow real)."""

from __future__ import annotations

import json
from pathlib import Path

import make_test_audio as mta
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.audio import f0 as f0mod
from app.transcription import basic_pitch, render, segmentation, western

# ---- segmentation on synthetic audio (real torchcrepe, tiny in tests) -----------------------------

CASES = {
    "separated": ([(s, 0.5) for s in [0, 2, 4, 5, 7, 9, 11, 12]], {}, True),
    "legato_glides": ([(s, 0.45) for s in [0, 4, 7, 5, 4, 2, 0, -1, 0, 7, 12, 11, 9, 7]], {"glide_s": 0.08}, False),
    "vibrato": ([(s, 0.6) for s in [0, 2, 4, 2, 0, 7, 5, 4]], {"vibrato_cents": 30}, False),
    "resung": ([(0, 0.4), (None, 0.1), (0, 0.4), (None, 0.1), (0, 0.4), (2, 0.4), (2, 0.4)], {}, False),
}


def _segment_case(name: str) -> tuple[list[segmentation.Note], list[mta.TrueNote]]:
    notes, kw, gaps = CASES[name]
    if gaps:
        notes = [x for n in notes for x in (n, (None, 0.12))]
    y, truth = mta.synth_voice(notes, 196.0, seed=1, **kw)
    tr = f0mod.track(y, mta.SR)
    cents = 1200 * np.log2(tr.f0 / 196.0)
    return segmentation.segment(tr.times, cents, energy=tr.energy), truth


@pytest.mark.parametrize("name", list(CASES))
def test_segmentation_note_accuracy(name: str) -> None:
    pred, truth = _segment_case(name)
    acc = segmentation.note_accuracy([(p.start, p.end, p.semitone) for p in segmentation.main_notes(pred)],
                                     [(t.start, t.end, t.semitone) for t in truth])
    assert acc >= 0.9, (name, acc)


def test_glides_are_flagged() -> None:
    pred, _ = _segment_case("legato_glides")  # quick 80 ms slides: ordinary note changes
    assert sum(1 for p in pred if p.ornament) <= 2
    y, _ = mta.synth_voice([(s, 0.75) for s in [0, 4, 7, 4, 0, 5]], 196.0, seed=1, glide_s=0.25)
    tr = f0mod.track(y, mta.SR)
    slow = segmentation.segment(tr.times, 1200 * np.log2(tr.f0 / 196.0), energy=tr.energy)
    assert sum(1 for p in slow if p.ornament == "meend") >= 4  # slow slides are meend


def test_fast_sung_passage_is_not_mistaken_for_a_slide() -> None:
    line = [(0, 0.5), (2, 0.1), (4, 0.1), (5, 0.1), (7, 0.5)]
    y, _ = mta.synth_voice(line, 196.0, seed=1, glide_s=0.015, vibrato_cents=5)
    tr = f0mod.track(y, mta.SR)
    notes = segmentation.segment(tr.times, 1200 * np.log2(tr.f0 / 196.0), energy=tr.energy)
    assert [n.semitone for n in notes] == [0, 2, 4, 5, 7]


def test_segment_pure_gamaka_oscillation() -> None:
    """Synthetic cents track: stable Ga, oscillation between Ga and Ma, stable Ma."""
    hop = 0.01
    stable_g = np.full(30, 400.0)
    osc = 450 + 80 * np.sin(np.linspace(0, 4 * np.pi, 30))
    stable_m = np.full(30, 500.0)
    cents = np.concatenate([stable_g, osc, stable_m])
    notes = segmentation.segment(np.arange(len(cents)) * hop, cents)
    assert [n.semitone for n in notes] == [4, 5]
    assert notes[0].ornament == "gamaka" and notes[0].end == pytest.approx(0.6, abs=0.02)


def test_segment_respects_allowed_and_tolerance() -> None:
    hop = 0.01
    cents = np.concatenate([np.full(30, 160.0), np.full(5, np.nan), np.full(30, 290.0)])
    t = np.arange(len(cents)) * hop
    # all 12 semitones: 160 is 40 off R2(200) -> edge of tolerance; 290 is 10 off g(300)
    assert [n.semitone for n in segmentation.segment(t, cents)] == [2, 3]
    # with a scale of S R1 G3 only, 160 snaps to R1 (100)? no: 60 off -> unstable; 290 is 110 off G3 -> unstable
    assert segmentation.segment(t, cents, allowed=[0, 1, 4]) == []
    loose = segmentation.SegParams(tolerance=120)
    assert [n.semitone for n in segmentation.segment(t, cents, allowed=[0, 1, 4], params=loose)] == [1, 4]


def test_short_notes_and_min_duration() -> None:
    hop = 0.01
    cents = np.concatenate([np.full(30, 0.0), np.full(6, 200.0), np.full(30, 400.0)])
    notes = segmentation.segment(np.arange(len(cents)) * hop, cents)
    assert [(n.semitone, n.short) for n in notes] == [(0, False), (2, True), (4, False)]
    assert [n.semitone for n in segmentation.main_notes(notes)] == [0, 4]


def test_estimate_tuning() -> None:
    c = np.array([6930.0, 7130.0, 7430.0, np.nan])
    assert segmentation.estimate_tuning(c) == pytest.approx(30, abs=0.5)


def test_note_accuracy_metric() -> None:
    truth = [(0, 1, 60), (1, 2, 62)]
    assert segmentation.note_accuracy([(0.05, 1, 60), (1.0, 2, 62)], truth) == 1.0
    assert segmentation.note_accuracy([(0.05, 1, 60)], truth) == 0.5
    assert segmentation.note_accuracy([(0, 1, 60), (1, 2, 62), (2, 3, 64), (3, 4, 65)], truth) == 0.5


# ---- quantisation / score -------------------------------------------------------------------------

BEATS = np.arange(0, 20, 0.5)  # 120 bpm


def test_quantize_grid_and_mono() -> None:
    ev = [(0.02, 0.48, 60), (0.51, 0.74, 62), (0.76, 1.0, 64), (0.76, 0.9, 55)]
    q16 = western.quantize(ev, BEATS, 16)
    assert [(n.offset, n.dur, n.midis) for n in q16] == [(0.0, 1.0, [60]), (1.0, 0.5, [62]), (1.5, 0.5, [64])]
    q8 = western.quantize([(0.0, 0.1, 60)], BEATS, 8)
    assert q8[0].dur == 0.5  # minimum one grid step


def test_quantize_chords_and_68() -> None:
    ev = [(0, 0.5, 60), (0, 0.5, 64), (0, 0.5, 67), (0.5, 1.0, 62)]
    q = western.quantize(ev, BEATS, 16, mono=False)
    assert sorted(q[0].midis) == [60, 64, 67] and q[1].midis == [62]
    q68 = western.quantize([(0.5, 1.0, 60)], BEATS, 8, "6/8")
    assert q68[0].offset == 1.5  # one beat = dotted quarter


def test_build_score_key_and_transpose(tmp_path: Path) -> None:
    ev = [(i * 0.5, i * 0.5 + 0.5, m) for i, m in enumerate([62, 64, 66, 67, 69, 71, 73, 74])]
    q = western.quantize(ev, BEATS, 16)
    score, k = western.build_score(q, 120, "4/4", title="Scale")
    assert k.tonic.name == "D" and k.mode == "major"
    up, k2 = western.build_score(q, 120, "4/4", transpose=2)
    assert k2.tonic.name == "E"
    assert [p.midi for p in up.flatten().pitches][:2] == [64, 66]
    xml = tmp_path / "s.musicxml"
    render.write_musicxml(score, xml)
    text = xml.read_text()
    assert "<fifths>2</fifths>" in text and "<beats>4</beats>" in text and 'tempo="120"' in text
    pdf = tmp_path / "s.pdf"
    render.score_pdf(xml, pdf)
    assert pdf.read_bytes()[:4] == b"%PDF"


def test_flat_keys_are_spelled_with_flats() -> None:
    ev = [(i * 0.5, i * 0.5 + 0.5, m) for i, m in enumerate([65, 67, 69, 70, 72, 74, 76, 77, 72, 65])]
    score, k = western.build_score(western.quantize(ev, BEATS, 16), 120)
    assert k.sharps == -1
    assert "B-" in {p.nameWithOctave[:2] for p in score.flatten().pitches}


def test_write_midi(tmp_path: Path) -> None:
    import pretty_midi

    p = tmp_path / "m.mid"
    render.write_midi([(0.0, 0.5, 60), (0.5, 1.2, 67)], p)
    pm = pretty_midi.PrettyMIDI(str(p))
    assert [(n.pitch, round(n.end - n.start, 2)) for n in pm.instruments[0].notes] == [(60, 0.5), (67, 0.7)]


def test_basic_pitch_monophonic_reduction() -> None:
    ev = [(0.0, 1.0, 60, 0.5), (0.5, 1.5, 64, 0.9), (0.6, 0.8, 50, 0.2), (2.0, 2.01, 70, 0.9)]
    assert [(round(s, 2), round(e, 2), m) for s, e, m, _ in basic_pitch.monophonic(ev)] == \
        [(0.0, 0.5, 60), (0.5, 1.5, 64)]


# ---- API (f0 mocked) --------------------------------------------------------------------------------


def test_sheet_job_melody(client: TestClient, uploaded: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.transcription import sheet_job

    monkeypatch.setattr(sheet_job, "melody_events", lambda *a, **k: [(0.0, 0.5, 62), (0.5, 1.0, 66), (1.0, 2.0, 69)])
    sid = uploaded["id"]
    client.post(f"/api/songs/{sid}/separate", json={"mode": "2stem"})
    job = client.post(f"/api/songs/{sid}/sheet", json={"mode": "melody", "grid": 8, "transpose": 2}).json()
    assert job["status"] == "done", job
    info = job["result"]
    assert info["notes"] == 3 and info["transpose"] == 2 and len(info["beat_map"]) > 2
    for f in info["files"].values():
        assert client.get(f"/api/songs/{sid}/files/{f}").status_code == 200


def test_sheet_job_accompaniment_with_mocked_basic_pitch(client: TestClient, uploaded: dict,
                                                         monkeypatch: pytest.MonkeyPatch) -> None:
    from app.transcription import sheet_job

    monkeypatch.setattr(sheet_job.basic_pitch, "run_basic_pitch",
                        lambda wav, **k: [(0.0, 1.0, 48, 0.8), (0.0, 1.0, 64, 0.8), (0.0, 1.0, 67, 0.8)])
    sid = uploaded["id"]
    client.post(f"/api/songs/{sid}/separate", json={"mode": "2stem"})
    job = client.post(f"/api/songs/{sid}/sheet", json={"mode": "accompaniment", "time_sig": "3/4"}).json()
    assert job["status"] == "done", job
    xml = client.get(f"/api/songs/{sid}/files/{job['result']['files']['musicxml']}").text
    assert "Right hand" in xml and "Left hand" in xml and "<beats>3</beats>" in xml


def test_sheet_bad_params(client: TestClient, uploaded: dict) -> None:
    assert client.post(f"/api/songs/{uploaded['id']}/sheet", json={"mode": "drums"}).status_code == 422


@pytest.mark.slow
def test_real_basic_pitch_runner(tmp_path: Path) -> None:
    import soundfile as sf

    wav = tmp_path / "a.wav"
    sf.write(wav, mta.sine(440, 2.0), mta.SR)
    notes = basic_pitch.run_basic_pitch(wav)
    assert any(n[2] == 69 for n in notes)


@pytest.mark.slow
def test_end_to_end_melody_real_models(tmp_path: Path) -> None:
    """Real crepe (full) + segmentation + quantisation on the synthetic scale file."""
    y, truth = mta.synth_voice([(s, 0.5) for s in [0, 2, 4, 5, 7]], 196.0)
    tr = f0mod.track(y, mta.SR, model="full")
    cents = 6900.0 + 1200 * np.log2(tr.f0 / 440.0)
    notes = segmentation.main_notes(segmentation.segment(tr.times, cents, energy=tr.energy))
    assert [n.semitone for n in notes] == [55, 57, 59, 60, 62]
    json.dumps([n.to_dict() for n in notes])


def test_fold_tempo() -> None:
    from app.transcription.western import fold_tempo

    beats = np.arange(0, 10, 0.25)  # 240 BPM
    bpm, b = fold_tempo(240.0, beats)
    assert bpm == 120.0 and np.allclose(np.diff(b), 0.5)
    bpm, b = fold_tempo(40.0, np.arange(0, 10, 1.5))
    assert bpm == 80.0 and np.allclose(np.diff(b), 0.75)
    bpm, b = fold_tempo(100.0, beats)
    assert bpm == 100.0 and len(b) == len(beats)
