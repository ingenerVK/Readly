"""Єдиний інтерфейс систем озвучки. Кожен адаптер перекладає спільні налаштування в параметри своєї системи."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..models import Voice, VoiceSettings
from ..text.markup import Segment

SETTINGS = ("speed", "timbre", "softness", "artistry")


class EngineError(Exception):
    """Помилка системи озвучки. temporary=True означає, що є сенс повторити (НФ-4)."""

    def __init__(self, message: str, temporary: bool = False):
        super().__init__(message)
        self.temporary = temporary


@dataclass
class Capability:
    enabled: bool
    how: str  # native | postprocess | none
    reason: str = ""

    def to_dict(self) -> dict:
        return {"enabled": self.enabled, "how": self.how, "reason": self.reason}


class Engine:
    id: str = ""
    title: str = ""
    open_source: bool = False  # відкрита система на власному сервері (НФ-2)
    commercial_ok: bool = True  # НФ-6
    # Орієнтовна ціна в доларах за 1 млн знаків. Це припущення, команда має звірити з тарифом.
    price_per_million: float = 0.0
    max_chunk_chars: int = 1000
    stress_style: str = "acute"
    # Налаштування, які система виконує сама. Швидкість і тембр для решти робить обробка звуку.
    native: set[str] = set()
    markup: set[str] = set()  # whisper, emotion
    unsupported_reason: dict[str, str] = {}

    def available(self) -> tuple[bool, str]:
        return True, ""

    def voices(self) -> list[Voice]:
        raise NotImplementedError

    def capabilities(self) -> dict[str, Capability]:
        caps = {}
        for s in SETTINGS:
            if s in self.native:
                caps[s] = Capability(True, "native")
            elif s in ("speed", "timbre"):
                caps[s] = Capability(True, "postprocess")
            else:
                caps[s] = Capability(False, "none", self.unsupported_reason.get(
                    s, f"Система «{self.title}» не має керування цим параметром."))
        return caps

    def synthesize(self, segment: Segment, voice_id: str, settings: VoiceSettings) -> np.ndarray:
        """Повертає моно float32 з частотою audio.SR. Швидкість/тембр не з native не застосовувати."""
        raise NotImplementedError

    def info(self) -> dict:
        ok, why = self.available()
        return {
            "id": self.id,
            "title": self.title,
            "open_source": self.open_source,
            "available": ok,
            "unavailable_reason": why,
            "price_per_million": self.price_per_million,
            "capabilities": {k: v.to_dict() for k, v in self.capabilities().items()},
            "markup": sorted(self.markup),
        }


EMOTION_EN = {
    "радісно": "joyful", "сумно": "sad", "сердито": "angry", "схвильовано": "excited",
    "спокійно": "calm", "здивовано": "surprised", "урочисто": "solemn",
}


def style_instruction(settings: VoiceSettings, segment: Segment) -> str:
    """Для систем, що керуються текстовою інструкцією: повзунки → опис подачі.

    Шаблон стартовий, команда має підібрати його на слух; однаковість між запусками не гарантована.
    """
    parts = ["Читай українською мовою, чітко і природно."]
    s, a = settings.softness, settings.artistry
    if segment.whisper or s >= 90:
        parts.append("Говори пошепки або напівпошепки.")
    elif s >= 65:
        parts.append("Говори тихо, мʼяко і спокійно, з плавними переходами.")
    elif s >= 35:
        parts.append("Говори мʼяко і доброзичливо.")
    else:
        parts.append("Говори впевнено і чітко.")
    if a <= 15:
        parts.append("Читай рівно, як диктор новин, без емоцій.")
    elif a <= 45:
        parts.append("Додай помірну виразність.")
    elif a <= 75:
        parts.append("Читай виразно, з живими інтонаціями й паузами.")
    else:
        parts.append("Читай дуже артистично й емоційно, з яскравими інтонаційними перепадами і драматичними паузами.")
    if segment.emotion:
        parts.append(f"Емоція цього фрагмента: {segment.emotion}.")
    return " ".join(parts)
