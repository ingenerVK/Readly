"""Прості сховища у файлах JSON: набори налаштувань (Н-6), облік знаків і вартості (НФ-5)."""
from __future__ import annotations

import json
import threading
from pathlib import Path

from .models import VoiceSettings

BUILTIN_PRESETS: dict[str, dict] = {
    "Новини": {"speed": 1.05, "timbre": 50, "softness": 10, "artistry": 10},
    "Казка": {"speed": 0.9, "timbre": 55, "softness": 70, "artistry": 75},
    "Реклама": {"speed": 1.15, "timbre": 55, "softness": 20, "artistry": 80},
    "Аудіокнига": {"speed": 0.95, "timbre": 50, "softness": 45, "artistry": 45},
}


class JsonStore:
    def __init__(self, path: Path, default):
        self.path = path
        self._lock = threading.Lock()
        self.data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else default

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.path)


class Presets(JsonStore):
    def __init__(self, path: Path):
        super().__init__(path, {})

    def all(self, user: str) -> list[dict]:
        builtin = [{"name": n, "builtin": True, "settings": s} for n, s in BUILTIN_PRESETS.items()]
        own = [{"name": n, "builtin": False, "settings": s} for n, s in self.data.get(user, {}).items()]
        return builtin + own

    def put(self, user: str, name: str, settings: VoiceSettings, engine: str) -> None:
        name = name.strip()
        if not name or len(name) > 60:
            raise ValueError("Назва набору має бути від 1 до 60 знаків.")
        if name in BUILTIN_PRESETS:
            raise ValueError("Ця назва зайнята готовим набором.")
        with self._lock:
            self.data.setdefault(user, {})[name] = {**settings.to_dict(), "engine": engine}
            self.save()

    def delete(self, user: str, name: str) -> None:
        with self._lock:
            self.data.get(user, {}).pop(name, None)
            self.save()


class Usage(JsonStore):
    def __init__(self, path: Path):
        super().__init__(path, {})

    def chars_used(self, user: str) -> int:
        return sum(v["chars"] for v in self.data.get(user, {}).values())

    def add(self, user: str, engine: str, chars: int, cost: float) -> None:
        with self._lock:
            rec = self.data.setdefault(user, {}).setdefault(engine, {"chars": 0, "cost": 0.0})
            rec["chars"] += chars
            rec["cost"] = round(rec["cost"] + cost, 6)
            self.save()

    def report(self, user: str) -> dict:
        return self.data.get(user, {})
