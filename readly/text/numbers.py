"""Т-1: числа, дати, час, скорочення й одиниці виміру словами."""
from __future__ import annotations

import re

from num2words import num2words

MONTHS_GEN = [
    "січня", "лютого", "березня", "квітня", "травня", "червня",
    "липня", "серпня", "вересня", "жовтня", "листопада", "грудня",
]

# одиниця → (1, 2–4, 5+, жіночий рід)
UNITS: dict[str, tuple[str, str, str, bool]] = {
    "км/год": ("кілометр на годину", "кілометри на годину", "кілометрів на годину", False),
    "км": ("кілометр", "кілометри", "кілометрів", False),
    "см": ("сантиметр", "сантиметри", "сантиметрів", False),
    "мм": ("міліметр", "міліметри", "міліметрів", False),
    "м": ("метр", "метри", "метрів", False),
    "кг": ("кілограм", "кілограми", "кілограмів", False),
    "г": ("грам", "грами", "грамів", False),
    "т": ("тонна", "тонни", "тонн", True),
    "л": ("літр", "літри", "літрів", False),
    "мл": ("мілілітр", "мілілітри", "мілілітрів", False),
    "грн": ("гривня", "гривні", "гривень", True),
    "тис.": ("тисяча", "тисячі", "тисяч", True),
    "млн": ("мільйон", "мільйони", "мільйонів", False),
    "млрд": ("мільярд", "мільярди", "мільярдів", False),
    "%": ("відсоток", "відсотки", "відсотків", False),
    "°C": ("градус Цельсія", "градуси Цельсія", "градусів Цельсія", False),
    "°": ("градус", "градуси", "градусів", False),
    "хв": ("хвилина", "хвилини", "хвилин", True),
    "год": ("година", "години", "годин", True),
    "сек": ("секунда", "секунди", "секунд", True),
    "$": ("долар", "долари", "доларів", False),
    "€": ("євро", "євро", "євро", False),
}
PREFIX_CURRENCY = {"$": "$", "€": "€", "₴": "грн"}

ABBREVIATIONS: dict[str, str] = {
    "ЗСУ": "Зе-Ес-У",
    "СБУ": "Ес-Бе-У",
    "США": "Се-Ше-А",
    "ЄС": "Є-Ес",
    "ООН": "О-О-Н",
    "ВВП": "Ве-Ве-Пе",
    "ШІ": "Ше-І",
    "і т. д.": "і так далі",
    "і т.д.": "і так далі",
    "і т. п.": "і тому подібне",
    "у т. ч.": "у тому числі",
    "напр.": "наприклад",
    "див.": "дивись",
    "вул.": "вулиця",
    "м.": "місто",
    "обл.": "область",
    "ім.": "імені",
}

L = "а-яіїєґʼ'a-z"


def plural(n: int, forms: tuple[str, str, str]) -> str:
    n = abs(n)
    if n % 10 == 1 and n % 100 != 11:
        return forms[0]
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return forms[1]
    return forms[2]


def cardinal(n: int, feminine: bool = False) -> str:
    words = num2words(n, lang="uk").split()
    if feminine and words:
        last = words[-1]
        if last == "один":
            words[-1] = "одна"
        elif last == "два":
            words[-1] = "дві"
    return " ".join(words)


_HARD = {"m": "ий", "f": "а", "n": "е", "gen_m": "ого", "loc_m": "ому", "loc_f": "ій", "gen_f": "ої"}
_SOFT = {"m": "ій", "f": "я", "n": "є", "gen_m": "ього", "loc_m": "ьому", "loc_f": "ій", "gen_f": "ьої"}


def ordinal(n: int, form: str = "m") -> str:
    words = num2words(n, lang="uk", to="ordinal").split()
    if words[:2] == ["одна", "тисяча"] and len(words) > 2:
        words = words[1:]  # «тисяча дев'ятсот…», а не «одна тисяча…»
    last = words[-1]
    if last.endswith("ій"):
        words[-1] = last[:-2] + _SOFT[form]
    elif last.endswith("ий"):
        words[-1] = last[:-2] + _HARD[form]
    return " ".join(words)


def decimal(s: str) -> str:
    s = s.replace(",", ".")
    whole, frac = s.split(".")
    frac_words = " ".join(num2words(int(d), lang="uk") for d in frac) if frac.startswith("0") else num2words(int(frac), lang="uk")
    return f"{num2words(int(whole), lang='uk')} кома {frac_words}"


def _num_value(s: str) -> int:
    return int(re.sub(r"[\s ]", "", s))


