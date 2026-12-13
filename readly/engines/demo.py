from __future__ import annotations

import numpy as np

from .. import audio
from ..config import env_flag
from ..models import Voice, VoiceSettings
from ..text.markup import Segment
from .base import Engine

VOICES = [
    Voice("demo-f1", "demo", "Тестовий жіночий 1", "female", "високий тон", ["high"]),
    Voice("demo-f2", "demo", "Тестовий жіночий 2", "female", "середній тон", ["mid"]),
    Voice("demo-m1", "demo", "Тестовий чоловічий 1", "male", "низький тон", ["low"]),
    Voice("demo-m2", "demo", "Тестовий чоловічий 2", "male", "середній тон", ["mid"]),
]
BASE_HZ = {"demo-f1": 260.0, "demo-f2": 220.0, "demo-m1": 110.0, "demo-m2": 140.0}


class DemoEngine(Engine):
    """Тестова система без мовлення: тони замість слів. Лише для розробки й автоматичних тестів."""

    id = "demo"
    title = "Тестова (без мовлення)"
    open_source = True
    native = {"softness", "artistry"}
    markup = {"whisper", "emotion"}
    max_chunk_chars = 300
    calls = 0

    def available(self):
        return (True, "") if env_flag("READLY_DEMO") else (False, "Тестову систему вимкнено.")

    def voices(self):
        return VOICES

    def synthesize(self, segment: Segment, voice_id: str, settings: VoiceSettings):
        DemoEngine.calls += 1
        dur = 0.06 * len(segment.text) + 0.2
        t = np.arange(int(audio.SR * dur)) / audio.SR
        f0 = BASE_HZ.get(voice_id, 180.0)
        vib = 1 + (settings.artistry / 100) * 0.08 * np.sin(2 * np.pi * 3 * t)
        amp = 0.5 * (1 - 0.6 * settings.softness / 100) * (0.3 if segment.whisper else 1.0)
        return (amp * np.sin(2 * np.pi * f0 * vib * t)).astype(np.float32)
