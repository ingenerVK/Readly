from __future__ import annotations

import httpx

from .. import audio
from ..config import env
from ..models import Voice, VoiceSettings
from ..text.markup import Segment
from .base import Engine, EngineError, EMOTION_EN
from .http import post

# Стандартні голоси з бібліотеки ElevenLabs. Ідентифікатори й стать — моє припущення, звірити в кабінеті.
# Якщо ключ задано, каталог береться з облікового запису (стать з позначки gender).
FALLBACK_VOICES = [
    Voice("21m00Tcm4TlvDq8ikWAM", "elevenlabs", "Rachel", "female", "спокійний, рівний", ["calm", "mid"]),
    Voice("EXAVITQu4vr4xnVa1QzL", "elevenlabs", "Sarah", "female", "мʼякий, теплий", ["soft", "warm"]),
    Voice("pNInz6obpgDQGcFmaJgB", "elevenlabs", "Adam", "male", "низький, глибокий", ["low", "deep"]),
    Voice("ErXwobaYiN019PkySvjV", "elevenlabs", "Antoni", "male", "теплий, дружній", ["warm", "mid"]),
]


class ElevenLabsEngine(Engine):
    id = "elevenlabs"
    title = "ElevenLabs"
    price_per_million = 180.0  # припущення: ~0,18 $ за 1000 знаків, залежить від тарифу
    max_chunk_chars = 2500
    native = {"softness", "artistry"}
    unsupported_reason = {}

    def __init__(self):
        self.key = env("ELEVENLABS_API_KEY")
        self.model = env("ELEVENLABS_MODEL", "eleven_multilingual_v2")
        # Аудіопозначки ([whispers] тощо) працюють лише в моделях v3 (за документацією ElevenLabs).
        self.markup = {"whisper", "emotion"} if "v3" in self.model else set()
        self._voices: list[Voice] | None = None

    def available(self):
        return (True, "") if self.key else (False, "Не задано ключ ELEVENLABS_API_KEY на сервері.")

    def voices(self) -> list[Voice]:
        if self._voices is not None:
            return self._voices
        if not self.key:
            return FALLBACK_VOICES
        try:
            r = httpx.get("https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": self.key}, timeout=20)
            r.raise_for_status()
            out = []
            for v in r.json().get("voices", []):
                g = (v.get("labels") or {}).get("gender", "").lower()
                if g not in ("female", "male"):
                    continue  # Г-3: голос без позначки статі не показуємо, доки команда її не задасть
                labels = v.get("labels") or {}
                desc = ", ".join(x for x in (labels.get("description"), labels.get("accent"), labels.get("age")) if x)
                out.append(Voice(v["voice_id"], self.id, v.get("name", v["voice_id"]), g, desc, list(labels.values())))
            self._voices = out or FALLBACK_VOICES
        except httpx.HTTPError:
            return FALLBACK_VOICES
        return self._voices

    def synthesize(self, segment: Segment, voice_id: str, settings: VoiceSettings):
        soft, art = settings.softness / 100, settings.artistry / 100
        stability = min(1.0, max(0.0, 0.5 + 0.35 * soft - 0.45 * art))
        text = segment.text
        if "whisper" in self.markup and segment.whisper:
            text = "[whispers] " + text
        if "emotion" in self.markup and segment.emotion:
            text = f"[{EMOTION_EN.get(segment.emotion, segment.emotion)}] " + text
        body = {
            "text": text,
            "model_id": self.model,
            "voice_settings": {
                "stability": round(stability, 2),
                "similarity_boost": 0.75,
                "style": round(art, 2),
                "use_speaker_boost": True,
            },
        }
        data = post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=mp3_44100_128",
            headers={"xi-api-key": self.key}, json=body,
        )
        try:
            return audio.decode(data)
        except RuntimeError as e:
            raise EngineError(f"ElevenLabs повернув незрозуміле аудіо: {e}") from e
