"""Swara naming (pure functions): pitch → swara with variant markers, octave, and script.

Variant markers are kept in every script:
- Carnatic: swarasthana number (R1, G3, …), chosen to fit the raga (e.g. pitch 2 is G1 in Kanakangi).
- Hindustani: komal = underline, tivra Ma = a mark after the letter (Devanagari ॑, other scripts ').
Octaves: the UI and PDF draw real dots (below = mandra, above = tara). In plain text the dot is written
after the letter: "." for mandra, "˙" for tara (one per octave).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

SCRIPTS = ["latin", "devanagari", "malayalam", "tamil", "kannada", "telugu"]
SCRIPT_LABELS = {"latin": "English letters", "devanagari": "देवनागरी", "malayalam": "മലയാളം", "tamil": "தமிழ்",
                 "kannada": "ಕನ್ನಡ", "telugu": "తెలుగు"}

# Letter forms for S R G M P D N
LETTERS: dict[str, dict[str, list[str]]] = {
    "latin": {"carnatic": list("SRGMPDN"), "hindustani": list("SRGMPDN")},
    "devanagari": {"carnatic": ["स", "रि", "ग", "म", "प", "ध", "नि"],
                   "hindustani": ["सा", "रे", "ग", "म", "प", "ध", "नि"]},
    "malayalam": {"carnatic": ["സ", "രി", "ഗ", "മ", "പ", "ധ", "നി"]},
    "tamil": {"carnatic": ["ஸ", "ரி", "க", "ம", "ப", "த", "நி"]},
    "kannada": {"carnatic": ["ಸ", "ರಿ", "ಗ", "ಮ", "ಪ", "ಧ", "ನಿ"]},
    "telugu": {"carnatic": ["స", "రి", "గ", "మ", "ప", "ధ", "ని"]},
}
FULL_NAMES = {
    "carnatic": ["Sa", "Ri", "Ga", "Ma", "Pa", "Da", "Ni"],
    "hindustani": ["Sa", "Re", "Ga", "Ma", "Pa", "Dha", "Ni"],
}
PROLONG = {"carnatic": ",", "hindustani": "-"}
REST = "_"
ORNAMENT_MARK = "~"
COMBINING_UNDERLINE = "\u0332"
MANDRA_TEXT, TARA_TEXT = ".", "˙"

# Default Carnatic names per pitch class: (letter index, number)
_CARNATIC_DEFAULT = [(0, None), (1, 1), (1, 2), (2, 2), (2, 3), (3, 1), (3, 2), (4, None), (5, 1), (5, 2),
                     (6, 2), (6, 3)]
# Hindustani: (letter index, komal, tivra)
_HINDUSTANI = [(0, False, False), (1, True, False), (1, False, False), (2, True, False), (2, False, False),
               (3, False, False), (3, False, True), (4, False, False), (5, True, False), (5, False, False),
               (6, True, False), (6, False, False)]


@dataclass(frozen=True)
class Swara:
    letter: int  # 0..6 = S R G M P D N
    octave: int  # 0 = madhya, -1 = mandra, +1 = tara
    number: int | None = None  # Carnatic variant number
    komal: bool = False  # Hindustani
    tivra: bool = False  # Hindustani
    ornament: bool = False  # gamaka / meend (~)
    short: bool = False

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def carnatic_variant(pc: int, scale_pcs: tuple[int, ...] | None = None,
                     variants: dict[str, int] | None = None) -> tuple[int, int | None]:
    """(letter index, number) for a pitch class, using the raga's own names where they are ambiguous."""
    pc %= 12
    if variants:
        from app.transcription.ragas import D, G, M, N, R

        for letter, name, table in ((1, "R", R), (2, "G", G), (3, "M", M), (5, "D", D), (6, "N", N)):
            if table.get(variants.get(name, 0)) == pc:
                return letter, variants[name]
    s = set(scale_pcs or ())
    if pc == 2 and {1, 2} <= s:
        return 2, 1  # G1 (R1 G1)
    if pc == 3 and {3, 4} <= s and not ({1, 2} & s):
        return 1, 3  # R3 (R3 G3)
    if pc == 9 and {8, 9} <= s:
        return 6, 1  # N1 (D1 N1)
    if pc == 10 and {10, 11} <= s and not ({8, 9} & s):
        return 5, 3  # D3 (D3 N3)
    return _CARNATIC_DEFAULT[pc]


def to_swara(semitone: int, tradition: str, scale_pcs: tuple[int, ...] | None = None,
             variants: dict[str, int] | None = None, ornament: bool = False, short: bool = False) -> Swara:
    """Semitones above Sa (any octave) → Swara."""
    octave, pc = divmod(int(semitone), 12)
    if tradition == "carnatic":
        letter, number = carnatic_variant(pc, scale_pcs, variants)
        # R3/G1 etc. never cross the octave; letters only depend on pc
        return Swara(letter=letter, octave=octave, number=number, ornament=ornament, short=short)
    letter, komal, tivra = _HINDUSTANI[pc]
    return Swara(letter=letter, octave=octave, komal=komal, tivra=tivra, ornament=ornament, short=short)


def letter_text(sw: Swara, script: str, tradition: str) -> str:
    table = LETTERS.get(script, LETTERS["latin"])
    forms = table.get(tradition) or table["carnatic"]
    return forms[sw.letter]


def variant_text(sw: Swara, script: str, show_numbers: bool = True) -> str:
    """The marker written after the letter (number or tivra mark); komal is drawn as an underline."""
    if sw.number is not None and show_numbers:
        return str(sw.number)
    if sw.tivra:
        return "\u0951" if script == "devanagari" else "'"
    return ""


def swara_text(sw: Swara, script: str = "latin", tradition: str = "carnatic", show_numbers: bool = True,
               plain: bool = True) -> str:
    """One swara as text. plain=True adds text markers for komal (combining underline) and octave dots."""
    base = letter_text(sw, script, tradition)
    if plain and sw.komal:
        base = "".join(ch + COMBINING_UNDERLINE for ch in base)
    out = base + variant_text(sw, script, show_numbers)
    if plain:
        out += (MANDRA_TEXT * -sw.octave) if sw.octave < 0 else (TARA_TEXT * sw.octave)
    if sw.ornament:
        out += ORNAMENT_MARK
    return out


def scale_names(pcs: tuple[int, ...] | list[int], tradition: str, script: str = "latin",
                variants: dict[str, int] | None = None) -> list[dict[str, object]]:
    """Grid labels for a scale (one per pitch class), used by the contour view and editors."""
    out = []
    pcset = sorted(set(int(p) % 12 for p in pcs))
    context = tuple(pcset) if len(pcset) < 12 else None  # all 12 notes: use the default names
    for pc in pcset:
        sw = to_swara(pc, tradition, context, variants)
        out.append({"pc": pc, "text": swara_text(sw, script, tradition, plain=False), "komal": sw.komal,
                    "letter": letter_text(sw, script, tradition), "variant": variant_text(sw, script),
                    "swara": sw.to_dict()})
    return out
