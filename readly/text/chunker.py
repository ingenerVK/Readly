"""Т-4: розбиття довгого тексту на шматки по реченнях."""
from __future__ import annotations

import re

SENTENCE_RE = re.compile(r"(?<=[.!?…»\"])\s+(?=[«\"(\-–—A-ZА-ЯІЇЄҐ0-9])|\n{2,}")


def sentences(text: str) -> list[str]:
    parts = [p.strip() for p in SENTENCE_RE.split(text.strip())]
    return [p for p in parts if p]


def chunk(text: str, max_chars: int) -> list[str]:
    chunks: list[str] = []
    cur = ""
    for s in sentences(text):
        while len(s) > max_chars:  # дуже довге речення ріжемо по комах або пробілах
            cut = max(s.rfind(", ", 0, max_chars), s.rfind("; ", 0, max_chars))
            if cut < max_chars // 3:
                cut = s.rfind(" ", 0, max_chars)
            if cut <= 0:
                cut = max_chars
            head, s = s[: cut + 1].strip(), s[cut + 1:].strip()
            if cur:
                chunks.append(cur)
                cur = ""
            chunks.append(head)
        if cur and len(cur) + 1 + len(s) > max_chars:
            chunks.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        chunks.append(cur)
    return chunks
