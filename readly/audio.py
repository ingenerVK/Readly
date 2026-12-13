"""Робота зі звуком через ffmpeg: декодування, швидкість, висота, гучність, експорт."""
from __future__ import annotations

import io
import json
import math
import subprocess

import numpy as np
import soundfile as sf

from .config import OUTPUT_SAMPLE_RATE, TARGET_LUFS

SR = OUTPUT_SAMPLE_RATE


def _ffmpeg(args: list[str], data: bytes) -> bytes:
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", *args],
        input=data,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError("ffmpeg: " + proc.stderr.decode(errors="ignore")[-500:])
    return proc.stdout


def decode(data: bytes, input_format: list[str] | None = None) -> np.ndarray:
    """Будь-який звук → моно float32 з частотою SR (НФ-7)."""
    raw = _ffmpeg([*(input_format or []), "-i", "pipe:0", "-ac", "1", "-ar", str(SR), "-f", "f32le", "pipe:1"], data)
    return np.frombuffer(raw, dtype=np.float32).copy()


def decode_pcm16(data: bytes, sample_rate: int) -> np.ndarray:
    return decode(data, ["-f", "s16le", "-ar", str(sample_rate), "-ac", "1"])


def _filter(samples: np.ndarray, af: str) -> np.ndarray:
    raw = _ffmpeg(
        ["-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "pipe:0", "-af", af, "-ar", str(SR), "-f", "f32le", "pipe:1"],
        samples.astype(np.float32).tobytes(),
    )
    return np.frombuffer(raw, dtype=np.float32).copy()


def _atempo_chain(factor: float) -> str:
    parts = []
    while factor > 2.0:
        parts.append("atempo=2.0")
        factor /= 2.0
    while factor < 0.5:
        parts.append("atempo=0.5")
        factor /= 0.5
    parts.append(f"atempo={factor:.5f}")
    return ",".join(parts)


def change_speed(samples: np.ndarray, factor: float) -> np.ndarray:
    """Н-1: змінює темп без зміни висоти голосу."""
    if abs(factor - 1.0) < 1e-3 or samples.size == 0:
        return samples
    return _filter(samples, _atempo_chain(factor))


def shift_pitch(samples: np.ndarray, semitones: float) -> np.ndarray:
    """Н-2: зсув висоти без зміни тривалості."""
    if abs(semitones) < 0.05 or samples.size == 0:
        return samples
    ratio = 2 ** (semitones / 12)
    af = f"asetrate={SR * ratio:.3f},aresample={SR},{_atempo_chain(1 / ratio)}"
    return _filter(samples, af)


def silence(seconds: float) -> np.ndarray:
    return np.zeros(int(SR * max(0.0, seconds)), dtype=np.float32)


def trim_and_fade(samples: np.ndarray, fade_ms: float = 8.0, threshold: float = 0.003) -> np.ndarray:
    """Обрізає тишу на краях і робить короткі згасання, щоб на стиках не було клацань (Т-4)."""
    if samples.size == 0:
        return samples
    idx = np.where(np.abs(samples) > threshold)[0]
    if idx.size:
        pad = int(SR * 0.02)
        samples = samples[max(0, idx[0] - pad): min(samples.size, idx[-1] + pad)]
    n = min(int(SR * fade_ms / 1000), samples.size // 2)
    if n > 0:
        ramp = np.linspace(0.0, 1.0, n, dtype=np.float32)
        samples = samples.copy()
        samples[:n] *= ramp
        samples[-n:] *= ramp[::-1]
    return samples


def concat(parts: list[np.ndarray], gap_seconds: float = 0.25) -> np.ndarray:
    out: list[np.ndarray] = []
    for i, p in enumerate(parts):
        if i and gap_seconds > 0:
            out.append(silence(gap_seconds))
        out.append(p.astype(np.float32))
    return np.concatenate(out) if out else np.zeros(0, dtype=np.float32)


def _loudnorm_report(stderr: bytes) -> dict:
    """Звіт loudnorm із виводу ffmpeg. Нові версії ffmpeg пишуть після JSON ще рядки, тож беремо лише блок {…}."""
    text = stderr.decode(errors="ignore")
    start = text.rfind("{")
    end = text.find("}", start)
    if start < 0 or end < 0:
        raise ValueError("ffmpeg не повернув звіт loudnorm")
    return json.loads(text[start:end + 1])


def measure_lufs(samples: np.ndarray) -> float:
    """Вимір інтегральної гучності (для перевірки Р-1)."""
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "pipe:0",
         "-af", f"loudnorm=I={TARGET_LUFS}:print_format=json", "-f", "null", "-"],
        input=samples.astype(np.float32).tobytes(), capture_output=True, check=False,
    )
    try:
        return float(_loudnorm_report(proc.stderr)["input_i"])
    except (ValueError, KeyError):
        return float("nan")


def normalize_loudness(samples: np.ndarray) -> np.ndarray:
    """Р-1: вирівнює гучність до TARGET_LUFS (двопрохідний loudnorm)."""
    if samples.size < SR // 2:
        return samples
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "pipe:0",
         "-af", f"loudnorm=I={TARGET_LUFS}:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
        input=samples.astype(np.float32).tobytes(), capture_output=True, check=False,
    )
    try:
        m = _loudnorm_report(proc.stderr)
        af = (
            f"loudnorm=I={TARGET_LUFS}:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}"
            f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true"
        )
        if any(math.isinf(float(m[k])) for k in ("input_i", "input_tp")):
            return samples
    except (ValueError, KeyError):
        af = f"loudnorm=I={TARGET_LUFS}:TP=-1.5:LRA=11"
    return _filter(samples, af)


def to_wav(samples: np.ndarray) -> bytes:
    buf = io.BytesIO()
    sf.write(buf, samples, SR, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def to_mp3(samples: np.ndarray, bitrate: str = "192k") -> bytes:
    return _ffmpeg(
        ["-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "pipe:0", "-codec:a", "libmp3lame", "-b:a", bitrate, "-f", "mp3", "pipe:1"],
        samples.astype(np.float32).tobytes(),
    )


def duration(samples: np.ndarray) -> float:
    return samples.size / SR
