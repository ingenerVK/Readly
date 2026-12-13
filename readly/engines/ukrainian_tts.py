from __future__ import annotations

import functools
import importlib.util
import io
import threading
from pathlib import Path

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


def _import_tts():
    """Імпорт ukrainian_tts без звернення до інтернету, якщо мовні ресурси вже завантажено.

    Пакет під час імпорту викликає stanza.download("uk"), а той щоразу тягне з GitHub список ресурсів,
    тож без мережі імпорт падає. Коли ресурси вже лежать локально, просимо stanza не оновлювати список.
    Перший запуск (ресурсів ще немає) і далі потребує інтернету один раз."""
    import stanza
    from stanza.resources.common import DEFAULT_MODEL_DIR

    resources = Path(DEFAULT_MODEL_DIR)
    original = stanza.download
    if (resources / "resources.json").exists() and (resources / "uk").is_dir():
        stanza.download = functools.partial(original, download_json=False)
    try:
        from ukrainian_tts.tts import TTS, Stress
    finally:
        stanza.download = original
    return TTS, Stress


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
        # Лише перевіряємо наявність пакета: сам імпорт важкий і завантажує мовні ресурси
        if importlib.util.find_spec("ukrainian_tts") is None:
            return False, "Пакет ukrainian-tts не встановлено на сервері."
        return True, ""

    def voices(self):
        return VOICES

    def synthesize(self, segment: Segment, voice_id: str, settings: VoiceSettings):
        try:
            TTS, Stress = _import_tts()
        except ImportError as e:
            raise EngineError("Пакет ukrainian-tts не встановлено.") from e
        with self._lock:
            if self._tts is None:
                # Модель лягає в теку запуску: її config.yaml посилається на feats_stats.npz відносним шляхом,
                # тож інша тека через cache_folder не працює
                self._tts = TTS(device="cpu")
            buf = io.BytesIO()
            self._tts.tts(segment.text, voice_id.lower(), Stress.Dictionary.value, buf)
        return audio.decode(buf.getvalue())
