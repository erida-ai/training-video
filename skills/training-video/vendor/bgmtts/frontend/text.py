"""Text -> IPA symbols (Bulgarian G2P, stress marks, Latin words)."""
import functools
import random
import re
import unicodedata
from typing import Callable
from .g2p_bg import VOWEL_LETTERS, g2p_bg, vowel_count
from .g2p_en import g2p_en_batch
from .symbols import PRIMARY, PUNCTUATION, SYMBOL_TO_ID, tokenize
StressFn = Callable[[str], int | None]
ACUTE, GRAVE = ('́', '̀')
_PUNCT_MAP = {'„': '"', '“': '"', '”': '"', '«': '"', '»': '"', '‘': "'", '’': "'", '–': '—', '‐': '-', '‑': '-'}
_DECOMPOSE = {'ѝ': 'и' + GRAVE, 'Ѝ': 'И' + GRAVE, 'ѐ': 'е' + GRAVE, 'Ѐ': 'Е' + GRAVE}
_TOKEN_RE = re.compile("(?P<en_tag>\\[en\\](?P<en_body>.*?)\\[/en\\])|(?P<bg>[+Ѐ-ӿ][+Ѐ-ӿ̀́]*)|(?P<en>[A-Za-zÀ-ɏ][A-Za-zÀ-ɏ̀-ͯ]*(?:['’][A-Za-z]+)*)|(?P<num>\\d+)|(?P<space>\\s+)|(?P<other>.)", re.IGNORECASE | re.DOTALL)

class _FixedStress:

    def lookup(self, word: str) -> int | None:
        from .num_stress import NUM_STRESS
        from .stress_dict import normalize, vowel_count
        w = normalize(word)
        return NUM_STRESS.get(w, 0 if vowel_count(w) == 1 else None)

def _default_backends():
    return (_FixedStress(), None, None)

def default_stress_fn(word: str) -> int | None:
    lex, pred, name = _default_backends()
    idx = lex.lookup(word) if lex is not None else None
    if idx is None and name is not None and name.is_name(word):
        r = name.predict(word)
        idx = r[0] if r else None
    if idx is None and pred is not None:
        idx = pred(word)
    return idx

def parse_stress_marks(word: str) -> tuple[str, int | None]:
    plain: list[str] = []
    idx = None
    pending_plus = False
    n_vowels = 0

    def mark(vowel_pos: int) -> None:
        nonlocal idx
        if idx is not None:
            raise ValueError(f'more than one stress mark in {word!r}')
        idx = vowel_pos
    for ch in word:
        if ch == '+':
            if pending_plus:
                raise ValueError(f'more than one stress mark in {word!r}')
            pending_plus = True
        elif ch in (ACUTE, GRAVE):
            if not plain or plain[-1].lower() not in VOWEL_LETTERS:
                prev = plain[-1] if plain else 'start of word'
                raise ValueError(f'stress mark after non-vowel {prev!r} in {word!r}')
            mark(n_vowels - 1)
        else:
            is_vowel = ch.lower() in VOWEL_LETTERS
            if pending_plus:
                if not is_vowel:
                    raise ValueError(f"'+' must precede a vowel, found {ch!r} in {word!r}")
                mark(n_vowels)
                pending_plus = False
            plain.append(ch)
            n_vowels += is_vowel
    if pending_plus:
        raise ValueError(f"'+' must precede a vowel, found end of word in {word!r}")
    return (''.join(plain), idx)
_ONES = ['нула', 'едно', 'две', 'три', 'четири', 'пет', 'шест', 'седем', 'осем', 'девет']
_TEENS = ['десет', 'единайсет', 'дванайсет', 'тринайсет', 'четиринайсет', 'петнайсет', 'шестнайсет', 'седемнайсет', 'осемнайсет', 'деветнайсет']
_TENS = ['', '', 'двайсет', 'трийсет', 'четирсет', 'педесет', 'шейсет', 'седемдесет', 'осемдесет', 'деведесет']
_HUNDREDS = ['', 'сто', 'двеста', 'триста', 'четри стотин', 'пет стотин', 'шест стотин', 'седем стотин', 'осем стотин', 'девет стотин']

def number_to_bg(n: int) -> str:
    if n < 0 or n > 9999:
        return ' '.join((_ONES[int(d)] for d in str(n)))
    if n == 0:
        return _ONES[0]
    th, rest = divmod(n, 1000)
    h, rest = divmod(rest, 100)
    t, u = divmod(rest, 10)
    parts = []
    if th:
        parts.append('хиляда' if th == 1 else f'{_ONES[th]} хиляди')
    if h:
        parts.append(_HUNDREDS[h])
    if t == 1:
        parts.append(_TEENS[u])
    else:
        if t:
            parts.append(_TENS[t])
        if u:
            parts.append(_ONES[u])
    if len(parts) > 1:
        parts.insert(-1, 'и')
    return ' '.join(parts)

