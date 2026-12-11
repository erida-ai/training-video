"""Latin-script words: a word table (data/en_bg.tsv.gz: English word -> Bulgarian spelling of its sound), acronym
spelling, else a letter transliteration; the result goes through the Bulgarian G2P (no espeak needed)."""
import gzip
import re

from .stress_dict import DATA

_TR = [("sh", "ш"), ("ch", "ч"), ("zh", "ж"), ("ts", "ц"), ("ya", "я"), ("yu", "ю"), ("ph", "ф"), ("th", "т"), ("oo", "у"),
       ("ee", "и"), ("ck", "к"), ("qu", "кв"), ("a", "а"), ("b", "б"), ("c", "к"), ("d", "д"), ("e", "е"), ("f", "ф"),
       ("g", "г"), ("h", "х"), ("i", "и"), ("j", "дж"), ("k", "к"), ("l", "л"), ("m", "м"), ("n", "н"), ("o", "о"),
       ("p", "п"), ("q", "к"), ("r", "р"), ("s", "с"), ("t", "т"), ("u", "у"), ("v", "в"), ("w", "у"), ("x", "кс"),
       ("y", "и"), ("z", "з")]
_SPLIT = re.compile(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|(?<=[A-Za-z])(?=\d)|(?<=\d)(?=[A-Za-z])")
_EN = None


def _table():
    global _EN
    if _EN is None:
        raw = gzip.decompress((DATA / "en_bg.tsv.gz").read_bytes()).decode()
        _EN = dict(l.split("\t", 1) for l in raw.splitlines() if "\t" in l)
    return _EN


def _translit(s):
    s = s.lower()
    for a, b in _TR:
        s = s.replace(a, b)
    return s


def en_word(w, depth=0):
    from .normalize import spell_latin
    t, k = _table(), w.lower()
    if k in t:
        return t[k]
    if k.endswith("'s") and k[:-2] in t:
        return t[k[:-2]] + "с"
    if re.fullmatch(r"[A-Z]{2,5}", w):
        return spell_latin(w)
    parts = [w] if depth else _SPLIT.split(w)
    if len(parts) > 1:
        return " ".join(en_word(x, 1) for x in parts)
    return _translit(w)


def g2p_en_batch(texts, njobs=1):
    from .text import text_to_ipa
    return [text_to_ipa(" ".join(en_word(w) for w in t.split(" "))) for t in texts]
