"""Tala notation layout (pure functions): place notes on the beat grid of a tala cycle.

Each tala beat (akshara / matra) is one tracked beat of the song, split into `subdiv` slots.
A slot holds the swara(s) that start in it, a prolongation mark ("," Carnatic, "-" Hindustani) while a
note is held, or a rest ("_"). "|" separates angas / vibhags and "||" ends the cycle.
Cycles with no singing at all (instrumental parts) are collapsed into one "gap" row.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np


@dataclass(frozen=True)
class Tala:
    key: str
    name: str
    tradition: str  # carnatic | hindustani | none
    angas: tuple[int, ...]  # beats per anga / vibhag
    marks: tuple[str, ...] = ()  # Hindustani tali/khali marks per vibhag (x = sam, 0 = khali)

    @property
    def beats(self) -> int:
        return sum(self.angas)

    def to_dict(self) -> dict[str, Any]:
        return {"key": self.key, "name": self.name, "tradition": self.tradition, "angas": list(self.angas),
                "marks": list(self.marks), "beats": self.beats}


TALAS = {t.key: t for t in [
    Tala("adi", "Adi (8)", "carnatic", (4, 2, 2)),
    Tala("rupakam", "Rupakam (6)", "carnatic", (2, 4)),
    Tala("misra_chapu", "Misra Chapu (7)", "carnatic", (3, 2, 2)),
    Tala("khanda_chapu", "Khanda Chapu (5)", "carnatic", (2, 3)),
    Tala("teentaal", "Teentaal (16)", "hindustani", (4, 4, 4, 4), ("x", "2", "0", "3")),
    Tala("ektaal", "Ektaal (12)", "hindustani", (2, 2, 2, 2, 2, 2), ("x", "0", "2", "0", "3", "4")),
    Tala("jhaptaal", "Jhaptaal (10)", "hindustani", (2, 3, 2, 3), ("x", "2", "0", "3")),
    Tala("rupak", "Rupak (7)", "hindustani", (3, 2, 2), ("0", "1", "2")),
    Tala("keherwa", "Keherwa (8)", "hindustani", (4, 4), ("x", "0")),
    Tala("dadra", "Dadra (6)", "hindustani", (3, 3), ("x", "0")),
    Tala("free4", "No tala (4 beats per group)", "none", (4, 4)),
]}


@dataclass
class Slot:
    kind: str  # "note" | "hold" | "rest"
    notes: list[int] = field(default_factory=list)  # indices into the note list (kind == "note")
    note: int | None = None  # the note being held (kind == "hold")


@dataclass
class Cycle:
    index: int
    start_s: float
    end_s: float
    angas: list[list[list[Slot]]]  # anga → beat → slots
    gap: bool = False  # an instrumental stretch collapsed into one row (no slots)


def seconds_to_beats(t: np.ndarray, beats: np.ndarray) -> np.ndarray:
    """Fractional beat number of each time, extrapolated at the ends with the median beat period."""
    period = float(np.median(np.diff(beats))) if len(beats) > 1 else 0.5
    idx = np.arange(len(beats), dtype=float)
    out = np.interp(t, beats, idx)
    out = np.where(t < beats[0], (t - beats[0]) / period, out)
    return np.where(t > beats[-1], idx[-1] + (t - beats[-1]) / period, out)


def beats_to_seconds(b: np.ndarray, beats: np.ndarray) -> np.ndarray:
    period = float(np.median(np.diff(beats))) if len(beats) > 1 else 0.5
    idx = np.arange(len(beats), dtype=float)
    out = np.interp(b, idx, beats)
    out = np.where(b < 0, beats[0] + b * period, out)
    return np.where(b > idx[-1], beats[-1] + (b - idx[-1]) * period, out)


def layout(notes: list[tuple[float, float]], beats: np.ndarray, tala: Tala, subdiv: int = 2,
           sam_shift: int = 0) -> list[Cycle]:
    """Arrange notes [(start_s, end_s)] (sorted by start) into tala cycles.

    The first cycle starts on the beat at or before the first note, moved by `sam_shift` beats (the
    user's "move the first beat" control); cycles always start at or before the first note.
    """
    if not notes or len(beats) == 0:
        return []
    starts = seconds_to_beats(np.array([n[0] for n in notes]), beats)
    ends = seconds_to_beats(np.array([n[1] for n in notes]), beats)
    cyc = tala.beats
    sam = math.floor(starts[0] + 1e-6) + sam_shift
    if sam > starts[0]:
        sam -= math.ceil((sam - starts[0]) / cyc) * cyc
    s_slot = np.floor((starts - sam) * subdiv + 0.5).astype(int)  # round half up (np.round rounds half to even)
    e_slot = np.floor((ends - sam) * subdiv + 0.5).astype(int)
    e_slot = np.maximum(e_slot, s_slot + 1)
    per_cycle = cyc * subdiv
    total = int(math.ceil(e_slot.max() / per_cycle) * per_cycle)
    slots = [Slot("rest") for _ in range(total)]
    for i, (a, b) in enumerate(zip(s_slot, e_slot, strict=True)):
        for k in range(a + 1, b):
            if slots[k].kind == "rest":
                slots[k] = Slot("hold", note=i)
    for i, a in enumerate(s_slot):
        if slots[a].kind != "note":
            slots[a] = Slot("note")
        slots[a].notes.append(i)

    cycles: list[Cycle] = []
    for c in range(total // per_cycle):
        chunk = slots[c * per_cycle:(c + 1) * per_cycle]
        t0, t1 = beats_to_seconds(np.array([sam + c * cyc, sam + (c + 1) * cyc], dtype=float), beats)
        if all(s.kind == "rest" for s in chunk):
            if cycles and cycles[-1].gap:
                cycles[-1].end_s = float(t1)
            else:
                cycles.append(Cycle(c, float(t0), float(t1), [], gap=True))
            continue
        angas, pos = [], 0
        for size in tala.angas:
            angas.append([chunk[(pos + b) * subdiv:(pos + b + 1) * subdiv] for b in range(size)])
            pos += size
        cycles.append(Cycle(c, float(t0), float(t1), angas))
    return cycles


def cycle_text(cy: Cycle, note_text: list[str], prolong: str, rest: str = "_") -> str:
    """One cycle as a line: slots separated by spaces, beats by two spaces, angas by ' | ', end ' ||'."""
    if cy.gap:
        return "( music )"

    def slot_text(s: Slot) -> str:
        if s.kind == "note":
            return "".join(note_text[i] for i in s.notes)
        return prolong if s.kind == "hold" else rest

    angas = ["  ".join(" ".join(slot_text(s) for s in beat) for beat in anga) for anga in cy.angas]
    return " | ".join(angas) + " ||"
