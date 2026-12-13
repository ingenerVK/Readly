from __future__ import annotations

import base64
import json

from .. import audio
from ..config import env
from ..models import VoiceSettings
from ..text.markup import Segment
from .base import Engine, EngineError
from .google_voices import google_voices
from .http import post


class GoogleChirpEngine(Engine):
    id = "google_chirp"
    title = "Google Chirp 3 HD"
    price_per_million = 30.0  # припущення, звірити з тарифом Google Cloud
    max_chunk_chars = 1500
    stress_style = "strip"
    native = {"speed"}
    markup = set()
    unsupported_reason = {
        "softness": "Chirp 3 HD не має параметрів подачі.",
        "artistry": "Chirp 3 HD не має параметрів подачі.",
    }

    def __init__(self):
        self.key = env("GOOGLE_TTS_API_KEY")

    def available(self):
        return (True, "") if self.key else (False, "Не задано ключ GOOGLE_TTS_API_KEY на сервері.")

    def voices(self):
        return google_voices(self.id, prefix="uk-UA-Chirp3-HD-")

    def synthesize(self, segment: Segment, voice_id: str, settings: VoiceSettings):
        body = {
            "input": {"text": segment.text},
            "voice": {"languageCode": "uk-UA", "name": voice_id},
            "audioConfig": {"audioEncoding": "LINEAR16", "speakingRate": settings.speed},
        }
        raw = post(f"https://texttospeech.googleapis.com/v1/text:synthesize?key={self.key}", json=body)
        try:
            data = base64.b64decode(json.loads(raw)["audioContent"])
        except (KeyError, ValueError) as e:
            raise EngineError("Google не повернув аудіо.") from e
        return audio.decode(data)
