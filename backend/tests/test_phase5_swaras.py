"""Phase 5: ragas, swara naming, scripts, talas, swara transcription API, corrections and exports."""

from __future__ import annotations

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.transcription import notation, ragas, swara
from app.transcription.segmentation import note_accuracy, segment

# ---------------------------------------------------------------- ragas


@pytest.mark.parametrize("n,name,pcs", [
    (15, "Mayamalavagowla", (0, 1, 4, 5, 7, 8, 11)),
    (22, "Kharaharapriya", (0, 2, 3, 5, 7, 9, 10)),
    (29, "Dheerasankarabharanam", (0, 2, 4, 5, 7, 9, 11)),
    (65, "Mechakalyani", (0, 2, 4, 6, 7, 9, 11)),
    (1, "Kanakangi", (0, 1, 2, 5, 7, 8, 9)),
    (72, "Rasikapriya", (0, 3, 4, 6, 7, 10, 11)),
])
def test_melakarta_generator(n: int, name: str, pcs: tuple[int, ...]) -> None:
    m = ragas.melakarta(n)
    assert m.name == name and m.pcs == pcs


def test_all_72_melakartas_are_distinct_7_note_scales() -> None:
    assert len(ragas.MELAKARTAS) == 72
    sets = {m.pcs for m in ragas.MELAKARTAS}
    assert len(sets) == 72
    for m in ragas.MELAKARTAS:
        assert len(m.pcs) == 7 and 0 in m.pcs and 7 in m.pcs
        assert (5 in m.pcs) != (6 in m.pcs)  # exactly one Ma
    assert all(5 in m.pcs for m in ragas.MELAKARTAS[:36]) and all(6 in m.pcs for m in ragas.MELAKARTAS[36:])
    with pytest.raises(ValueError):
        ragas.melakarta(73)


def test_thaats_match_their_melakartas() -> None:
    assert len(ragas.THAAT_SCALES) == 10
    mela_of = {m.pcs: int(m.key.split(":")[1]) for m in ragas.MELAKARTAS}
    expected = {"Bilaval": 29, "Kalyan": 65, "Khamaj": 28, "Kafi": 22, "Asavari": 20, "Bhairavi": 8,
                "Bhairav": 15, "Marwa": 53, "Purvi": 51, "Todi": 45}
    for name, pcs in ragas.THAATS.items():
        assert mela_of[pcs] == expected[name], name


def test_parse_swaras_all_notations() -> None:
    assert ragas.parse_swaras("S R2 G3 M1 P D2 N3 S'") == [0, 2, 4, 5, 7, 9, 11, 12]
    assert ragas.parse_swaras("Sa re ga M' Pa dha ni .Ni Sa'") == [0, 2, 4, 6, 7, 9, 11, -1, 12]
    assert ragas.parse_swaras("S r G m P d N") == [0, 1, 4, 5, 7, 8, 11]
    assert ragas.parse_swaras("R_ G(k) M# D(k) n") == [1, 3, 6, 8, 10]
    assert ragas.parse_swaras("P. S˙ R1, G1 | M2") == [-5, 12, 1, 2, 6]
    with pytest.raises(ValueError):
        ragas.parse_swaras("S X")
    with pytest.raises(ValueError):
        ragas.parse_swaras("P2")


def test_custom_raga() -> None:
    sc = ragas.custom_scale("S R2 M1 P D2 S' / S' N3 D2 P M1 G3 R2 S")  # Bilahari
    assert sc.pcs == (0, 2, 4, 5, 7, 9, 11)
    assert sc.arohanam == (0, 2, 5, 7, 9, 12)
    with pytest.raises(ValueError):
        ragas.custom_scale("S")


