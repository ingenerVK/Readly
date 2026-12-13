"""Читання тексту з файлів TXT і DOCX."""
from __future__ import annotations

import io


def read_text_file(filename: str, data: bytes) -> str:
    name = filename.lower()
    if name.endswith(".docx"):
        import docx

        doc = docx.Document(io.BytesIO(data))
        return "\n\n".join(p.text for p in doc.paragraphs if p.text.strip())
    if name.endswith(".txt") or "." not in name:
        for enc in ("utf-8-sig", "cp1251"):
            try:
                return data.decode(enc)
            except UnicodeDecodeError:
                continue
        raise ValueError("Не вдалося прочитати кодування файлу. Збережіть його в UTF-8.")
    raise ValueError("Підтримуються лише файли TXT і DOCX.")
