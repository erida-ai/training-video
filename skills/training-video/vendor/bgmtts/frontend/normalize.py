"""Text normalization: numbers, dates, units, abbreviations and acronyms -> Bulgarian words."""
import functools
import re
from pathlib import Path
_ONES = {'m': ['нула', 'един', 'два', 'три', 'четири', 'пет', 'шест', 'седем', 'осем', 'девет'], 'f': ['нула', 'една', 'две', 'три', 'четири', 'пет', 'шест', 'седем', 'осем', 'девет'], 'n': ['нула', 'едно', 'две', 'три', 'четири', 'пет', 'шест', 'седем', 'осем', 'девет']}
_TEENS = ['десет', 'единайсет', 'дванайсет', 'тринайсет', 'четиринайсет', 'петнайсет', 'шестнайсет', 'седемнайсет', 'осемнайсет', 'деветнайсет']
_TENS = ['', '', 'двайсет', 'трийсет', 'четирсет', 'педесет', 'шейсет', 'седемдесет', 'осемдесет', 'деведесет']
_HUNDREDS = ['', 'сто', 'двеста', 'триста', 'четри стотин', 'пет стотин', 'шест стотин', 'седем стотин', 'осем стотин', 'девет стотин']

def _below_1000(n: int, g: str) -> list[str]:
    h, rest = divmod(n, 100)
    t, u = divmod(rest, 10)
    parts = [_HUNDREDS[h]] if h else []
    if t == 1:
        parts.append(_TEENS[u])
    else:
        if t:
            parts.append(_TENS[t])
        if u:
            parts.append(_ONES[g][u])
    return parts

def _join(parts: list[str]) -> str:
    parts = [p for p in parts if p]
    if len(parts) > 1:
        parts.insert(-1, 'и')
    return ' '.join(parts)

def cardinal(n: int, g: str='n') -> str:
    if n == 0:
        return 'нула'
    if n < 0:
        return 'минус ' + cardinal(-n, g)
    groups = []
    for size, one, many, gg in ((10 ** 9, 'един милиард', 'милиарда', 'm'), (10 ** 6, 'един милион', 'милиона', 'm'), (10 ** 3, 'хиляда', 'хиляди', 'f')):
        k, n = divmod(n, size)
        if k:
            groups.append(one if k == 1 else _join(_below_1000(k, gg)) + ' ' + many)
    low = _below_1000(n, g)
    if not low and len(groups) > 1 and ' и ' in groups[-1]:  # 1 250 000: един милион двеста и педесет хиляди (no 2nd "и")
        return ' '.join(groups)
    if groups and len(low) > 1:
        return ' '.join(groups + [_join(low)])
    return _join(groups + low)
_ORD_ONES = ['', 'първ', 'втор', 'трет', 'четвърт', 'пет', 'шест', 'седм', 'осм', 'девет']
_ORD_TEENS = ['десет', 'единайст', 'дванайст', 'тринайст', 'четиринайст', 'петнайст', 'шестнайст', 'седемнайст', 'осемнайст', 'деветнайст']
_ORD_END = {'m': 'и', 'f': 'а', 'n': 'о', 'pl': 'и'}
_ORD_TENS = ['', '', 'двайсет', 'трийсет', 'четиридесет', 'петдесет', 'шейсет', 'седемдесет', 'осемдесет', 'деветдесет']

def _ord_word(stem: str, g: str) -> str:
    end = _ORD_END[g]
    if stem == 'трет':
        return {'m': 'трети', 'f': 'трета', 'n': 'трето', 'pl': 'трети'}[g]
    return stem + end

def _decade(n: int) -> str:
    w = cardinal(n)
    if w.endswith(' стотин'):
        head, _, num = w[:-len(' стотин')].rpartition(' ')
        num = 'четири' if num == 'четри' else num
        return (head + ' ' if head else '') + num + 'стотин'
    for short, long in (('четирсет', 'четиридесет'), ('педесет', 'петдесет'), ('деведесет', 'деветдесет')):
        if w.endswith(short):
            return w[:-len(short)] + long
    return w

def ordinal(n: int, g: str='m') -> str:
    if n <= 0 or n > 9999:
        return cardinal(n)
    th, rest = divmod(n, 1000)
    h, rest = divmod(rest, 100)
    t, u = divmod(rest, 10)
    head = []
    if th:
        head.append('хиляда' if th == 1 else _ONES['f'][th] + ' хиляди')
    if rest == 0 and h == 0:
        return ('' if th == 1 else _ONES['f'][th]) + {'m': 'хиляден', 'f': 'хилядна', 'n': 'хилядно', 'pl': 'хилядни'}[g]
    if rest == 0:
        stem = {1: 'стот', 2: 'двестот', 3: 'тристот', 4: 'четиристот', 5: 'петстот', 6: 'шестстот', 7: 'седемстот', 8: 'осемстот', 9: 'деветстот'}[h]
        return _join(head + [stem + {'m': 'ен', 'f': 'на', 'n': 'но', 'pl': 'ни'}[g]])
    if h:
        head.append(_HUNDREDS[h])
    if t == 1:
        last = _ORD_TEENS[u] + _ORD_END[g]
    elif u == 0:
        last = _ORD_TENS[t] + _ORD_END[g]
    else:
        if t:
            head.append(_TENS[t])
        last = _ord_word(_ORD_ONES[u], g)
    return _join(head + [last])
