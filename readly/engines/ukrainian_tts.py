from __future__ import annotations

import io
import threading

from .. import audio
from ..config import env_flag
from ..models import Voice, VoiceSettings
from ..text.markup import Segment
from .base import Engine, EngineError

VOICES = [
    Voice("Tetiana", "ukrainian_tts", "Тетяна", "female", "спокійний, рівний", ["calm", "mid"]),
    Voice("Lada", "ukrainian_tts", "Лада", "female", "світлий", ["bright", "high"]),
    Voice("Mykyta", "ukrainian_tts", "Микита", "male", "молодий", ["bright", "mid"]),
    Voice("Dmytro", "ukrainian_tts", "Дмитро", "male", "низький", ["low", "calm"]),
    Voice("Oleksa", "ukrainian_tts", "Олекса", "male", "рівний", ["clear", "mid"]),
]


class UkrainianTTSEngine(Engine):
    """Відкрита система robinhad/ukrainian-tts (ліцензія MIT), працює на власному сервері.
    Потрібно: pip install ukrainian-tts (тягне torch і завантажує модель при першому запуску)."""

    id = "ukrainian_tts"
    title = "ukrainian-tts (відкрита)"
    open_source = True
    price_per_million = 0.0
    max_chunk_chars = 400
    stress_style = "plus"
    native = set()
    markup = set()
    unsupported_reason = {
        "softness": "Відкрита система ukrainian-tts не має параметрів подачі.",
        "artistry": "Відкрита система ukrainian-tts не має параметрів подачі.",
    }

    def __init__(self):
        self._tts = None
        self._lock = threading.Lock()

    def available(self):
        if not env_flag("READLY_LOCAL_UKRAINIAN_TTS"):
            return False, "Відкриту систему не ввімкнено на сервері (READLY_LOCAL_UKRAINIAN_TTS=1)."
        try:
            import ukrainian_tts  # noqa: F401
        except ImportError:
            return False, "Пакет ukrainian-tts не встановлено на сервері."
        return True, ""

    def voices(self):
        return VOICES

    def synthesize(self, segment: Segment, voice_id: str, settings: VoiceSettings):
        try:
            from ukrainian_tts.tts import TTS, Stress
        except ImportError as e:
            raise EngineError("Пакет ukrainian-tts не встановлено.") from e
        with self._lock:
            if self._tts is None:
                self._tts = TTS(device="cpu")
            buf = io.BytesIO()
            self._tts.tts(segment.text, voice_id.lower(), Stress.Dictionary.value, buf)
        return audio.decode(buf.getvalue())
