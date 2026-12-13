from __future__ import annotations

import httpx

from .base import EngineError


def post(url: str, *, headers: dict | None = None, json: dict | None = None, content: bytes | str | None = None,
         timeout: float = 120) -> bytes:
    """POST із класифікацією помилок: 429/5xx/мережа — тимчасові (НФ-4)."""
    try:
        r = httpx.post(url, headers=headers, json=json, content=content, timeout=timeout)
    except httpx.TransportError as e:
        raise EngineError(f"Немає звʼязку із системою озвучки: {e.__class__.__name__}", temporary=True) from e
    if r.status_code == 429 or r.status_code >= 500:
        raise EngineError(f"Система озвучки тимчасово недоступна (код {r.status_code}).", temporary=True)
    if r.status_code >= 400:
        # Тіло відповіді не містить тексту користувача, але обрізаємо його про всяк випадок (НФ-2).
        raise EngineError(f"Система озвучки відхилила запит (код {r.status_code}): {r.text[:200]}")
    return r.content