_LETTER = {'А': 'а', 'Б': 'бе', 'В': 'ве', 'Г': 'ге', 'Д': 'де', 'Е': 'е', 'Ж': 'же', 'З': 'зе', 'И': 'и', 'Й': 'й', 'К': 'ка', 'Л': 'ле', 'М': 'ме', 'Н': 'не', 'О': 'о', 'П': 'пе', 'Р': 'ре', 'С': 'се', 'Т': 'те', 'У': 'у', 'Ф': 'фе', 'Х': 'ха', 'Ц': 'це', 'Ч': 'че', 'Ш': 'ше', 'Щ': 'ще', 'Ъ': 'ъ', 'Ю': 'ю', 'Я': 'я'}
_DATA = Path(__file__).resolve().parent.parent / 'data'

@functools.cache
def acronym_table(name: str) -> dict[str, str]:
    p = _DATA / name
    if not p.exists():
        return {}
    dec = str.maketrans({'ѐ': 'ѐ', 'ѝ': 'ѝ'})
    return {r[0]: r[1].translate(dec) for r in (l.rstrip('\n').split('\t') for l in p.open(encoding='utf-8')) if len(r) > 1 and (not r[0].startswith('#'))}
_ONSETS = set('б бд бл бр в вб вг вгл вгн вгр вд вдл вж вз взр вк вкл вл вм вн вп впл впр вр вс всл всм вст вт втв втр вц вч вш г гв гл гм гн гр д дв дж дз дл дн др ж жв жл жр з зв здр зл зм зн зр й к кв кл км кн кр кс л м мл мн мр н нр п пл пн пр пс пт пч р с сб сбл сбр св свл свр сг сгл сгр сд сдр ск скв скл скр сл см смр сн сп спл спр ср ст стр сф сх схв схр сц сч т тв тл тр ф фл фр х хв хвр хл хр ц цв цр ч чл чр ш шв шк шл шм шп щ щр'.split()) | {''}
_V = 'аеиоуъюя'

def readable(acr: str) -> bool:
    w = acr.lower()
    if len(w) < 3 or not any((c in _V for c in w)):
        return False
    first = re.match(f'[^{_V}]*', w).group(0)
    if first not in _ONSETS or len(re.search(f'[^{_V}]*$', w).group(0)) > 2:
        return False
    if any((len(r) > 2 for r in re.findall(f'[^{_V}]+', w[len(first):]))):
        return False
    if any((len(set(x)) < len(x) for x in re.findall(f'[{_V}]{{2,}}', w))):
        return False
    return not (len(w) == 3 and w[0] in _V and (w[1] not in _V) and (w[2] not in _V))
_LATIN_LETTER = {'A': 'ей', 'B': 'би', 'C': 'си', 'D': 'ди', 'E': 'и', 'F': 'еф', 'G': 'джи', 'H': 'ейч', 'I': 'ай', 'J': 'джей', 'K': 'кей', 'L': 'ел', 'M': 'ем', 'N': 'ен', 'O': 'о', 'P': 'пи', 'Q': 'кю', 'R': 'ар', 'S': 'ес', 'T': 'ти', 'U': 'ю', 'V': 'ви', 'W': 'да̀бълю', 'X': 'екс', 'Y': 'уа̀й', 'Z': 'зет'}
LATIN_ACRONYMS = {'OK': 'окѐй'}
LATIN_CAPS_WORDS = {'STOP', 'SALE', 'HELP', 'WOW', 'LOVE', 'GAME', 'OVER', 'FREE', 'OPEN', 'CLOSED', 'EXIT', 'BOSS', 'PUSH', 'PULL', 'YES', 'NEW', 'HELLO', 'THE', 'END', 'SORRY', 'PLEASE', 'POLICE', 'TAXI', 'HOTEL'}

def latin_readable(acr: str) -> bool:
    w = acr.lower()
    return len(w) >= 4 and sum((c in 'aeiouy' for c in w)) >= 2 and (not re.search('[^aeiouy\\d]{3}', w)) and (not re.search('\\d', w))

def spell_latin(word: str) -> str:
    m = re.fullmatch('([A-Z]+)(\\d*)', word)
    letters, digits = (m.group(1), m.group(2))
    names = [_LATIN_LETTER[c] for c in letters]
    if not digits:
        last = names[-1]
        if '̀' not in last:
            v = [i for i, c in enumerate(last) if c in 'аеиоуъюя']
            names[-1] = last[:v[-1] + 1] + '̀' + last[v[-1] + 1:]
    return ' '.join(names + ([cardinal(int(digits), 'm')] if digits else []))
_ROMAN = {'I': 1, 'V': 5, 'X': 10}
_ROMAN_RE = 'X{0,3}(?:IX|IV|V?I{0,3})'
_ROMAN_FEM = {'глава', 'част', 'книга', 'серия', 'песен', 'сцена', 'картина', 'точка', 'година', 'световна', 'олимпиада'}
_ROMAN_NEUT = {'действие', 'издание', 'поле', 'ниво', 'място'}
_ROMAN_UNIT = {'глава', 'част', 'том', 'книга', 'клас', 'действие', 'песен', 'раздел'}

def roman_value(s: str) -> int:
    v = [_ROMAN[c] for c in s]
    return sum((-x if i + 1 < len(v) and x < v[i + 1] else x for i, x in enumerate(v)))

