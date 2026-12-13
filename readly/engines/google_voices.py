from ..models import Voice

# Голоси Gemini / Chirp 3 HD. Стать за документацією Google Cloud для Chirp 3 HD, опис — з документації Gemini.
# Звірити при підключенні (Г-3).
_GOOGLE = [
    ("Kore", "female", "твердий, впевнений", ["firm", "mid"]),
    ("Aoede", "female", "легкий, свіжий", ["bright", "high"]),
    ("Leda", "female", "молодий", ["bright", "high"]),
    ("Zephyr", "female", "яскравий", ["bright", "high"]),
    ("Achernar", "female", "мʼякий", ["soft", "mid"]),
    ("Sulafat", "female", "теплий", ["warm", "mid"]),
    ("Vindemiatrix", "female", "лагідний", ["soft", "calm"]),
    ("Despina", "female", "плавний", ["soft", "calm"]),
    ("Gacrux", "female", "зрілий", ["low", "calm"]),
    ("Charon", "male", "інформаційний, рівний", ["calm", "mid"]),
    ("Puck", "male", "бадьорий", ["bright", "mid"]),
    ("Orus", "male", "твердий", ["firm", "low"]),
    ("Fenrir", "male", "збуджений, енергійний", ["bright", "mid"]),
    ("Algieba", "male", "плавний", ["soft", "warm"]),
    ("Alnilam", "male", "твердий", ["firm", "low"]),
    ("Algenib", "male", "хрипкуватий", ["low", "deep"]),
    ("Iapetus", "male", "чистий", ["clear", "mid"]),
    ("Achird", "male", "дружній", ["warm", "mid"]),
]


def google_voices(engine_id: str, prefix: str = "") -> list[Voice]:
    return [Voice(prefix + n, engine_id, n, g, d, t) for n, g, d, t in _GOOGLE]
