"""Bulgarian letters + stress -> IPA."""
from .symbols import PALATAL, PRIMARY
VOWEL_LETTERS = set('аеиоуъюяѝ')
_VOWEL = {'а': 'a', 'е': 'ɛ', 'и': 'i', 'ѝ': 'i', 'о': 'ɔ', 'у': 'u', 'ъ': 'ɤ', 'ю': 'u', 'я': 'a'}
_CONS = {'б': 'b', 'в': 'v', 'г': 'ɡ', 'д': 'd', 'ж': 'ʒ', 'з': 'z', 'й': 'j', 'к': 'k', 'л': 'l', 'м': 'm', 'н': 'n', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'ф': 'f', 'х': 'x', 'ц': 'ts', 'ч': 'tʃ', 'ш': 'ʃ'}
_DIGRAPHS = {'дж': 'dʒ', 'дз': 'dz'}
_DEVOICE = {'b': 'p', 'd': 't', 'ɡ': 'k', 'v': 'f', 'z': 's', 'ʒ': 'ʃ', 'dz': 'ts', 'dʒ': 'tʃ'}
_VOICE = {v: k for k, v in _DEVOICE.items()}
_VOICED_OBS = set(_DEVOICE)
_VOICELESS_OBS = set(_VOICE) | {'x'}
_OBSTRUENTS = _VOICED_OBS | _VOICELESS_OBS
_FRONT = {'ɛ', 'i'}

def vowel_count(word: str) -> int:
    return sum((ch in VOWEL_LETTERS for ch in word.lower()))

def g2p_bg(word: str, stress_idx: int | None, next_word: str | None=None) -> str:
    w = word.lower()
    if stress_idx is None and 'ѝ' in w:
        stress_idx = [c for c in w if c in VOWEL_LETTERS].index('ѝ')
    n_vowels = vowel_count(w)
    if stress_idx is not None and (not 0 <= stress_idx < n_vowels):
        raise ValueError(f'stress index {stress_idx} out of range for {word!r} ({n_vowels} vowels)')
    segs: list[list] = []
    vi = 0
    i = 0
    while i < len(w):
        ch = w[i]
        if w[i:i + 2] in _DIGRAPHS:
            segs.append([_DIGRAPHS[w[i:i + 2]], False, False, False])
            i += 2
            continue
        if ch in VOWEL_LETTERS:
            stressed = vi == stress_idx
            vi += 1
            if ch in 'юя':
                prev = segs[-1] if segs else None
                if prev is not None and (not prev[1]) and (prev[0] != 'j') and (i > 0) and (w[i - 1] != 'ь'):
                    prev[2] = True
                else:
                    segs.append(['j', False, False, False])
            segs.append([_VOWEL[ch], True, False, stressed])
        elif ch == 'ь':
            if segs and (not segs[-1][1]):
                segs[-1][2] = True
            else:
                segs.append(['j', False, False, False])
        elif ch == 'щ':
            segs.append(['ʃ', False, False, False])
            segs.append(['t', False, False, False])
        elif ch in _CONS:
            segs.append([_CONS[ch], False, False, False])
        else:
            raise ValueError(f'unexpected character {ch!r} in Bulgarian word {word!r}')
        i += 1
    nxt = None
    if next_word:
        first = next_word.lower()[:2]
        nxt = _DIGRAPHS.get(first) or _CONS.get(first[0], '')
        nxt = 'ʃ' if first[0] == 'щ' else nxt
        nxt = nxt if nxt in _OBSTRUENTS else ''
    for s in reversed(segs):
        sym = s[0]
        if not s[1] and sym in _OBSTRUENTS:
            if nxt is None or nxt in _VOICELESS_OBS:
                sym = _DEVOICE.get(sym, sym)
            elif nxt in _VOICED_OBS and nxt != 'v':
                sym = _VOICE.get(sym, sym)
            s[0] = sym
        nxt = sym if not s[1] and sym in _OBSTRUENTS else ''
    out = []
    for k, (sym, is_v, pal, stressed) in enumerate(segs):
        if is_v:
            out.append((PRIMARY if stressed else '') + sym)
            continue
        if sym == 'l' and (not pal):
            follow = segs[k + 1] if k + 1 < len(segs) else None
            if not (follow and follow[1] and (follow[0] in _FRONT)):
                sym = 'ɫ'
        out.append(sym + (PALATAL if pal else ''))
    return ''.join(out)