def _roman_gender(prev: str, nxt: str) -> str:
    p, n = (prev.lower(), nxt.strip().lower())
    if p in _ROMAN_FEM or n in _ROMAN_FEM:
        return 'f'
    if p in _ROMAN_NEUT or n in _ROMAN_NEUT:
        return 'n'
    if len(n) >= 3 and n[-1] in 'ая' and (not n.startswith('век')):
        return 'f'
    return 'm'

def _expand_latin(text: str) -> str:
    text = re.sub('(?<![\\w+])[ХXIV]*Х[ХXIV]*(?![\\w+])', lambda m: m.group(0).replace('Х', 'X') if re.fullmatch(_ROMAN_RE, m.group(0).replace('Х', 'X')) and len(m.group(0)) >= 2 else m.group(0), text)

    def _rom(m):
        w, prev, nxt = (m.group(2), m.group(1) or '', m.group(3) or '')
        pw = re.findall('[А-Яа-я]+', prev)
        last = pw[-1] if pw else ''
        if len(w) == 1 and (not (re.search('(?:^|[\\s„“\\"«(])[А-Я][а-я]+\\s$', text[:m.start(2)]) or last.lower() in _ROMAN_UNIT or nxt.strip().lower() in _ROMAN_UNIT or re.match('\\s+(?:век|в\\.)', text[m.end(2):]))):
            return m.group(0)
        return (m.group(1) or '') + ordinal(roman_value(w), _roman_gender(last, nxt)) + (m.group(3) or '')
    text = re.sub(f'((?:[А-Яа-я]+\\s+)?)(?<![\\w+])(?=[IVX])({_ROMAN_RE})(?![\\w+])(\\s+[А-Яа-я]+)?', lambda m: _rom(m) if m.group(2) else m.group(0), text)

    def _acr(m):
        w = m.group(0)
        if w in LATIN_ACRONYMS:
            return LATIN_ACRONYMS[w]
        t = acronym_table('acronyms_latin.tsv').get(w)
        if t:
            return t
        if w in LATIN_CAPS_WORDS or latin_readable(w):
            return w.lower()
        return spell_latin(w)
    text = re.sub('(?<![\\w+\\-])(?:[A-Z]{2,6}\\d{0,3}|[A-Z]\\d{1,3}|WiFi)(?![\\w+])', _acr, text)
    return re.sub('(?<=[\\u0300а-я])-([A-Z])(?![\\w+])', lambda m: ' ' + spell_latin(m.group(1)), text)
_ABBR = [('\\bт\\.\\s?е\\.', 'тоест'), ('\\bт\\.\\s?нар\\.', 'така наречен'), ('\\bи\\s?т\\.\\s?н\\.', 'и така нататък'), ('\\bи\\s?др\\.', 'и други'), ('\\bпр\\.\\s?н\\.\\s?е\\.', 'преди новата ера'), ('\\bсл\\.\\s?Хр\\.', 'след Христа'), ('\\bпр\\.\\s?Хр\\.', 'преди Христа'), ('\\b[дД]-р\\b', 'доктор'), ('\\bпроф\\.', 'професор'), ('\\bдоц\\.', 'доцент'), ('\\bинж\\.', 'инженер'), ('\\bул\\.', 'улица'), ('\\bбул\\.', 'булевард'), ('\\bгр\\.', 'град'), ('\\bс\\.(?=\\s+[А-Я])', 'село'), ('\\bобл\\.', 'област'), ('\\bмлн\\.', 'милиона'), ('\\bмлрд\\.', 'милиарда'), ('\\bхил\\.', 'хиляди'), ('\\bвкл\\.', 'включително'), ('\\bнапр\\.', 'например'), ('\\bстр\\.', 'страница'), ('\\bчл\\.', 'член'), ('\\bал\\.', 'алинея'), ('\\bет\\.(?=\\s)', 'етаж'), ('\\bап\\.(?=\\s)', 'апартамент'), ('\\bбл\\.(?=\\s)', 'блок'), ('\\bвх\\.(?=\\s)', 'вход'), ('№\\s?', 'номер ')]
_M2 = ('квадратен метър', 'квадратни метра', 'm')
_KM2 = ('квадратен километър', 'квадратни километра', 'm')
_CM2 = ('квадратен сантиметър', 'квадратни сантиметра', 'm')
_M3 = ('кубичен метър', 'кубични метра', 'm')
_CM3 = ('кубичен сантиметър', 'кубични сантиметра', 'm')
_KMH = ('километър в час', 'километра в час', 'm')
_MS = ('метър в секунда', 'метра в секунда', 'm')
_GR = ('грам', 'грама', 'm')
_KW = ('киловат', 'киловата', 'm')
_KWH = ('киловатчас', 'киловатчаса', 'm')
_UNIT = {'%': ('процент', 'процента', 'm'), 'лв.': ('лев', 'лева', 'm'), 'лв': ('лев', 'лева', 'm'), '€': ('евро', 'евро', 'n'), 'евро': ('евро', 'евро', 'n'), '$': ('долар', 'долара', 'm'), 'км': ('километър', 'километра', 'm'), 'кг': ('килограм', 'килограма', 'm'), 'м': ('метър', 'метра', 'm'), 'см': ('сантиметър', 'сантиметра', 'm'), 'мм': ('милиметър', 'милиметра', 'm'), 'г.': ('година', 'години', 'f'), 'ч.': ('часа', 'часа', 'm'), 'мин.': ('минута', 'минути', 'f'), '°C': ('градус', 'градуса', 'm'), '°': ('градус', 'градуса', 'm'), 'млн.': ('милион', 'милиона', 'm'), 'млрд.': ('милиард', 'милиарда', 'm'), 'м²': _M2, 'м2': _M2, 'кв. м.': _M2, 'кв.м.': _M2, 'кв. м': _M2, 'кв.м': _M2, 'км²': _KM2, 'км2': _KM2, 'кв. км': _KM2, 'кв.км': _KM2, 'см²': _CM2, 'см2': _CM2, 'м³': _M3, 'м3': _M3, 'куб. м': _M3, 'куб.м': _M3, 'см³': _CM3, 'см3': _CM3, 'км/ч': _KMH, 'km/h': _KMH, 'м/с': _MS, 'м/сек': _MS, 'л': ('литър', 'литра', 'm'), 'мл': ('милилитър', 'милилитра', 'm'), 'гр.': _GR, 'гр': _GR, 'мг': ('милиграм', 'милиграма', 'm'), 'ха': ('хектар', 'хектара', 'm'), 'дка': ('декар', 'декара', 'm'), 'кВт': _KW, 'kW': _KW, 'кВтч': _KWH, 'kWh': _KWH, 'сек.': ('секунда', 'секунди', 'f')}
_UNIT_ALONE = {u: (_UNIT[u][0], plur) for plur, units in (('квадратни метри', ('м²', 'м2', 'кв. м.', 'кв.м.', 'кв. м', 'кв.м')), ('квадратни километри', ('км²', 'км2', 'кв. км', 'кв.км')), ('квадратни сантиметри', ('см²', 'см2')), ('кубични метри', ('м³', 'м3', 'куб. м', 'куб.м')), ('кубични сантиметри', ('см³', 'см3')), ('километри в час', ('км/ч', 'km/h')), ('метри в секунда', ('м/с', 'м/сек')), ('киловати', ('кВт', 'kW')), ('киловатчаса', ('кВтч', 'kWh'))) for u in units}
_MONTHS = ['януари', 'февруари', 'март', 'април', 'май', 'юни', 'юли', 'август', 'септември', 'октомври', 'ноември', 'декември']

