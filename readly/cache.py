"""НФ-3: кеш готових шматків за ключем «текст + стать + голос + налаштування + система»."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np


class ChunkCache:
    def __init__(self, root: Path):
        self.root = root
        root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def key(**parts) -> str:
        return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def _path(self, key: str) -> Path:
        return self.root / key[:2] / f"{key}.npy"

    def get(self, key: str) -> np.ndarray | None:
        p = self._path(key)
        return np.load(p) if p.exists() else None

    def put(self, key: str, samples: np.ndarray) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.stem + ".tmp.npy")
        np.save(tmp, samples.astype(np.float32))
        tmp.replace(p)
