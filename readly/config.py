import os
from pathlib import Path


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def env_flag(name: str) -> bool:
    return env(name, "0").lower() in {"1", "true", "yes", "on"}


def data_dir() -> Path:
    p = Path(env("READLY_DATA_DIR", "data"))
    p.mkdir(parents=True, exist_ok=True)
    return p


OUTPUT_SAMPLE_RATE = 44100  # НФ-7: усе аудіо приводиться до однієї частоти
TARGET_LUFS = -16.0  # Р-1
MAX_TEXT_CHARS = 500_000  # Т-4
