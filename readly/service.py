"""Основний конвеєр: текст → позначки → нормалізація → наголоси → шматки → система озвучки → обробка звуку."""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field, replace
from typing import Callable

import numpy as np

from . import audio
from .cache import ChunkCache
from .config import MAX_TEXT_CHARS, data_dir, env
from .engines import Engine, EngineError, build_registry
from .models import Voice, VoiceSettings
from .storage import Presets, Usage
from .text import chunker, markup, numbers, stress

log = logging.getLogger("readly")  # НФ-2: у журнал ніколи не пишемо текст користувача

SAMPLE_PHRASE = "Привіт! Так звучить мій голос. Сьогодні чудовий день, щоб послухати гарну історію."
RETRIES = 3
SENTENCE_GAP = 0.18


class Cancelled(Exception):
    pass


class LimitExceeded(Exception):
    pass


@dataclass
class Plan:
    """Підготовлений до озвучення текст."""

    items: list[tuple[markup.Segment, str]] = field(default_factory=list)  # (атрибути, шматок) або пауза
    warnings: list[str] = field(default_factory=list)
    chars: int = 0

    @property
    def total(self) -> int:
        return len(self.items)


class Service:
    def __init__(self, root=None):
        root = root or data_dir()
        self.engines: dict[str, Engine] = build_registry()
        self.cache = ChunkCache(root / "cache")
        self.dictionary = stress.StressDictionary(root / "dictionary.json")
        self.presets = Presets(root / "presets.json")
        self.usage = Usage(root / "usage.json")
        self.char_limit = int(env("READLY_USER_CHAR_LIMIT", "0") or 0)
        self.retry_delay = 1.0

    # ---------- голоси ----------
    def engine(self, engine_id: str) -> Engine:
        if engine_id not in self.engines:
            raise ValueError(f"Невідома система озвучки: {engine_id}")
        return self.engines[engine_id]

    def voices(self, engine_id: str, gender: str | None = None) -> list[Voice]:
        vs = self.engine(engine_id).voices()
        return [v for v in vs if gender is None or v.gender == gender]

    def find_voice(self, engine_id: str, voice_id: str) -> Voice | None:
        return next((v for v in self.engine(engine_id).voices() if v.id == voice_id), None)

    def similar_voice(self, target_engine: str, gender: str, like: Voice | None = None) -> Voice | None:
        """Г-5: найближчий за звучанням голос тієї самої статі в іншій системі."""
        candidates = self.voices(target_engine, gender)
        if not candidates:
            return None
        if like is None:
            return candidates[0]
        want = set(like.tags)
        return max(candidates, key=lambda v: len(want & set(v.tags)))

    # ---------- підготовка тексту ----------
    def plan(self, text: str, engine_id: str, voice_id: str) -> Plan:
        eng = self.engine(engine_id)
        if len(text) > MAX_TEXT_CHARS:
            raise ValueError(f"Текст довший за {MAX_TEXT_CHARS:,} знаків.".replace(",", " "))
        parsed = markup.parse(text)
        plan = Plan(warnings=list(parsed.warnings))
        warned: set[str] = set()
        for seg in parsed.segments:
            if seg.pause:
                plan.items.append((seg, ""))
                continue
            if seg.whisper and "whisper" not in eng.markup and "whisper" not in warned:
                warned.add("whisper")
                plan.warnings.append(f"Система «{eng.title}» не підтримує шепіт; позначку проігноровано.")
            if seg.emotion and "emotion" not in eng.markup and "emotion" not in warned:
                warned.add("emotion")
                plan.warnings.append(f"Система «{eng.title}» не підтримує емоції; позначку проігноровано.")
            if seg.voice_id and not self.find_voice(engine_id, seg.voice_id):
                plan.warnings.append(f"Голос «{seg.voice_id}» не знайдено в системі «{eng.title}»; використано основний.")
                seg = replace(seg, voice_id=None)
            body = numbers.normalize(seg.text)
            body = self.dictionary.apply(body)
            body = stress.to_style(body, eng.stress_style)
            for piece in chunker.chunk(body, eng.max_chunk_chars):
                plan.items.append((seg, piece))
                plan.chars += len(piece)
        return plan

    def estimate(self, text: str, engine_id: str, voice_id: str = "") -> dict:
        plan = self.plan(text, engine_id, voice_id)
        eng = self.engine(engine_id)
        return {
            "chars": plan.chars,
            "source_chars": len(markup.strip_tags(text)),
            "cost_usd": round(plan.chars / 1_000_000 * eng.price_per_million, 4),
            "chunks": plan.total,
            "warnings": plan.warnings,
        }

    # ---------- озвучення ----------
    def _call_engine(self, eng: Engine, seg: markup.Segment, voice_id: str, settings: VoiceSettings) -> np.ndarray:
        """НФ-4: до 3 повторів при тимчасових помилках."""
        last: EngineError | None = None
        for attempt in range(RETRIES + 1):
            try:
                return eng.synthesize(seg, voice_id, settings)
            except EngineError as e:
                last = e
                if not e.temporary or attempt == RETRIES:
                    raise
                log.warning("engine %s temporary error, retry %d", eng.id, attempt + 1)
                time.sleep(self.retry_delay * (2 ** attempt))
        raise last  # pragma: no cover

    def render_piece(self, eng: Engine, seg: markup.Segment, piece: str, voice_id: str, settings: VoiceSettings,
                     user: str = "default") -> tuple[np.ndarray, int]:
        """Повертає звук шматка і кількість оплачених знаків (0, якщо взято з кешу)."""
        caps = eng.capabilities()
        native_part = {k: getattr(settings, k) for k in ("speed", "timbre", "softness", "artistry")
                       if caps[k].how == "native"}
        key = self.cache.key(text=piece, gender=settings.gender, voice=voice_id, settings=native_part,
                             engine=eng.id, whisper=seg.whisper, emotion=seg.emotion)
        samples = self.cache.get(key)
        paid = 0
        if samples is None:
            samples = self._call_engine(eng, replace(seg, text=piece), voice_id, settings)
            self.cache.put(key, samples)
            paid = len(piece)
            self.usage.add(user, eng.id, paid, paid / 1_000_000 * eng.price_per_million)
        if caps["timbre"].how == "postprocess":
            samples = audio.shift_pitch(samples, settings.semitones)
        if caps["speed"].how == "postprocess":
            samples = audio.change_speed(samples, settings.speed)
        return audio.trim_and_fade(samples), paid

    def check_limit(self, user: str, chars: int) -> None:
        if self.char_limit and self.usage.chars_used(user) + chars > self.char_limit:
            left = max(0, self.char_limit - self.usage.chars_used(user))
            raise LimitExceeded(f"Перевищено ліміт знаків. Залишилось {left}, потрібно {chars}.")

    def render(self, text: str, engine_id: str, settings: VoiceSettings, user: str = "default",
               progress: Callable[[int, int], None] | None = None,
               cancel: threading.Event | None = None, normalize: bool = True) -> tuple[np.ndarray, list[str]]:
        settings.clamp()
        eng = self.engine(engine_id)
        ok, why = eng.available()
        if not ok:
            raise EngineError(why)
        voice = self.find_voice(engine_id, settings.voice_id)
        if voice is None or voice.gender != settings.gender:
            voice = self.similar_voice(engine_id, settings.gender)
            if voice is None:
                raise EngineError("У цій системі немає голосів обраної статі.")
            settings.voice_id = voice.id
        plan = self.plan(text, engine_id, settings.voice_id)
        self.check_limit(user, plan.chars)
        parts: list[np.ndarray] = []
        for i, (seg, piece) in enumerate(plan.items):
            if cancel is not None and cancel.is_set():
                raise Cancelled()  # Р-3: подальші шматки не замовляються й не оплачуються
            if seg.pause:
                parts.append(audio.silence(seg.pause))
            else:
                if parts and not (plan.items[i - 1][0].pause):
                    parts.append(audio.silence(SENTENCE_GAP))
                samples, _ = self.render_piece(eng, seg, piece, seg.voice_id or settings.voice_id, settings, user)
                parts.append(samples)
            if progress:
                progress(i + 1, plan.total)
        out = audio.concat(parts, gap_seconds=0)
        if normalize:
            out = audio.normalize_loudness(out)
        return out, plan.warnings

    def sample(self, engine_id: str, voice_id: str) -> bytes:
        """Г-2: зразок голосу; після першого разу береться з кешу."""
        voice = self.find_voice(engine_id, voice_id)
        if voice is None:
            raise ValueError("Голос не знайдено.")
        s = VoiceSettings(gender=voice.gender, voice_id=voice_id)
        samples, _ = self.render(SAMPLE_PHRASE, engine_id, s, user="__samples__")
        return audio.to_wav(samples)

    def fallbacks(self, failed_engine: str, settings: VoiceSettings) -> list[dict]:
        """НФ-4: запасні системи з голосом тієї самої статі."""
        like = self.find_voice(failed_engine, settings.voice_id)
        out = []
        for eid, eng in self.engines.items():
            if eid == failed_engine or not eng.available()[0]:
                continue
            v = self.similar_voice(eid, settings.gender, like)
            if v:
                out.append({"engine": eid, "title": eng.title, "voice": v.to_dict()})
        return out