@functools.lru_cache(maxsize=1)
def _known_words() -> frozenset:
    import unicodedata
    from .stress_dict import DATA
    return frozenset((unicodedata.normalize('NFC', w) for w in (DATA / 'vocab.txt').read_text(encoding='utf-8').split('\n') if w and (not w.startswith('##'))))

def _is_word(w: str) -> bool:
    return w in _known_words()

def spell_acronym(word: str) -> str:
    names = [_LETTER.get(c, c.lower()) for c in word]
    last = names[-1]
    vowels = [i for i, c in enumerate(last) if c in 'аеиоуъюя']
    if vowels:
        i = vowels[-1]
        names[-1] = last[:i + 1] + '̀' + last[i + 1:]
    return ' '.join(names)

def _num(s: str) -> int:
    return int(s.replace(' ', '').replace('\xa0', ''))

def _end_dot(m, text: str) -> str:
    return '.' if m.group(2).endswith('.') and re.match('\\s+[А-ЯA-Z]', text[m.end():]) else ''

def _frac(frac: str) -> str:
    rest = frac.lstrip('0')
    return ' '.join(['нула'] * (len(frac) - len(rest)) + ([cardinal(int(rest), 'n')] if rest else []))

def _thousands(whole: str, mark: str, frac: str) -> bool:
    return mark == '.' and len(frac) == 3 and (len(whole) <= 3) and (not whole.startswith('0'))

_CENTS = {'лв.': ('стотинка', 'стотинки', 'f'), 'лв': ('стотинка', 'стотинки', 'f'), '€': ('цент', 'цента', 'm'), 'евро': ('цент', 'цента', 'm'), '$': ('цент', 'цента', 'm')}

def _with_unit(n_txt: str, unit: str) -> str:
    sing, plur, g = _UNIT[unit]
    mo = re.fullmatch('(.+)[.,](\\d{2})', n_txt)
    if unit in _CENTS and mo and mo.group(2) != '00':
        whole, c = (_num(mo.group(1)), int(mo.group(2)))
        cs, cp, cg = _CENTS[unit]
        cents = f'{cardinal(c, cg)} {(cs if c == 1 else cp)}'
        return cents if whole == 0 else f'{cardinal(whole, g)} {(sing if whole == 1 else plur)} и {cents}'
    dec = re.fullmatch('(\\d+)([.,])(\\d+)', n_txt)
    if dec and _thousands(*dec.groups()):
        n_txt = dec.group(1) + dec.group(3)
    elif dec and (not dec.group(3).strip('0')):
        n_txt = dec.group(1)
    elif ',' in n_txt or '.' in n_txt:
        whole, frac = re.split('[.,]', n_txt, 1)
        return f"{cardinal(_num(whole), 'n')} цяло и {_frac(frac)} {plur}"
    n = _num(n_txt)
    if unit in ('млн.', 'млрд.'):
        return f"{cardinal(n, 'm')} {(sing if n == 1 else plur)}"
    return f'{cardinal(n, g)} {(sing if n == 1 else plur)}'

def _mins(mi: int) -> str:
    return ' минута' if mi == 1 else ' минути'

def _date(d: str, m: str, y: str | None) -> str:
    out = f"{ordinal(int(d), 'm')} {_MONTHS[int(m) - 1]}"
    if y:
        out += f" {ordinal(int(y), 'f')} година"
    return out