def test_suggestions_rank_the_sung_scale_first() -> None:
    sung = [(p, 1.0) for p in (0, 1, 4, 5, 7, 8, 11, 12, 11, 8, 7, 5, 4, 1, 0)]
    top = ragas.suggest_scales(ragas.pc_weights(sung))
    assert len(top) == 5
    assert "mela:15" in top[0].keys and "thaat:bhairav" in top[0].keys
    penta = ragas.suggest_scales(ragas.pc_weights([(p, 1.0) for p in (0, 2, 4, 7, 9, 12)]))
    assert penta[0].pcs == (0, 2, 4, 7, 9)
    hind = ragas.suggest_scales(ragas.pc_weights(sung), tradition="hindustani")
    assert all(not k.startswith("mela:") for s in hind for k in s.keys)


# ---------------------------------------------------------------- swara naming


def test_carnatic_names_follow_the_raga() -> None:
    assert [swara.carnatic_variant(pc) for pc in range(12)] == [
        (0, None), (1, 1), (1, 2), (2, 2), (2, 3), (3, 1), (3, 2), (4, None), (5, 1), (5, 2), (6, 2), (6, 3)]
    kanakangi = ragas.melakarta(1)
    assert swara.carnatic_variant(2, kanakangi.pcs, kanakangi.variants) == (2, 1)  # G1
    assert swara.carnatic_variant(9, kanakangi.pcs, kanakangi.variants) == (6, 1)  # N1
    rasikapriya = ragas.melakarta(72)
    assert swara.carnatic_variant(3, rasikapriya.pcs, rasikapriya.variants) == (1, 3)  # R3
    assert swara.carnatic_variant(10, rasikapriya.pcs, rasikapriya.variants) == (5, 3)  # D3
    # without a melakarta, guessed from the scale's notes
    assert swara.carnatic_variant(2, (0, 1, 2, 7)) == (2, 1)
    assert swara.carnatic_variant(3, (0, 3, 4, 7)) == (1, 3)


@pytest.mark.parametrize("semi,letter,octave", [(0, 0, 0), (7, 4, 0), (-5, 4, -1), (-1, 6, -1), (12, 0, 1),
                                                (16, 2, 1), (24, 0, 2), (-13, 6, -2)])
def test_swara_octaves(semi: int, letter: int, octave: int) -> None:
    sw = swara.to_swara(semi, "carnatic")
    assert (sw.letter, sw.octave) == (letter, octave)


def test_hindustani_komal_tivra_and_texts() -> None:
    re_k = swara.to_swara(1, "hindustani")
    ma_t = swara.to_swara(6, "hindustani")
    assert re_k.komal and not re_k.tivra and ma_t.tivra
    assert swara.swara_text(re_k, "latin", "hindustani") == "R\u0332"
    assert swara.swara_text(ma_t, "latin", "hindustani") == "M'"
    assert swara.swara_text(ma_t, "devanagari", "hindustani") == "म\u0951"
    assert swara.swara_text(swara.to_swara(12, "hindustani"), "devanagari", "hindustani") == "सा˙"
    assert swara.swara_text(swara.to_swara(-3, "hindustani"), "latin", "hindustani") == "D."


@pytest.mark.parametrize("script,expected", [
    ("latin", "R2"), ("devanagari", "रि2"), ("malayalam", "രി2"), ("tamil", "ரி2"), ("kannada", "ರಿ2"),
    ("telugu", "రి2"),
])
def test_scripts_keep_variant_numbers(script: str, expected: str) -> None:
    assert swara.swara_text(swara.to_swara(2, "carnatic"), script, "carnatic") == expected


def test_plain_text_round_trips_through_the_parser() -> None:
    for semi in range(-12, 25):
        sw = swara.to_swara(semi, "carnatic")
        assert ragas.parse_swaras(swara.swara_text(sw, "latin", "carnatic")) == [semi]


def test_chromatic_grid_uses_default_names() -> None:
    names = [g["text"] for g in swara.scale_names(list(range(12)), "carnatic")]
    assert names == ["S", "R1", "R2", "G2", "G3", "M1", "M2", "P", "D1", "D2", "N2", "N3"]
    m1 = ragas.melakarta(1)
    assert [g["text"] for g in swara.scale_names(m1.pcs, "carnatic", variants=m1.variants)] == [
        "S", "R1", "G1", "M1", "P", "D1", "N1"]


