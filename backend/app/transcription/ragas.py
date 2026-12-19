"""Raga / scale theory (pure functions): swarasthanas, the 72 melakartas, the 10 thaats, common ragas,
custom ragas from arohanam/avarohanam text, and scale suggestions from sung notes.

Pitch classes are semitones above Sa (0..11). Suggestions are only suggestions: many ragas share a scale,
and a raga is much more than its notes (phrases, gamakas, emphasis).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

# Carnatic swarasthana numbers: semitones above Sa
R = {1: 1, 2: 2, 3: 3}
G = {1: 2, 2: 3, 3: 4}
M = {1: 5, 2: 6}
D = {1: 8, 2: 9, 3: 10}
N = {1: 9, 2: 10, 3: 11}

# The six R–G (and, in the same order, D–N) combinations of a chakra
_PAIRS = [(1, 1), (1, 2), (1, 3), (2, 2), (2, 3), (3, 3)]

MELAKARTA_NAMES = [
    "Kanakangi", "Ratnangi", "Ganamurthi", "Vanaspathi", "Manavathi", "Thanarupi",
    "Senavathi", "Hanumathodi", "Dhenuka", "Natakapriya", "Kokilapriya", "Rupavathi",
    "Gayakapriya", "Vakulabharanam", "Mayamalavagowla", "Chakravakam", "Suryakantham", "Hatakambari",
    "Jhankaradhwani", "Natabhairavi", "Keeravani", "Kharaharapriya", "Gourimanohari", "Varunapriya",
    "Mararanjani", "Charukesi", "Sarasangi", "Harikambhoji", "Dheerasankarabharanam", "Naganandini",
    "Yagapriya", "Ragavardhini", "Gangeyabhushani", "Vagadheeswari", "Shulini", "Chalanata",
    "Salagam", "Jalarnavam", "Jhalavarali", "Navaneetham", "Pavani", "Raghupriya",
    "Gavambhodi", "Bhavapriya", "Shubhapantuvarali", "Shadvidamargini", "Suvarnangi", "Divyamani",
    "Dhavalambari", "Namanarayani", "Kamavardhini", "Ramapriya", "Gamanashrama", "Vishwambari",
    "Shamalangi", "Shanmukhapriya", "Simhendramadhyamam", "Hemavathi", "Dharmavathi", "Neethimathi",
    "Kanthamani", "Rishabhapriya", "Latangi", "Vachaspathi", "Mechakalyani", "Chitrambari",
    "Sucharitra", "Jyotiswarupini", "Dhatuvardhani", "Nasikabhushani", "Kosalam", "Rasikapriya",
]


@dataclass(frozen=True)
class Scale:
    """A named scale. `kind` is 'melakarta' | 'thaat' | 'raga' | 'custom' | 'chromatic'."""

    key: str  # stable id, e.g. "mela:15", "thaat:bilaval", "raga:mohanam", "custom"
    name: str
    kind: str
    pcs: tuple[int, ...]  # sorted pitch classes, always includes 0
    variants: dict[str, int] | None = None  # Carnatic numbering for melakartas: {"R": 1, "G": 3, ...}
    arohanam: tuple[int, ...] = ()  # optional ordered swaras (semitones, may include 12 for upper Sa)
    avarohanam: tuple[int, ...] = ()
    tradition: str = "both"  # carnatic | hindustani | both

    def to_dict(self) -> dict[str, object]:
        return {"key": self.key, "name": self.name, "kind": self.kind, "pcs": list(self.pcs),
                "variants": self.variants, "arohanam": list(self.arohanam), "avarohanam": list(self.avarohanam),
                "tradition": self.tradition}


def melakarta(n: int) -> Scale:
    """Generate melakarta number n (1..72) from the chakra system.

    1–36 use M1 (shuddha madhyamam), 37–72 use M2 (prati madhyamam). Within each half, the chakra
    ((n-1) % 36 // 6) fixes R–G, and the position in the chakra ((n-1) % 6) fixes D–N.
    """
    if not 1 <= n <= 72:
        raise ValueError("Melakarta numbers run from 1 to 72")
    i = (n - 1) % 36
    r, g = _PAIRS[i // 6]
    d, nn = _PAIRS[i % 6]
    m = 1 if n <= 36 else 2
    pcs = (0, R[r], G[g], M[m], 7, D[d], N[nn])
    return Scale(key=f"mela:{n}", name=MELAKARTA_NAMES[n - 1], kind="melakarta", pcs=tuple(sorted(pcs)),
                 variants={"R": r, "G": g, "M": m, "D": d, "N": nn},
                 arohanam=pcs + (12,), avarohanam=(12,) + pcs[::-1], tradition="carnatic")


MELAKARTAS = [melakarta(n) for n in range(1, 73)]

THAATS = {
    "Bilaval": (0, 2, 4, 5, 7, 9, 11), "Kalyan": (0, 2, 4, 6, 7, 9, 11), "Khamaj": (0, 2, 4, 5, 7, 9, 10),
    "Kafi": (0, 2, 3, 5, 7, 9, 10), "Asavari": (0, 2, 3, 5, 7, 8, 10), "Bhairavi": (0, 1, 3, 5, 7, 8, 10),
    "Bhairav": (0, 1, 4, 5, 7, 8, 11), "Marwa": (0, 1, 4, 6, 7, 9, 11), "Purvi": (0, 1, 4, 6, 7, 8, 11),
    "Todi": (0, 1, 3, 6, 7, 8, 11),
}
THAAT_SCALES = [Scale(key=f"thaat:{k.lower()}", name=f"{k} thaat", kind="thaat", pcs=v, tradition="hindustani",
                      arohanam=v + (12,), avarohanam=(12,) + v[::-1]) for k, v in THAATS.items()]

# A few popular ragas whose scale is not a full 7-note parent (arohanam, avarohanam in semitones)
_COMMON: list[tuple[str, str, tuple[int, ...], tuple[int, ...]]] = [
    ("Mohanam / Bhupali", "both", (0, 2, 4, 7, 9, 12), (12, 9, 7, 4, 2, 0)),
    ("Hamsadhwani", "both", (0, 2, 4, 7, 11, 12), (12, 11, 7, 4, 2, 0)),
    ("Hindolam / Malkauns", "both", (0, 3, 5, 8, 10, 12), (12, 10, 8, 5, 3, 0)),
    ("Shuddha Saveri / Durga", "both", (0, 2, 5, 7, 9, 12), (12, 9, 7, 5, 2, 0)),
    ("Madhyamavathi / Madhmad Sarang", "both", (0, 2, 5, 7, 10, 12), (12, 10, 7, 5, 2, 0)),
    ("Abhogi", "carnatic", (0, 2, 3, 5, 9, 12), (12, 9, 5, 3, 2, 0)),
    ("Revati", "carnatic", (0, 1, 5, 7, 10, 12), (12, 10, 7, 5, 1, 0)),
    ("Sriranjani", "carnatic", (0, 2, 3, 5, 9, 10, 12), (12, 10, 9, 5, 3, 2, 0)),
    ("Kalyani", "carnatic", (0, 2, 4, 6, 7, 9, 11, 12), (12, 11, 9, 7, 6, 4, 2, 0)),
    ("Shankarabharanam", "carnatic", (0, 2, 4, 5, 7, 9, 11, 12), (12, 11, 9, 7, 5, 4, 2, 0)),
    ("Yaman", "hindustani", (0, 2, 4, 6, 7, 9, 11, 12), (12, 11, 9, 7, 6, 4, 2, 0)),
    ("Bageshri", "hindustani", (0, 2, 3, 5, 9, 10, 12), (12, 10, 9, 5, 3, 2, 0)),
]


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


COMMON_RAGAS = [Scale(key=f"raga:{_slug(n)}", name=n, kind="raga", pcs=tuple(sorted({p % 12 for p in a + v})),
                      arohanam=a, avarohanam=v, tradition=t) for n, t, a, v in _COMMON]
CHROMATIC = Scale(key="all", name="All 12 notes (no raga)", kind="chromatic", pcs=tuple(range(12)))


def all_scales() -> list[Scale]:
    return [*MELAKARTAS, *THAAT_SCALES, *COMMON_RAGAS]


def get_scale(key: str | None, custom: str | None = None) -> Scale:
    """Look up a scale by key ('all', 'mela:15', 'thaat:kafi', 'raga:hamsadhwani', 'custom')."""
    if not key or key == "all":
        return CHROMATIC
    if key == "custom":
        return custom_scale(custom or "")
    for s in all_scales():
        if s.key == key:
            return s
    raise KeyError(key)


# ---------------------------------------------------------------- swara text parsing (custom ragas)

_KOMAL_LOWER = {"r": 1, "g": 3, "d": 8, "n": 10}  # Hindustani: lower-case single letter = komal
_PLAIN = {"S": 0, "R": 2, "G": 4, "M": 5, "P": 7, "D": 9, "N": 11}  # plain / shuddha names
_TABLES = {"R": R, "G": G, "M": M, "D": D, "N": N}
_SYLLABLE = re.compile(r"(a|aa|i|e|ee|ha|hha)", re.I)


def parse_swara(tok: str) -> int:
    """Parse one swara token into semitones above Sa (octave-aware). See `parse_swaras`."""
    s = tok.strip()
    octave = 0
    if s.startswith("."):
        octave, s = -1, s[1:]
    if not s or s[0].upper() not in _PLAIN:
        raise ValueError(f"Could not read the swara '{tok}'")
    letter, s = s[0], s[1:]
    up = letter.upper()
    syl = _SYLLABLE.match(s)
    if syl:
        s = s[syl.end():]
    num = None
    if s[:1].isdigit():
        num, s = int(s[0]), s[1:]
    komal = tivra = False
    while s:
        if s.startswith("(k)") or s.startswith("_"):
            komal, s = True, s[3 if s.startswith("(k)") else 1:]
        elif s.startswith("(t)") or s.startswith("#"):
            tivra, s = True, s[3 if s.startswith("(t)") else 1:]
        elif s[0] == "." or s[0] == "˙":  # plain-text octave dots written after the letter
            octave, s = octave + (-1 if s[0] == "." else 1), s[1:]
        elif s[0] in "'’":
            if up == "M" and not tivra and num is None and octave == 0 and s[1:2] not in ("'", "’"):
                tivra = True  # M' = tivra Ma (write M'' for upper-octave Ma)
            elif up == "M" and s[1:2] in ("'", "’"):
                octave, s = 1, s[1:]
            else:
                octave = 1
            s = s[1:]
        else:
            raise ValueError(f"Could not read the swara '{tok}'")
    if num is not None:
        if up not in _TABLES or num not in _TABLES[up]:
            raise ValueError(f"'{tok}' is not a swarasthana")
        pc = _TABLES[up][num]
    elif letter in _KOMAL_LOWER and not syl:
        pc = _KOMAL_LOWER[letter]
    else:
        pc = _PLAIN[up] - (1 if komal and up in "RGDN" else 0) + (1 if tivra and up == "M" else 0)
    return pc + 12 * octave


def parse_swaras(text: str) -> list[int]:
    """Parse swara text into semitones above Sa.

    Understands Carnatic numbers (R1 G3 M2 D1 N3), Hindustani komal as lower case (r g d n) or a
    "_" / "(k)" suffix, tivra Ma as M' / M# / M(t), syllables (Sa Ri Ga Ma Pa Dha Ni), a leading "."
    for the lower octave and a trailing "'" for the upper octave (S'). Separators: spaces, commas, |.
    """
    return [parse_swara(tok) for tok in re.split(r"[\s,;|\-]+", text.strip()) if tok]


def custom_scale(text: str) -> Scale:
    """A custom raga from text: 'arohanam / avarohanam' (either part optional)."""
    parts = text.split("/")
    aro = parse_swaras(parts[0]) if parts[0].strip() else []
    ava = parse_swaras(parts[1]) if len(parts) > 1 and parts[1].strip() else []
    pcs = tuple(sorted({p % 12 for p in aro + ava} | {0}))
    if len(pcs) < 2:
        raise ValueError("Please enter at least two swaras")
    return Scale(key="custom", name="Custom raga", kind="custom", pcs=pcs, arohanam=tuple(aro),
                 avarohanam=tuple(ava))


# ---------------------------------------------------------------- suggestions


@dataclass(frozen=True)
class Suggestion:
    pcs: tuple[int, ...]
    score: float
    names: list[str]  # all scales with exactly these notes
    keys: list[str]

    def to_dict(self) -> dict[str, object]:
        return {"pcs": list(self.pcs), "score": round(self.score, 3), "names": self.names, "keys": self.keys}


def pc_weights(notes: Iterable[tuple[int, float]]) -> list[float]:
    """Duration-weighted pitch-class histogram (normalised) from (semitone above Sa, seconds) pairs."""
    w = [0.0] * 12
    for semi, dur in notes:
        w[semi % 12] += max(dur, 0.0)
    total = sum(w) or 1.0
    return [x / total for x in w]


def suggest_scales(weights: Sequence[float], tradition: str = "both", top: int = 5,
                   unused_penalty: float = 0.35, min_used: float = 0.015) -> list[Suggestion]:
    """Rank candidate scales by how well they fit the sung notes.

    score = share of singing time on the scale's notes − penalty × share of the scale's notes that were
    (almost) never sung. Scales with the same notes are merged (e.g. Mela 29 = Bilaval thaat).
    """
    groups: dict[tuple[int, ...], list[Scale]] = {}
    for s in all_scales():
        if tradition != "both" and s.tradition not in (tradition, "both"):
            continue
        groups.setdefault(s.pcs, []).append(s)
    res = []
    for pcs, scales in groups.items():
        covered = sum(weights[p] for p in pcs)
        unused = sum(1 for p in pcs if weights[p] < min_used) / len(pcs)
        res.append(Suggestion(pcs=pcs, score=covered - unused_penalty * unused,
                              names=[_display(s) for s in scales], keys=[s.key for s in scales]))
    res.sort(key=lambda x: (-round(x.score, 3), len(x.pcs), -len(x.names)))
    return res[:top]


def _display(s: Scale) -> str:
    if s.kind == "melakarta":
        return f"{s.name} (Mela {s.key.split(':')[1]})"
    return s.name