_NUM = '\\d{1,3}(?:[ \xa0]\\d{3})+|\\d+'
_PHONE = re.compile('(?<![\\w+])(\\+359|0\\d{1,3})((?:[ \\u00a0\\-/]\\d{2,4}){1,4})(?![\\w])|(?<![\\w+])(0[89]\\d{8})(?!\\w)')

def _phone_group(g: str) -> str:
    rest = g.lstrip('0')
    return ' '.join(['нула'] * (len(g) - len(rest)) + ([cardinal(int(rest), 'n')] if rest else []))

def _phone(m) -> str:
    if m.group(3):
        d = m.group(3)
        groups = [d[:4], d[4:7], d[7:]]
    else:
        groups = [m.group(1)] + re.split('[ \\u00a0\\-/]', m.group(2).strip(' \xa0-/'))
        if sum((len(g) for g in groups if not g.startswith('+'))) < 8:
            return m.group(0)
    words = ['плюс ' + cardinal(int(g[1:]), 'n') if g.startswith('+') else _phone_group(g) for g in groups]
    return ', '.join(words)
_CYR = 'А-Яа-яЀ-ЏѐѝЍ'
_CYR_V = 'аеиоуъюяАЕИОУЪЮЯ'

def _plus(text: str) -> str:
    text = re.sub(f'`(?=[{_CYR_V}])', '+', text)

    def rep(m):
        a, b = (text[m.start() - 1:m.start()], text[m.end():m.end() + 1])
        if b and b in _CYR_V and (not a or not re.match('[\\w+]', a) or re.match(f'[{_CYR}]', a)):
            return '+'
        if re.match(f'[{_CYR}]', a) or re.match(f'[{_CYR}]', b):
            return ''
        return ' плюс '
    return re.sub('\\+', rep, text)

