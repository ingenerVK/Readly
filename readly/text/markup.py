"""Т-3 і Г-6: позначки в тексті.

Синтаксис:
  [пауза 1.5]               пауза заданої тривалості в секундах (до 10 с)
  [шепіт]…[/шепіт]          фрагмент пошепки
  [емоція радісно]…[/емоція]  емоція фрагмента (радісно, сумно, сердито, схвильовано, спокійно, здивовано)
  [голос ID]…[/голос]       фрагмент іншим голосом, ID з каталогу
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace

EMOTIONS = {"радісно", "сумно", "сердито", "схвильовано", "спокійно", "здивовано", "урочисто"}

TAG_RE = re.compile(
    r"\[(?P<close>/)?(?P<name>пауза|шепіт|емоція|голос)(?:[:\s]+(?P<arg>[^\]]*))?\]",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Segment:
    text: str = ""
    pause: float = 0.0  # якщо > 0, це пауза, а не текст
    whisper: bool = False
    emotion: str | None = None
    voice_id: str | None = None


@dataclass
class ParseResult:
    segments: list[Segment]
    warnings: list[str]


def parse(text: str) -> ParseResult:
    warnings: list[str] = []
    segments: list[Segment] = []
    state = Segment()
    stack: list[tuple[str, Segment]] = []
    pos = 0

    def flush(chunk: str) -> None:
        if chunk.strip():
            segments.append(replace(state, text=chunk))

    for m in TAG_RE.finditer(text):
        flush(text[pos:m.start()])
        pos = m.end()
        name = m.group("name").lower()
        arg = (m.group("arg") or "").strip()
        if m.group("close"):
            if stack and stack[-1][0] == name:
                state = stack.pop()[1]
            else:
                warnings.append(f"Зайва закривна позначка [/{name}] проігнорована.")
            continue
        if name == "пауза":
            try:
                sec = float(re.sub(r"[^\d.,]", "", arg).replace(",", ".") or "0.5")
            except ValueError:
                sec = 0.5
                warnings.append(f"Не вдалося прочитати тривалість паузи «{arg}», взято 0,5 с.")
            segments.append(Segment(pause=min(10.0, max(0.05, sec))))
            continue
        stack.append((name, state))
        if name == "шепіт":
            state = replace(state, whisper=True)
        elif name == "емоція":
            emo = arg.lower()
            if emo not in EMOTIONS:
                warnings.append(f"Невідома емоція «{arg}». Доступні: {', '.join(sorted(EMOTIONS))}.")
            state = replace(state, emotion=emo or None)
        elif name == "голос":
            state = replace(state, voice_id=arg or None)
    flush(text[pos:])
    for name, _ in stack:
        warnings.append(f"Позначку [{name}] не закрито; вона діє до кінця тексту.")
    return ParseResult(segments, warnings)


def strip_tags(text: str) -> str:
    return TAG_RE.sub(" ", text)