def _normalize(text: str) -> str:
    from .normalize import expand
    text = expand(unicodedata.normalize('NFC', text))
    for k, v in _DECOMPOSE.items():
        text = text.replace(k, v)
    return text

def _items(text: str, en_mode: bool=False) -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    for m in _TOKEN_RE.finditer(text):
        kind = m.lastgroup
        if kind == 'en_tag' and (not en_mode):
            items.extend(_items(m.group('en_body'), en_mode=True))
        elif en_mode and kind in ('bg', 'en', 'num'):
            items.append(('en', m.group()))
        elif kind == 'num':
            items.extend(_items(number_to_bg(int(m.group()))))
        elif kind == 'space':
            items.append(('space', ' '))
        elif kind in ('bg', 'en'):
            items.append((kind, m.group()))
        else:
            ch = _PUNCT_MAP.get(m.group(), m.group())
            items.append(('punct', ch) if ch in PUNCTUATION and ch != ' ' else ('space', ' '))
    return items
_MARK = {'acute': ACUTE, 'grave': GRAVE}

def _mark_word(word: str, idx: int | None, mark: str) -> str:
    if idx is None or mark == 'none':
        return word
    k = -1
    for i, ch in enumerate(word):
        if ch.lower() in VOWEL_LETTERS:
            k += 1
            if k == idx:
                return word[:i] + '+' + word[i:] if mark == 'plus' else word[:i + 1] + _MARK[mark] + word[i + 1:]
    return word

def _convert(text: str, stress_fn: StressFn, dropout: float=0.0, rng=None, out: str='ipa', mark: str='acute') -> str:
    items = _items(_normalize(text))
    chunks: list[list[str]] = []
    plan: list[tuple[str, object]] = []
    k = 0
    while k < len(items):
        kind, val = items[k]
        if kind == 'en':
            words = [val]
            j = k + 1
            while j + 1 < len(items) and items[j][0] == 'space' and (items[j + 1][0] == 'en'):
                words.append(items[j + 1][1])
                j += 2
            plan.append(('en', len(chunks)))
            chunks.append(words)
            k = j
            continue
        if kind == 'bg':
            raw = val
            try:
                plain, idx = parse_stress_marks(raw)
            except ValueError:
                plain, idx = (raw.replace('+', '').replace(ACUTE, '').replace(GRAVE, ''), None)
            word = plain.lower()
            n = vowel_count(word)
            nxt = items[k + 1] if k + 1 < len(items) else None
            nxt2 = items[k + 2] if k + 2 < len(items) else None
            if idx is None and n > 1:
                idx = stress_fn(plain)
                if idx is not None and (not 0 <= idx < n):
                    idx = None
                if idx is not None and dropout and ((rng or random).random() < dropout):
                    idx = None
            elif idx is None and word in ('по', 'най') and (nxt == ('punct', '-')) and nxt2 and (nxt2[0] == 'bg'):
                idx = 0
            following = None
            if n == 0 and nxt == ('space', ' ') and nxt2 and (nxt2[0] == 'bg'):
                following = nxt2[1].replace('+', '').replace(ACUTE, '').replace(GRAVE, '')
            if out == 'text':
                plan.append(('text', _mark_word(plain, idx if n > 1 or idx is not None else None, mark)))
            else:
                plan.append(('text', g2p_bg(word, idx, following)))
        else:
            plan.append(('text', val))
        k += 1
    if out == 'text':
        res = ''.join((' '.join(chunks[v]) if kind == 'en' else v for kind, v in plan))
        return unicodedata.normalize('NFC', ' '.join(res.split()))
    en_ipa = g2p_en_batch([' '.join(c) for c in chunks])
    out = ''.join((en_ipa[v] if kind == 'en' else v for kind, v in plan))
    return ' '.join(out.split())

def text_to_ipa(text: str, stress_fn: StressFn | None=None) -> str:
    return _convert(text, stress_fn or default_stress_fn)

def normalize_text(text: str, stress: bool=True, mark: str='acute', stress_fn: StressFn | None=None) -> str:
    if mark not in ('acute', 'grave', 'plus', 'none'):
        raise ValueError(f'mark must be acute/grave/plus/none, not {mark!r}')
    fn = stress_fn or default_stress_fn if stress else lambda w: None
    return _convert(text, fn, out='text', mark=mark if stress else 'none')

def text_to_ids(text: str, stress_fn: StressFn | None=None) -> list[int]:
    return [SYMBOL_TO_ID[s] for s in tokenize(text_to_ipa(text, stress_fn))]

def annotate_training_text(text: str, lexicon=None, dropout: float=0.0, rng: random.Random | None=None) -> str:
    if lexicon is None:
        lexicon = _default_backends()[0]
    fn: StressFn = lexicon.lookup if lexicon is not None else lambda w: None
    return _convert(text, fn, dropout=dropout, rng=rng)