def _expand_bg(text: str) -> str:
    text = _PHONE.sub(_phone, text)
    text = _plus(text)
    text = re.sub('\\s*=\\s*', ' равно ', text)
    text = re.sub('\\s*@\\s*', ' кльомба ', text)
    text = re.sub('#', ' диез ', text)
    text = re.sub('\\b(\\d{1,2})\\.(\\d{1,2})\\.(\\d{4})(?:\\s?(?:г\\.|год\\.))?', lambda m: _date(m.group(1), m.group(2), m.group(3)) if 1 <= int(m.group(2)) <= 12 else m.group(0), text)

    def _rdate(m):
        mon = m.group(2).replace('Х', 'X')
        if not re.fullmatch(_ROMAN_RE, mon) or not 1 <= roman_value(mon) <= 12:
            return m.group(0)
        return _date(m.group(1), str(roman_value(mon)), m.group(3))
    text = re.sub('\\b(\\d{1,2})\\.([IVXХ]{1,4})\\.(\\d{4})(?:\\s?(?:г\\.|год\\.))?', _rdate, text)
    text = re.sub('\\b(\\d{1,2})\\s+(' + '|'.join(_MONTHS) + ')(?:\\s+(\\d{4})(?:\\s?(?:г\\.|година))?)?', lambda m: f"{ordinal(int(m.group(1)), 'm')} {m.group(2)}" + (f" {ordinal(int(m.group(3)), 'f')} година" if m.group(3) else ''), text)
    _Y = '(1\\d{3}|20\\d{2})'
    text = re.sub('(?i)\\b' + _Y + '(\\s*(?:-|–|—|и|или|до)\\s*)' + _Y + '\\s?(?:г\\.|год\\.)', lambda m: f"{ordinal(int(m.group(1)), 'f')}{m.group(2)}{ordinal(int(m.group(3)), 'f')} година", text)
    text = re.sub('(?i)\\b(годин(?:и|ите)\\s+)' + _Y + '(\\s*(?:-|–|—|и|или|до)\\s*)' + _Y + '\\b', lambda m: m.group(1) + ordinal(int(m.group(2)), 'f') + m.group(3) + ordinal(int(m.group(4)), 'f'), text)
    text = re.sub('\\b(\\d{3,4})\\s?г\\.', lambda m: f"{ordinal(int(m.group(1)), 'f')} година", text)
    text = re.sub('\\b(\\d{3,4})(\\s+година)', lambda m: ordinal(int(m.group(1)), 'f') + m.group(2), text)
    text = re.sub('(?i)\\b(годин(?:а|ата|и|ите)\\s+)(\\d{3,4})\\b', lambda m: m.group(1) + ordinal(int(m.group(2)), 'f'), text)
    text = re.sub('(?i)\\b((?:през|в|във|от|до|след|преди|около|към|между)\\s+)(1\\d{3}|20\\d{2})(?=\\s*(?:[.,;:!?)\\]»“”—–]|$))', lambda m: m.group(1) + ordinal(int(m.group(2)), 'f'), text)
    text = re.sub('(?i)\\b(през\\s+)(1\\d{3}|20\\d{2})\\b(?!-)(?!\\s*(?:%|души|човека|души|километра|метра|лв|лева|евро|долара|години|часа|дни|пъти))', lambda m: m.group(1) + ordinal(int(m.group(2)), 'f'), text)
    text = re.sub('\\b(\\d{2,4})-те\\b', lambda m: _decade(int(m.group(1))) + 'те', text)
    text = re.sub('\\b(\\d{1,2}):(\\d{2})(?:\\s?ч\\.)?', lambda m, t=text: cardinal(int(m.group(1)), 'm') + (' часа' if m.group(0).endswith('ч.') else '') + (' и ' + cardinal(int(m.group(2)), 'f') + (_mins(int(m.group(2))) if m.group(0).endswith('ч.') else '') if int(m.group(2)) else '') + ('.' if m.group(0).endswith('ч.') and re.match('\\s+[А-ЯA-Z]', t[m.end():]) else ''), text)

    def _time(m, t):
        h, mi, tail = (int(m.group(1)), int(m.group(2)), m.group(3))
        if h > 24 or mi > 59:
            return m.group(0)
        if not tail.endswith('ч.'):
            return cardinal(h, 'm') + (' и ' + cardinal(mi, 'f') if mi else '') + tail
        return cardinal(h, 'm') + ' часа' + (' и ' + cardinal(mi, 'f') + _mins(mi) if mi else '') + ('.' if re.match('\\s+[А-ЯA-Z]', t[m.end():]) else '')
    text = re.sub('(?<![\\w.,])(\\d{1,2})[.,](\\d{2})(\\s?ч\\.|\\s+час(?:а|ът)\\b)', lambda m, t=text: _time(m, t), text)

    def _ord(m):
        n, suf = (int(m.group(1)), m.group(2))
        if suf in ('ния', 'ният'):
            return ordinal(n, 'pl') + suf[2:]
        g = {'ра': 'f', 'та': 'f', 'ва': 'f', 'ма': 'f', 'а': 'f', 'на': 'f', 'во': 'n', 'то': 'n', 'мо': 'n', 'ро': 'n', 'о': 'n', 'но': 'n', 'ни': 'pl'}.get(suf, 'm')
        w = ordinal(n, g)
        return w + ('я' if suf in ('ия', 'я') else 'ят' if suf in ('ият', 'ят') else '')
    text = re.sub('\\b(\\d+)-(ният|ния|ти|ви|ри|ми|ия|ият|я|ят|ра|та|ва|ма|во|то|мо|ро|ен|на|но|ни|и|а|о)\\b', _ord, text)
    units = sorted(_UNIT, key=len, reverse=True)
    unit_re = '|'.join((re.escape(u) for u in units))
    text = re.sub(f'(?<![\\w.,])((?:{_NUM})(?:[.,]\\d+)?)\\s?({unit_re})(?=[\\s.,;:!?)/]|$)', lambda m, t=text: _with_unit(m.group(1), m.group(2)) + _end_dot(m, t), text)
    text = re.sub(f'(?<![\\w.,])(€|\\$)\\s?((?:{_NUM})(?:[.,]\\d+)?)', lambda m: _with_unit(m.group(2), m.group(1)), text)
    alone_re = '|'.join((re.escape(u) for u in sorted(_UNIT_ALONE, key=len, reverse=True)))

    def _alone(m, before):
        sing, plur = _UNIT_ALONE[m.group(2)]
        if m.group(1):
            return ' на ' + sing + _end_dot(m, before)
        return (sing if re.search('(?:^|\\s)[НнЗз]а\\s+$', before[:m.start()]) else plur) + _end_dot(m, before)
    text = re.sub(f'(?:(/)\\s?|(?<![\\w.,]))({alone_re})(?=[\\s.,;:!?)/]|$)', lambda m, t=text: _alone(m, t), text)

    def _dec(m, t):
        whole, mark, frac = (m.group(1), m.group(2), m.group(3))
        if mark == '.' and len(whole) <= 2 and (len(frac) <= 2) and (1 <= int(whole) <= 31) and (1 <= int(frac) <= 12) and (t[m.end():m.end() + 1] == '.') and re.search('(?i)(?:^|\\s)на\\s+$', t[:m.start()]):
            return m.group(0)
        if _thousands(whole, mark, frac):
            return cardinal(int(whole + frac), 'n')
        return f'{cardinal(_num(whole))} цяло и {_frac(frac)}'
    text = re.sub(f'(?<![\\w.,])({_NUM})([.,])(\\d+)\\b(?![.,]\\d)', lambda m, t=text: _dec(m, t), text)
    text = re.sub(f'(?<![\\w.,])({_NUM})(?![\\w])', lambda m: cardinal(_num(m.group(1)), 'n'), text)
    for pat, rep in _ABBR:
        text = re.sub(pat, rep, text)
    text = re.sub('\\b(милиона|милиарда|хиляди|милион|милиард|хиляда)\\s?(лв\\.|лв\\b|€|\\$)', lambda m, t=text: m.group(1) + ' ' + ('долара' if m.group(2) == '$' else 'евро' if m.group(2) == '€' else 'лева') + ('.' if m.group(2) == 'лв.' and re.match('\\s+[А-ЯA-Z]', t[m.end():]) else ''), text)
    text = _expand_latin(text)

    def _acr(m):
        w = m.group(0)
        t = acronym_table('acronyms_bg.tsv').get(w)
        if t:
            return t
        if len(w) >= 4 and _is_word(w.lower()):
            return w.lower()
        return w.lower() if readable(w) else spell_acronym(w)
    text = re.sub('(?<![\\w+\\u0300\\u0301])[А-ЯЍ]{2,6}(?![\\w+\\u0300\\u0301])', _acr, text)
    return text