def test_ornament_and_hidden_numbers() -> None:
    sw = swara.to_swara(4, "carnatic", ornament=True)
    assert swara.swara_text(sw) == "G3~"
    assert swara.swara_text(sw, show_numbers=False) == "G~"


# ---------------------------------------------------------------- talas and layout


def test_tala_table() -> None:
    beats = {k: t.beats for k, t in notation.TALAS.items()}
    assert beats == {"adi": 8, "rupakam": 6, "misra_chapu": 7, "khanda_chapu": 5, "teentaal": 16, "ektaal": 12,
                     "jhaptaal": 10, "rupak": 7, "keherwa": 8, "dadra": 6, "free4": 8}
    for t in notation.TALAS.values():
        if t.tradition == "hindustani":
            assert len(t.marks) == len(t.angas)


BEATS = np.arange(0, 60, 0.5)  # 120 BPM


def test_layout_adi_with_holds_and_rests() -> None:
    # S (1 beat) R (half) G (half) M (2 beats) rest (1) P (3 beats) = 8 beats = one Adi cycle
    notes = [(1.0, 1.5), (1.5, 1.75), (1.75, 2.0), (2.0, 3.0), (3.5, 5.0)]
    cycles = notation.layout(notes, BEATS, notation.TALAS["adi"], subdiv=2)
    assert len(cycles) == 1
    text = notation.cycle_text(cycles[0], ["S", "R", "G", "M", "P"], ",")
    assert text == "S ,  R G  M ,  , , | _ _  P , | , ,  , , ||"


def test_layout_several_notes_in_one_slot_and_gaps() -> None:
    notes = [(0.0, 0.1), (0.1, 0.25), (0.25, 0.5), (20.0, 20.5)]
    cycles = notation.layout(notes, BEATS, notation.TALAS["keherwa"], subdiv=1)
    assert notation.cycle_text(cycles[0], ["S", "R", "G", "M"], "-").startswith("SR  G  _")
    assert any(c.gap for c in cycles)
    assert sum(1 for c in cycles if c.gap) == 1  # consecutive empty cycles collapse into one gap row
    assert cycles[-1].start_s <= 20.0 < cycles[-1].end_s


def test_layout_sam_shift_keeps_first_note() -> None:
    notes = [(1.0, 1.5)]
    for shift in (-3, 0, 2, 5):
        cy = notation.layout(notes, BEATS, notation.TALAS["rupakam"], subdiv=1, sam_shift=shift)
        assert cy[0].start_s <= 1.0 < cy[0].end_s
    a = notation.layout(notes, BEATS, notation.TALAS["rupakam"], subdiv=1, sam_shift=0)
    b = notation.layout(notes, BEATS, notation.TALAS["rupakam"], subdiv=1, sam_shift=2)
    assert a[0].start_s != b[0].start_s


# ---------------------------------------------------------------- segmentation with gamakas on the Sa grid


def _track(notes: list[tuple[int | None, float]], sa: float = 220.0, vibrato: float = 15.0,
           gamaka: dict[int, float] | None = None) -> tuple[np.ndarray, np.ndarray, list[tuple[float, float, int]]]:
    """A 10 ms pitch track in cents above Sa. gamaka={note index: depth} adds a ±depth oscillation."""
    hop = 0.01
    cents: list[float] = []
    truth = []
    t = 0.0
    for i, (semi, dur) in enumerate(notes):
        n = int(round(dur / hop))
        if semi is None:
            cents += [np.nan] * n
        else:
            k = np.arange(n) * hop
            c = semi * 100.0 + vibrato * np.sin(2 * np.pi * 5.5 * k)
            if gamaka and i in gamaka:
                c = semi * 100.0 + gamaka[i] * np.sin(2 * np.pi * 6 * k)
            cents += list(c)
            truth.append((t, t + dur, semi))
        t += dur
    times = np.arange(len(cents)) * hop
    return times, np.array(cents), truth


