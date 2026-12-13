from __future__ import annotations

from .. import audio
from ..config import env
from ..models import Voice, VoiceSettings
from ..text.markup import Segment
from .base import Engine, style_instruction
from .http import post

# OpenAI не вказує стать голосів; позначки поставлено вручну на слух (Г-3), це припущення.
VOICES = [
    Voice("coral", "openai", "Coral", "female", "теплий, дружній", ["warm", "mid"]),
    Voice("nova", "openai", "Nova", "female", "яскравий, енергійний", ["bright", "high"]),
    Voice("shimmer", "openai", "Shimmer", "female", "мʼякий, світлий", ["soft", "high"]),
    Voice("sage", "openai", "Sage", "female", "спокійний, рівний", ["calm", "mid"]),
    Voice("onyx", "openai", "Onyx", "male", "низький, глибокий", ["low", "deep"]),
    Voice("ash", "openai", "Ash", "male", "чіткий, впевнений", ["clear", "mid"]),
    Voice("echo", "openai", "Echo", "male", "спокійний, рівний", ["calm", "mid"]),
    Voice("ballad", "openai", "Ballad", "male", "мʼякий, мелодійний", ["soft", "warm"]),
]


class OpenAIEngine(Engine):
    id = "openai"
    title = "OpenAI gpt-4o-mini-tts"
    price_per_million = 15.0  # припущення: ~0,015 $ за хвилину аудіо ≈ 15 $ за 1 млн знаків
    max_chunk_chars = 1500
    native = {"softness", "artistry"}
    markup = {"whisper", "emotion"}

    def __init__(self):
        self.key = env("OPENAI_API_KEY")
        self.model = env("OPENAI_TTS_MODEL", "gpt-4o-mini-tts")

    def available(self):
        return (True, "") if self.key else (False, "Не задано ключ OPENAI_API_KEY на сервері.")

    def voices(self):
        return VOICES

    def synthesize(self, segment: Segment, voice_id: str, settings: VoiceSettings):
        data = post(
            "https://api.openai.com/v1/audio/speech",
            headers={"Authorization": f"Bearer {self.key}"},
            json={
                "model": self.model,
                "voice": voice_id,
                "input": segment.text,
                "instructions": style_instruction(settings, segment),
                "response_format": "wav",
            },
        )
        return audio.decode(data)
