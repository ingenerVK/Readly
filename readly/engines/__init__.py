from __future__ import annotations

from ..config import env_flag
from .azure import AzureEngine
from .base import Engine, EngineError
from .demo import DemoEngine
from .elevenlabs import ElevenLabsEngine
from .gemini import GeminiEngine
from .google_chirp import GoogleChirpEngine
from .openai_tts import OpenAIEngine
from .ukrainian_tts import UkrainianTTSEngine

__all__ = ["Engine", "EngineError", "build_registry"]


def build_registry() -> dict[str, Engine]:
    engines: list[Engine] = [
        ElevenLabsEngine(), GeminiEngine(), OpenAIEngine(), GoogleChirpEngine(), AzureEngine(),
        UkrainianTTSEngine(), DemoEngine(),
    ]
    if env_flag("READLY_PRIVATE_ONLY"):  # НФ-2: режим лише з відкритими системами
        engines = [e for e in engines if e.open_source]
    return {e.id: e for e in engines}