_SPOKEN = {'единадесет': 'единайсет', 'дванадесет': 'дванайсет', 'тринадесет': 'тринайсет', 'четиринадесет': 'четиринайсет', 'петнадесет': 'петнайсет', 'шестнадесет': 'шестнайсет', 'седемнадесет': 'седемнайсет', 'осемнадесет': 'осемнайсет', 'деветнадесет': 'деветнайсет', 'двадесет': 'двайсет', 'тридесет': 'трийсет', 'четиридесет': 'четирсет', 'петдесет': 'педесет', 'шестдесет': 'шейсет', 'деветдесет': 'деведесет', 'четиристотин': 'четри стотин', 'петстотин': 'пет стотин', 'шестстотин': 'шест стотин', 'седемстотин': 'седем стотин', 'осемстотин': 'осем стотин', 'деветстотин': 'девет стотин', 'единадесети': 'единайсти', 'единайсети': 'единайсти', 'единадесета': 'единайста', 'единайсета': 'единайста', 'единадесето': 'единайсто', 'единайсето': 'единайсто', 'единадесетия': 'единайстия', 'единайсетия': 'единайстия', 'единадесетият': 'единайстият', 'единайсетият': 'единайстият', 'единадесетата': 'единайстата', 'единайсетата': 'единайстата', 'единадесетото': 'единайстото', 'единайсетото': 'единайстото', 'единадесетите': 'единайстите', 'единайсетите': 'единайстите', 'дванадесети': 'дванайсти', 'дванайсети': 'дванайсти', 'дванадесета': 'дванайста', 'дванайсета': 'дванайста', 'дванадесето': 'дванайсто', 'дванайсето': 'дванайсто', 'дванадесетия': 'дванайстия', 'дванайсетия': 'дванайстия', 'дванадесетият': 'дванайстият', 'дванайсетият': 'дванайстият', 'дванадесетата': 'дванайстата', 'дванайсетата': 'дванайстата', 'дванадесетото': 'дванайстото', 'дванайсетото': 'дванайстото', 'дванадесетите': 'дванайстите', 'дванайсетите': 'дванайстите', 'тринадесети': 'тринайсти', 'тринайсети': 'тринайсти', 'тринадесета': 'тринайста', 'тринайсета': 'тринайста', 'тринадесето': 'тринайсто', 'тринайсето': 'тринайсто', 'тринадесетия': 'тринайстия', 'тринайсетия': 'тринайстия', 'тринадесетият': 'тринайстият', 'тринайсетият': 'тринайстият', 'тринадесетата': 'тринайстата', 'тринайсетата': 'тринайстата', 'тринадесетото': 'тринайстото', 'тринайсетото': 'тринайстото', 'тринадесетите': 'тринайстите', 'тринайсетите': 'тринайстите', 'четиринадесети': 'четиринайсти', 'четиринайсети': 'четиринайсти', 'четиринадесета': 'четиринайста', 'четиринайсета': 'четиринайста', 'четиринадесето': 'четиринайсто', 'четиринайсето': 'четиринайсто', 'четиринадесетия': 'четиринайстия', 'четиринайсетия': 'четиринайстия', 'четиринадесетият': 'четиринайстият', 'четиринайсетият': 'четиринайстият', 'четиринадесетата': 'четиринайстата', 'четиринайсетата': 'четиринайстата', 'четиринадесетото': 'четиринайстото', 'четиринайсетото': 'четиринайстото', 'четиринадесетите': 'четиринайстите', 'четиринайсетите': 'четиринайстите', 'петнадесети': 'петнайсти', 'петнайсети': 'петнайсти', 'петнадесета': 'петнайста', 'петнайсета': 'петнайста', 'петнадесето': 'петнайсто', 'петнайсето': 'петнайсто', 'петнадесетия': 'петнайстия', 'петнайсетия': 'петнайстия', 'петнадесетият': 'петнайстият', 'петнайсетият': 'петнайстият', 'петнадесетата': 'петнайстата', 'петнайсетата': 'петнайстата', 'петнадесетото': 'петнайстото', 'петнайсетото': 'петнайстото', 'петнадесетите': 'петнайстите', 'петнайсетите': 'петнайстите', 'шестнадесети': 'шестнайсти', 'шестнайсети': 'шестнайсти', 'шестнадесета': 'шестнайста', 'шестнайсета': 'шестнайста', 'шестнадесето': 'шестнайсто', 'шестнайсето': 'шестнайсто', 'шестнадесетия': 'шестнайстия', 'шестнайсетия': 'шестнайстия', 'шестнадесетият': 'шестнайстият', 'шестнайсетият': 'шестнайстият', 'шестнадесетата': 'шестнайстата', 'шестнайсетата': 'шестнайстата', 'шестнадесетото': 'шестнайстото', 'шестнайсетото': 'шестнайстото', 'шестнадесетите': 'шестнайстите', 'шестнайсетите': 'шестнайстите', 'седемнадесети': 'седемнайсти', 'седемнайсети': 'седемнайсти', 'седемнадесета': 'седемнайста', 'седемнайсета': 'седемнайста', 'седемнадесето': 'седемнайсто', 'седемнайсето': 'седемнайсто', 'седемнадесетия': 'седемнайстия', 'седемнайсетия': 'седемнайстия', 'седемнадесетият': 'седемнайстият', 'седемнайсетият': 'седемнайстият', 'седемнадесетата': 'седемнайстата', 'седемнайсетата': 'седемнайстата', 'седемнадесетото': 'седемнайстото', 'седемнайсетото': 'седемнайстото', 'седемнадесетите': 'седемнайстите', 'седемнайсетите': 'седемнайстите', 'осемнадесети': 'осемнайсти', 'осемнайсети': 'осемнайсти', 'осемнадесета': 'осемнайста', 'осемнайсета': 'осемнайста', 'осемнадесето': 'осемнайсто', 'осемнайсето': 'осемнайсто', 'осемнадесетия': 'осемнайстия', 'осемнайсетия': 'осемнайстия', 'осемнадесетият': 'осемнайстият', 'осемнайсетият': 'осемнайстият', 'осемнадесетата': 'осемнайстата', 'осемнайсетата': 'осемнайстата', 'осемнадесетото': 'осемнайстото', 'осемнайсетото': 'осемнайстото', 'осемнадесетите': 'осемнайстите', 'осемнайсетите': 'осемнайстите', 'деветнадесети': 'деветнайсти', 'деветнайсети': 'деветнайсти', 'деветнадесета': 'деветнайста', 'деветнайсета': 'деветнайста', 'деветнадесето': 'деветнайсто', 'деветнайсето': 'деветнайсто', 'деветнадесетия': 'деветнайстия', 'деветнайсетия': 'деветнайстия', 'деветнадесетият': 'деветнайстият', 'деветнайсетият': 'деветнайстият', 'деветнадесетата': 'деветнайстата', 'деветнайсетата': 'деветнайстата', 'деветнадесетото': 'деветнайстото', 'деветнайсетото': 'деветнайстото', 'деветнадесетите': 'деветнайстите', 'деветнайсетите': 'деветнайстите'}
_SPOKEN_RE = re.compile('\\b(' + '|'.join(sorted(_SPOKEN, key=len, reverse=True)) + ')\\b', re.I)