def test_swara_segmentation_with_raga_and_octaves() -> None:
    line = [(0, 0.5), (1, 0.4), (4, 0.4), (5, 0.6), (7, 0.5), (8, 0.3), (11, 0.4), (12, 0.8), (None, 0.2),
            (-1, 0.4), (-5, 0.6)]
    times, cents, truth = _track(line)
    mmg = ragas.melakarta(15)
    notes = segment(times, cents, mmg.pcs)
    pred = [(n.start, n.end, n.semitone) for n in notes if not n.short]
    assert note_accuracy(pred, truth) >= 0.9


def test_swara_gamaka_is_flagged_not_split() -> None:
    # a Ga with a wide oscillation (kampita) between steady Ri and Ma
    times, cents, truth = _track([(2, 0.5), (4, 0.6), (5, 0.5)], vibrato=8.0, gamaka={1: 80.0})
    notes = [n for n in segment(times, cents, ragas.melakarta(29).pcs) if not n.short]
    assert [n.semitone for n in notes][:1] == [2]
    assert any(n.ornament for n in notes)
    assert all(n.semitone in (2, 4, 5) for n in notes)


# ---------------------------------------------------------------- API


def _fake_track(monkeypatch: pytest.MonkeyPatch, sa: float) -> list[tuple[float, float, int]]:
    from app.audio import analysis
    from app.audio.f0 import F0Track
    from app.transcription import swara_job

    line = [(0, 0.5), (2, 0.5), (4, 0.5), (5, 0.5), (7, 1.0), (None, 0.3), (9, 0.5), (11, 0.5), (12, 1.0)]
    times, cents, truth = _track(line)
    f0 = sa * 2 ** (cents / 1200.0)
    tr = F0Track(times, f0, np.where(np.isfinite(f0), 0.9, 0.1), "fake", np.where(np.isfinite(f0), 0.1, 0.0))
    monkeypatch.setattr(analysis, "get_f0", lambda *a, **k: tr)
    monkeypatch.setattr(swara_job, "get_beats", lambda sid: (120.0, BEATS))
    return truth


