from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Literal

Gender = Literal["female", "male"]

SPEED_MIN, SPEED_MAX, SPEED_STEP = 0.5, 2.0, 0.05


@dataclass
class VoiceSettings:
    """Єдиний формат налаштувань для всіх систем озвучки."""

    gender: Gender = "female"  # Г-1: за замовчуванням жіночий
    voice_id: str = ""
    speed: float = 1.0  # Н-1: 0,5–2,0
    timbre: int = 50  # Н-2: 0–100, 50 = без змін
    softness: int = 30  # Н-3
    artistry: int = 30  # Н-4

    def clamp(self) -> "VoiceSettings":
        self.speed = round(min(SPEED_MAX, max(SPEED_MIN, float(self.speed))) / SPEED_STEP) * SPEED_STEP
        self.speed = round(self.speed, 2)
        self.timbre = int(min(100, max(0, self.timbre)))
        self.softness = int(min(100, max(0, self.softness)))
        self.artistry = int(min(100, max(0, self.artistry)))
        if self.gender not in ("female", "male"):
            raise ValueError("Стать голосу має бути female або male")
        return self

    @property
    def semitones(self) -> float:
        """Тембр 0–100 → зсув висоти ±3 півтони."""
        return (self.timbre - 50) / 50 * 3

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Voice:
    id: str
    engine: str
    name: str
    gender: Gender
    description: str
    tags: list[str] = field(default_factory=list)  # для пошуку схожого голосу (Г-5)

    def to_dict(self) -> dict:
        return asdict(self)
