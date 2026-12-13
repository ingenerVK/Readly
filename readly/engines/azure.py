from __future__ import annotations

from xml.sax.saxutils import escape

from .. import audio
from ..config import env
from ..models import Voice, VoiceSettings
from ..text.markup import Segment
from .base import Engine
from .http import post

VOICES = [
    Voice("uk-UA-PolinaNeural", "azure", "Поліна", "female", "чіткий, дикторський", ["clear", "mid"]),
    Voice("uk-UA-OstapNeural", "azure", "Остап", "male", "рівний, дикторський", ["clear", "mid"]),
]


class AzureEngine(Engine):
    id = "azure"
    title = "Microsoft Azure"
    price_per_million = 15.0  # припущення, звірити з тарифом Azure
    max_chunk_chars = 2000
    stress_style = "strip"
    native = {"speed", "timbre", "softness"}
    markup = set()
    unsupported_reason = {"artistry": "Стилі мовлення Azure для української не перевірено."}

    def __init__(self):
        self.key = env("AZURE_SPEECH_KEY")
        self.region = env("AZURE_SPEECH_REGION", "westeurope")

    def available(self):
        return (True, "") if self.key else (False, "Не задано ключ AZURE_SPEECH_KEY на сервері.")

    def voices(self):
        return VOICES

    def ssml(self, segment: Segment, voice_id: str, settings: VoiceSettings) -> str:
        pitch = f"{settings.semitones:+.1f}st"
        volume = f"{-int(settings.softness * 0.4)}%"  # мʼякість: тихіше
        rate = f"{settings.speed:.2f}"
        return (
            '<speak version="1.0" xml:lang="uk-UA">'
            f'<voice name="{escape(voice_id)}"><prosody rate="{rate}" pitch="{pitch}" volume="{volume}">'
            f"{escape(segment.text)}</prosody></voice></speak>"
        )

    def synthesize(self, segment: Segment, voice_id: str, settings: VoiceSettings):
        data = post(
            f"https://{self.region}.tts.speech.microsoft.com/cognitiveservices/v1",
            headers={
                "Ocp-Apim-Subscription-Key": self.key,
                "Content-Type": "application/ssml+xml",
                "X-Microsoft-OutputFormat": "riff-24khz-16bit-mono-pcm",
                "User-Agent": "readly",
            },
            content=self.ssml(segment, voice_id, settings).encode("utf-8"),
        )
        return audio.decode(data)