def test_swara_api_full_flow(client: TestClient, fresh_song: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.audio import analysis

    sid = fresh_song["id"]
    sa = 146.83
    _fake_track(monkeypatch, sa)
    analysis.set_manual_sa(sid, sa)

    meta = client.get("/api/swara/meta").json()
    assert len(meta["melakartas"]) == 72 and len(meta["thaats"]) == 10 and len(meta["scripts"]) == 6
    assert client.post("/api/swara/parse", json={"text": "S R2 G3 P D2 S'"}).json()["pcs"] == [0, 2, 4, 7, 9]
    assert client.post("/api/swara/parse", json={"text": "S Q"}).status_code == 400

    r = client.post(f"/api/songs/{sid}/swaras", json={"scale": "mela:29", "mode": "simple"})
    assert r.status_code == 200, r.text
    job = client.get(f"/api/jobs/{r.json()['id']}").json()
    assert job["status"] == "done", job
    run = job["result"]["run"]

    nt = client.get(f"/api/songs/{sid}/swaras/{run}", params={"tala": "adi", "subdiv": 2}).json()
    assert [n["semitone"] for n in nt["notes"]] == [0, 2, 4, 5, 7, 9, 11, 12]
    assert nt["notes"][1]["text"] == "R2" and nt["notes"][-1]["text"] == "S˙"
    assert nt["lines"][0].endswith("||") and " | " in nt["lines"][0]
    assert nt["scale"]["key"] == "mela:29" and "mela:29" in nt["suggestions"][0]["keys"]
    assert [g["text"] for g in nt["grid"]] == ["S", "R2", "G3", "M1", "P", "D2", "N3"]

    h = client.get(f"/api/songs/{sid}/swaras/{run}",
                   params={"tradition": "hindustani", "script": "devanagari", "tala": "teentaal"}).json()
    assert h["notes"][0]["letter"] == "सा" and h["tala"]["marks"] == ["x", "2", "0", "3"] and "-" == h["prolong"]
    assert client.get(f"/api/songs/{sid}/swaras/{run}", params={"script": "klingon"}).status_code == 400

    contour = client.get(f"/api/songs/{sid}/swaras/{run}/contour").json()
    assert len(contour["times"]) == len(contour["cents"]) > 100

    # corrections are saved, used by exports, and can be undone
    notes = nt["notes"]
    notes[1]["semitone"] = 1
    r = client.put(f"/api/songs/{sid}/swaras/{run}/notes", json={"notes": notes[:-1]})
    assert r.json() == {"edited": True, "notes": 7}
    again = client.get(f"/api/songs/{sid}/swaras/{run}").json()
    assert again["edited"] and again["notes"][1]["text"] == "R1"
    txt = client.get(f"/api/songs/{sid}/swaras/{run}/export.txt").text
    assert "Auto draft" in txt and "R1" in txt and "||" in txt
    assert client.delete(f"/api/songs/{sid}/swaras/{run}/notes").json() == {"edited": False, "notes": 8}
    assert "R1" not in client.get(f"/api/songs/{sid}/swaras/{run}/export.txt").text

    for fmt, magic in (("pdf", b"%PDF"), ("mid", b"MThd")):
        r = client.get(f"/api/songs/{sid}/swaras/{run}/export.{fmt}", params={"script": "tamil"})
        assert r.status_code == 200 and r.content[:4] == magic, fmt
    xml = client.get(f"/api/songs/{sid}/swaras/{run}/export.musicxml", params={"script": "malayalam"}).text
    assert "<lyric" in xml and "രി2" in xml
    assert client.get(f"/api/songs/{sid}/swaras/{run}/export.exe").status_code == 400
    assert client.get(f"/api/songs/{sid}/swaras/zzzz/export.txt").status_code == 404


def test_swara_api_bad_params(client: TestClient, fresh_song: dict) -> None:
    sid = fresh_song["id"]
    assert client.post(f"/api/songs/{sid}/swaras", json={"scale": "mela:99"}).status_code == 400
    r = client.post(f"/api/songs/{sid}/swaras", json={"scale": "custom", "custom": "S P2"})
    assert r.status_code == 400 and "Custom raga" in r.json()["message"]
    assert client.get(f"/api/songs/{sid}/swaras/../../etc").status_code in (400, 404)


@pytest.mark.slow
def test_end_to_end_swaras_real_crepe(client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    """Synthetic voice → real torchcrepe → swaras on the right Sa grid."""
    import make_test_audio as mta
    import soundfile as sf

    from app.audio import analysis

    sa = 196.0
    line = [(s, 0.5) for s in mta.MAYAMALAVAGOWLA_AROHANAM]
    voice, truth = mta.synth_voice(line, sa)
    p = tmp_path / "voice.wav"
    sf.write(p, np.stack([voice, voice], axis=1), mta.SR)
    with open(p, "rb") as f:
        sid = client.post("/api/songs", files={"file": ("voice.wav", f, "audio/wav")}).json()["id"]
    analysis.set_manual_sa(sid, sa)
    job = client.post(f"/api/songs/{sid}/swaras", json={"scale": "mela:15", "model": "full"}).json()
    run = client.get(f"/api/jobs/{job['id']}").json()["result"]["run"]
    nt = client.get(f"/api/songs/{sid}/swaras/{run}").json()
    pred = [(n["start"], n["end"], n["semitone"]) for n in nt["notes"]]
    assert note_accuracy(pred, [(t.start, t.end, t.semitone) for t in truth]) >= 0.9
