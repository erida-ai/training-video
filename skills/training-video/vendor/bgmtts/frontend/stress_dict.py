"""Data folder and word normalization helpers (there is no stress dictionary: every stress comes from the model)."""
from __future__ import annotations

import unicodedata
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
VOWELS = frozenset("аеиоуъюя")
_NORM = str.maketrans({"ѐ": "е", "ѝ": "и", "`": None, "+": None})


def normalize(word: str) -> str:
    """Lowercase, fold ѐ/ѝ to е/и, drop stress marks (+, `, U+0300, U+0301)."""
    w = unicodedata.normalize("NFD", word.lower())
    w = w.replace("̀", "").replace("́", "")
    # NFD splits ѝ into и + U+0300 (dropped above) but also й into и + U+0306; recompose.
    return unicodedata.normalize("NFC", w).translate(_NORM)


def vowel_count(word: str) -> int:
    return sum(1 for c in word if c in VOWELS)
