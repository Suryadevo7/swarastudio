"""Pure pitch maths and Sa naming conventions (Western, Carnatic kattai, Hindustani white/black)."""

from __future__ import annotations

import math
from dataclasses import dataclass

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# Carnatic "kattai" (harmonium/shruti-box key numbers), index = pitch class (C = 0)
KATTAI = ["1", "1½", "2", "2½", "3", "4", "4½", "5", "5½", "6", "6½", "7"]
# Hindustani white/black key naming, index = pitch class
HINDUSTANI = ["White 1", "Black 1", "White 2", "Black 2", "White 3", "White 4", "Black 3", "White 5",
              "Black 4", "White 6", "Black 5", "White 7"]
A4 = 440.0


def hz_to_midi(f: float) -> float:
    return 69.0 + 12.0 * math.log2(f / A4)


def midi_to_hz(m: float) -> float:
    return A4 * 2.0 ** ((m - 69.0) / 12.0)


def cents(f: float, ref: float) -> float:
    """Cents of f above ref: 1200 * log2(f / ref)."""
    return 1200.0 * math.log2(f / ref)


def pitch_class_name(pc: int) -> str:
    return NOTE_NAMES[pc % 12]


def parse_pitch_class(name: str) -> int:
    """Accept 'G', 'g#', 'Bb', '5' / '5 kattai' / '4½', 'White 5' / 'black 2' → pitch class 0..11."""
    s = name.strip().replace("kattai", "").replace("Kattai", "").strip()
    s_norm = s.replace(".5", "½").replace(" 1/2", "½")
    if s_norm in KATTAI:
        return KATTAI.index(s_norm)
    for i, h in enumerate(HINDUSTANI):
        if s.lower().replace(" ", "") == h.lower().replace(" ", ""):
            return i
    flats = {"Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#", "Bb": "A#", "Cb": "B", "Fb": "E"}
    up = s[:1].upper() + s[1:]
    up = flats.get(up, up)
    if up in NOTE_NAMES:
        return NOTE_NAMES.index(up)
    raise ValueError(f"Unknown Sa name: {name}")


@dataclass(frozen=True)
class SaName:
    """A Sa frequency described in all conventions."""

    hz: float
    pitch_class: int
    western: str  # e.g. "G#3"
    deviation_cents: float  # how far hz is from the named equal-tempered note
    kattai: str
    hindustani: str


def describe_sa(hz: float) -> SaName:
    m = hz_to_midi(hz)
    nearest = round(m)
    pc = nearest % 12
    octave = nearest // 12 - 1
    return SaName(
        hz=round(hz, 2), pitch_class=pc, western=f"{NOTE_NAMES[pc]}{octave}",
        deviation_cents=round((m - nearest) * 100.0, 1), kattai=KATTAI[pc], hindustani=HINDUSTANI[pc],
    )


@dataclass(frozen=True)
class Shift:
    semitones: int
    cents: int
    total_cents: int
    direction: str  # "up" | "down" | "none"


def split_cents(total: float) -> Shift:
    """Split a total shift into whole semitones + cents in [-50, 50]."""
    t = int(round(total))
    semis = int(round(t / 100.0))
    c = t - semis * 100
    return Shift(semis, c, t, "up" if t > 0 else "down" if t < 0 else "none")


def shruti_match(song_sa_hz: float, user_pc: int, user_cents: float = 0.0) -> list[Shift]:
    """Shifts that move the song's Sa onto the user's Sa (any octave): the up and down options, nearest first.

    The user's Sa is a pitch class (e.g. 7 = G = "5 kattai" = "White 5") plus a fine offset in cents.
    """
    song_c = hz_to_midi(song_sa_hz) * 100.0
    target_c = user_pc * 100.0 + user_cents
    diff = (target_c - song_c) % 1200.0  # 0..1200 upward
    options = [split_cents(diff), split_cents(diff - 1200.0)]
    options = [o for o in options if -1200 <= o.total_cents <= 1200]
    if any(o.total_cents == 0 for o in options):
        return [Shift(0, 0, 0, "none")]
    return sorted(options, key=lambda o: abs(o.total_cents))