def _spoken_case(word: str, rep: str) -> str:
    if len(word) > 1 and word.isupper():
        return rep.upper()
    return rep[0].upper() + rep[1:] if word[0].isupper() else rep

def _spoken_numbers(text: str) -> str:
    return _SPOKEN_RE.sub(lambda m: _spoken_case(m.group(), _SPOKEN[m.group().lower()]), text)
_COMPOUND_RE = re.compile('(?<![\\u0400-\\u04ff\\u0300\\u0301+])[а-я]{7,}(?![\\u0400-\\u04ff\\u0300\\u0301+])')
_COMPOUND_FIRST = frozenset('много малко няколко добре после радио видео аудио фото кино авто био еко евро аеро гео термо теле турбо техно вице хидро електро микро макро нано мото моно стерео метео агро ретро псевдо крипто'.split())

def _two_syllables(w: str) -> bool:
    return sum((c in 'аеиоуъюя' for c in w)) >= 2

def _adjective_o(a: str) -> bool:
    return a[-1] == 'о' and len(a) >= 4 and _is_word(a) and _is_word(a[:-2] + 'я' if a[-2] == 'ь' else a[:-1] + 'а')

def _split_compound(m: re.Match) -> str:
    w = m.group()
    if _is_word(w):
        return w
    for i in range(len(w) - 4, 2, -1):
        a, b = (w[:i], w[i:])
        if a[-1] not in 'ое' or not _two_syllables(a) or (not _two_syllables(b)):
            continue
        if len(b) == 4 and len(a) < 5 or b == 'тата':
            continue
        if (a in _COMPOUND_FIRST or _adjective_o(a)) and _is_word(b):
            return a + ' ' + b
    return w

def _split_compounds(text: str) -> str:
    return _COMPOUND_RE.sub(_split_compound, text)
_SYMBOL_NAME = {'...': 'многоточие', '…': 'многоточие', '.': 'точка', ',': 'запетая', ':': 'двоеточие', ';': 'точка и запетая', '!': 'удивителна', '?': 'въпросителна', '-': 'тире', '–': 'тире', '—': 'тире', '(': 'отваряща скоба', ')': 'затваряща скоба', '[': 'отваряща квадратна скоба', ']': 'затваряща квадратна скоба', '{': 'отваряща фигурна скоба', '}': 'затваряща фигурна скоба', '"': 'кавички', '„': 'кавички', '“': 'кавички', '”': 'кавички', '«': 'кавички', '»': 'кавички', "'": 'апостроф', '/': 'наклонена черта', '\\': 'обратна наклонена черта', '|': 'вертикална черта', '*': 'звездичка', '&': 'амперсанд', '%': 'процент', '+': 'плюс', '=': 'равно', '#': 'диез', '@': 'кльомба', '_': 'долна черта', '~': 'тилда', '$': 'долар', '€': 'евро', '<': 'по-малко', '>': 'по-голямо', '§': 'параграф', '№': 'номер', '°': 'градус'}

def alone_text(text: str) -> str | None:
    s = text.strip()
    if not s:
        return None
    if not re.search('[^\\W_]', s):
        names = [_SYMBOL_NAME[x] for x in re.findall('\\.\\.\\.|\\S', s) if x in _SYMBOL_NAME]
        return ' '.join(names) if names else None
    core = s.strip('.,!?…:;"\'„“”«»()[] ')
    if len(core) == 1 and core.isalpha():
        up = core.upper()
        if up in _LETTER:
            return _LETTER[up]
        if up in _LATIN_LETTER:
            return _LATIN_LETTER[up]
    return None

def expand(text: str) -> str:
    parts = re.split('(\\[en\\].*?\\[/en\\])', text, flags=re.S)
    return ''.join((p if p.startswith('[en]') else _spoken_numbers(_expand_bg(_split_compounds(p))) for p in parts))
