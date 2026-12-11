"""IPA symbol set of the voice model."""
PAD = '_'
PRIMARY = 'ˈ'
SECONDARY = 'ˌ'
PUNCTUATION = ' .,!?;:-—…"\'()'
VOWELS = ['i', 'ɛ', 'a', 'ɔ', 'u', 'ɤ', 'e', 'o', 'ɪ', 'ʊ', 'æ', 'ɑ', 'ɒ', 'ʌ', 'ə', 'ɚ', 'ɜ', 'ɝ', 'ɐ', 'ᵻ']
LENGTH = 'ː'
CONSONANTS = ['p', 'b', 't', 'd', 'k', 'ɡ', 'f', 'v', 's', 'z', 'ʃ', 'ʒ', 'x', 'h', 'm', 'n', 'ŋ', 'l', 'ɫ', 'r', 'ɹ', 'ɾ', 'j', 'w', 'θ', 'ð', 'ʔ', 'ʎ', 'ɲ', 'c', 'ɟ']
PALATAL = 'ʲ'
AFFRICATES = ['ts', 'dz', 'tʃ', 'dʒ']
SYMBOLS = [PAD, PRIMARY, SECONDARY, LENGTH, PALATAL, *PUNCTUATION, *VOWELS, *CONSONANTS, *AFFRICATES]
assert len(SYMBOLS) == len(set(SYMBOLS)), 'duplicate symbols'
SYMBOL_TO_ID = {s: i for i, s in enumerate(SYMBOLS)}
_BY_LEN = sorted(SYMBOLS, key=len, reverse=True)

def tokenize(ipa: str) -> list[str]:
    out, i = ([], 0)
    while i < len(ipa):
        for s in _BY_LEN:
            if ipa.startswith(s, i):
                out.append(s)
                i += len(s)
                break
        else:
            raise ValueError(f'unknown symbol {ipa[i]!r} (U+{ord(ipa[i]):04X}) in {ipa!r}')
    return out

def is_vowel(sym: str) -> bool:
    return sym in VOWELS