def _year(y: int, case: str) -> str:
    return ordinal(y, {"року": "gen_m", "р.": "gen_m", "році": "loc_m", "рік": "m"}.get(case, "gen_m"))


def normalize(text: str) -> str:
    # Скорочення (довші першими)
    for abbr in sorted(ABBREVIATIONS, key=len, reverse=True):
        pattern = re.escape(abbr)
        if abbr[-1].isalpha():
            pattern += rf"(?![{L}])"
        text = re.sub(rf"(?<![{L}]){pattern}", ABBREVIATIONS[abbr], text, flags=0)

    # Дата 13.12.2026
    def _date(m: re.Match) -> str:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if not (1 <= d <= 31 and 1 <= mo <= 12):
            return m.group(0)
        tail = m.group(4) or ""
        return f"{ordinal(d, 'gen_m')} {MONTHS_GEN[mo - 1]} {_year(y, 'року')} року" + (" " if tail else "")

    text = re.sub(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})(\s*(?:р\.|року))?", _date, text)

    # 13 грудня
    months = "|".join(MONTHS_GEN)
    text = re.sub(rf"\b(\d{{1,2}})\s+({months})", lambda m: f"{ordinal(int(m.group(1)), 'gen_m')} {m.group(2)}", text)

    # 2026 року / р. / році / рік
    def _year_m(m: re.Match) -> str:
        case = m.group(2)
        word = {"р.": "року"}.get(case, case)
        end = "." if case == "р." and m.group(3) is not None else ""
        return f"{_year(int(m.group(1)), case)} {word}{end}"

    text = re.sub(rf"\b(\d{{3,4}})\s*(року|році|рік|р\.)(?![{L}])(?=(\s+[А-ЯІЇЄҐ]|\s*$))?", _year_m, text)

    # Час: о 14:30 / 14:30
    def _time(m: re.Match) -> str:
        prep, h, mi = m.group(1), int(m.group(2)), int(m.group(3))
        if h > 24 or mi > 59:
            return m.group(0)
        hour = ordinal(h, "loc_f" if prep else "f") if h else "нуль"
        minutes = "" if mi == 0 else (" нуль " + cardinal(mi, True) if mi < 10 else " " + cardinal(mi, True))
        return (prep + " " if prep else "") + hour + minutes

    text = re.sub(r"\b(о|об)?\s*\b(\d{1,2}):(\d{2})\b", _time, text)

    # Валюта перед числом: $100, ₴50
    for sym, unit in PREFIX_CURRENCY.items():
        text = re.sub(rf"{re.escape(sym)}\s?(\d[\d\s ]*\d|\d)", lambda m, u=unit: f"{m.group(1)} {u}", text)

    # Число + одиниця
    units = sorted(UNITS, key=len, reverse=True)
    unit_re = "|".join(re.escape(u) + (rf"(?![{L}])" if u[-1].isalpha() or u[-1] == "." else "") for u in units)

    def _unit(m: re.Match) -> str:
        num, unit = m.group(1), m.group(2)
        f1, f2, f5, fem = UNITS[unit]
        if re.search(r"[.,]\d", num):
            return f"{decimal(num)} {f2 if unit in ('€',) else _genitive_sg(f1, f2, f5)}"
        n = _num_value(num)
        return f"{cardinal(n, fem)} {plural(n, (f1, f2, f5))}"

    text = re.sub(rf"(\d+(?:[.,]\d+)?|\d{{1,3}}(?:[\s ]\d{{3}})+)\s?({unit_re})", _unit, text)

    # Десяткові дроби
    text = re.sub(r"\b\d+[.,]\d+\b", lambda m: decimal(m.group(0)), text)
    # Числа з пробілами-розділювачами тисяч: 10 000
    text = re.sub(r"\b\d{1,3}(?:[  ]\d{3})+\b", lambda m: cardinal(_num_value(m.group(0))), text)
    # Решта цілих чисел
    text = re.sub(r"\b\d+\b", lambda m: cardinal(int(m.group(0))), text)
    return re.sub(r"[ \t]{2,}", " ", text)


def _genitive_sg(f1: str, f2: str, f5: str) -> str:
    # Для дробів: «три кома п'ять кілометра» — родовий однини.
    special = {"гривня": "гривні", "тонна": "тонни", "хвилина": "хвилини", "година": "години", "секунда": "секунди",
               "тисяча": "тисячі", "градус Цельсія": "градуса Цельсія", "відсоток": "відсотка",
               "кілометр на годину": "кілометра на годину"}
    return special.get(f1, f1 + "а")
