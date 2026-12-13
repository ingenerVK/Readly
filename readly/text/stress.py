"""Т-2: наголоси. «+» перед голосною позначає наголос; власний словник користувача."""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path

VOWELS = "аеєиіїоуюяАЕЄИІЇОУЮЯ"
ACUTE = "́"
WORD_RE = re.compile(r"[А-Яа-яІіЇїЄєҐґʼ'’+]+")


def plain(word: str) -> str:
    return word.replace("+", "").replace(ACUTE, "").lower()


def validate(word_with_stress: str) -> str:
    w = word_with_stress.strip()
    if not re.fullmatch(rf"[^\s+]*\+[{VOWELS}][^\s+]*", w):
        raise ValueError("Позначте наголос одним знаком «+» перед голосною, наприклад: зам+ок")
    return w


def to_style(text: str, style: str) -> str:
    """Перетворює «+а» у формат системи озвучки.

    plus  — залишити «+» (розуміє ukrainian-tts);
    acute — знак наголосу над голосною (а́);
    strip — прибрати.
    """
    if style == "plus":
        return text
    if style == "acute":
        return re.sub(rf"\+([{VOWELS}])", lambda m: m.group(1) + ACUTE, text)
    return re.sub(rf"\+(?=[{VOWELS}])", "", text)


class StressDictionary:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self._items: dict[str, str] = {}
        if path.exists():
            self._items = json.loads(path.read_text(encoding="utf-8"))

    def items(self) -> dict[str, str]:
        return dict(sorted(self._items.items()))

    def add(self, word_with_stress: str) -> str:
        w = validate(word_with_stress)
        with self._lock:
            self._items[plain(w)] = w.lower()
            self._save()
        return w

    def remove(self, word: str) -> None:
        with self._lock:
            self._items.pop(plain(word), None)
            self._save()

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self._items, ensure_ascii=False, indent=1), encoding="utf-8")

    def apply(self, text: str) -> str:
        if not self._items:
            return text

        def repl(m: re.Match) -> str:
            word = m.group(0)
            if "+" in word:
                return word  # користувач уже поставив наголос вручну
            found = self._items.get(plain(word))
            if not found:
                return word
            return found[0].upper() + found[1:] if word[0].isupper() else found

        return WORD_RE.sub(repl, text)
