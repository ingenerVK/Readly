from __future__ import annotations

import base64

from .. import audio
from ..config import env
from ..models import Voice, VoiceSettings
from ..text.markup import Segment
from .base import Engine, EngineError, style_instruction
from .google_voices import google_voices
from .http import post


class GeminiEngine(Engine):
    """Gemini TTS через Gemini API. Формат запиту за документацією ai.google.dev (станом на кінець 2026).
    Підтримку української в цій системі на сторінці документації не знайдено — перевірити на слух."""

    id = "gemini"
    title = "Google Gemini TTS"
    price_per_million = 20.0  # припущення: тариф за токени, перерахувати під реальні дані
    max_chunk_chars = 1500
    native = {"softness", "artistry"}
    markup = {"whisper", "emotion"}

    def __init__(self):
        self.key = env("GEMINI_API_KEY")
        self.model = env("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts")

    def available(self):
        return (True, "") if self.key else (False, "Не задано ключ GEMINI_API_KEY на сервері.")

    def voices(self) -> list[Voice]:
        return google_voices(self.id)

    def synthesize(self, segment: Segment, voice_id: str, settings: VoiceSettings):
        body = {
            "contents": [{
                "role": "user",
                "parts": [{"text": segment.text, "speech_metadata": {"style": style_instruction(settings, segment)}}],
            }],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"voice": voice_id}},
            },
        }
        raw = post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            headers={"x-goog-api-key": self.key}, json=body,
        )
        import json

        try:
            part = json.loads(raw)["candidates"][0]["content"]["parts"][0]
            data = base64.b64decode(part.get("inlineData", part.get("inline_data"))["data"])
        except (KeyError, IndexError, TypeError, ValueError) as e:
            raise EngineError("Gemini не повернув аудіо.") from e
        if data[:4] == b"RIFF":
            return audio.decode(data)
        return audio.decode_pcm16(data, 24000)
