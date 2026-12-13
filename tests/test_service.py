import threading

import numpy as np
import pytest

from readly import audio
from readly.engines import EngineError
from readly.engines.demo import DemoEngine
from readly.models import VoiceSettings
from readly.service import Cancelled


def test_catalog_gender(service):
    for eng in service.engines.values():
        vs = eng.voices()
        assert all(v.gender in ("female", "male") for v in vs)  # Г-3
    for eid in ("elevenlabs", "openai", "gemini", "google_chirp", "ukrainian_tts", "demo"):
        assert len(service.voices(eid, "female")) >= 2, eid  # Г-4
        assert len(service.voices(eid, "male")) >= 2, eid


def test_similar_voice_keeps_gender(service):
    like = service.find_voice("demo", "demo-m1")
    for eid in service.engines:
        v = service.similar_voice(eid, "male", like)
        assert v is None or v.gender == "male"  # Г-5


def test_speed_changes_duration_not_gender(service):
    base, _ = service.render("Перше речення. Друге речення.", "demo", VoiceSettings(voice_id="demo-f1"), normalize=False)
    slow, _ = service.render("Перше речення. Друге речення.", "demo", VoiceSettings(voice_id="demo-f1", speed=0.5), normalize=False)
    fast, _ = service.render("Перше речення. Друге речення.", "demo", VoiceSettings(voice_id="demo-f1", speed=2.0), normalize=False)
    r_slow = audio.duration(slow) / audio.duration(base)
    r_fast = audio.duration(base) / audio.duration(fast)
    assert 1.7 <= r_slow <= 2.3  # Н-1: ±15 %
    assert 1.7 <= r_fast <= 2.3


def _f0(samples):
    spec = np.abs(np.fft.rfft(samples[: audio.SR]))
    return np.argmax(spec) * audio.SR / min(len(samples), audio.SR)


def test_timbre_shifts_pitch(service):
    s = lambda t: service.render("Текст для перевірки тембру.", "demo", VoiceSettings(voice_id="demo-f2", timbre=t, artistry=0), normalize=False)[0]
    lo, mid, hi = _f0(s(0)), _f0(s(50)), _f0(s(100))
    assert lo < mid < hi
    assert 2.6 < 12 * np.log2(hi / mid) < 3.4  # ±3 півтони


def test_cache_avoids_second_payment(service):
    DemoEngine.calls = 0
    st = VoiceSettings(voice_id="demo-f1")
    service.render("Кешоване речення.", "demo", st)
    first = DemoEngine.calls
    service.render("Кешоване речення.", "demo", VoiceSettings(voice_id="demo-f1", speed=1.5))  # швидкість — обробка, кеш той самий
    assert DemoEngine.calls == first  # НФ-3
    assert service.usage.chars_used("default") == len("Кешоване речення.")


def test_cancel_stops_before_next_chunk(service):
    ev = threading.Event()
    DemoEngine.calls = 0

    def progress(done, total):
        if done == 2:
            ev.set()

    with pytest.raises(Cancelled):
        service.render(" ".join(f"Речення {i}." for i in range(200)), "demo", VoiceSettings(voice_id="demo-m1"),
                       progress=progress, cancel=ev)
    assert DemoEngine.calls <= 3  # Р-3


def test_retries_temporary_errors(service, monkeypatch):
    eng = service.engines["demo"]
    calls = {"n": 0}
    orig = eng.synthesize

    def flaky(seg, voice, st):
        calls["n"] += 1
        if calls["n"] < 3:
            raise EngineError("тимчасово", temporary=True)
        return orig(seg, voice, st)

    monkeypatch.setattr(eng, "synthesize", flaky)
    service.render("Повтор.", "demo", VoiceSettings(voice_id="demo-f1"))
    assert calls["n"] == 3  # НФ-4


def test_loudness_normalized(service):
    out, _ = service.render(" ".join(["Довгий текст для гучності."] * 6), "demo", VoiceSettings(voice_id="demo-f1"))
    assert abs(audio.measure_lufs(out) - (-16)) < 1.5  # Р-1


def test_unsupported_markup_warns(service, monkeypatch):
    monkeypatch.setattr(service.engines["demo"], "markup", set())
    est = service.estimate("[шепіт]тихо[/шепіт]", "demo")
    assert any("шепіт" in w for w in est["warnings"])  # Т-3


def test_capabilities_disable_unsupported(service):
    caps = service.engines["google_chirp"].capabilities()
    assert not caps["softness"].enabled and caps["softness"].reason  # Н-5
    assert caps["speed"].enabled and caps["timbre"].enabled


def test_azure_ssml():
    from readly.engines.azure import AzureEngine
    from readly.text.markup import Segment

    x = AzureEngine().ssml(Segment(text="Привіт <світ>"), "uk-UA-PolinaNeural", VoiceSettings(timbre=100, speed=1.5, softness=50))
    assert 'pitch="+3.0st"' in x and 'rate="1.50"' in x and "&lt;світ&gt;" in x


def test_estimate_cost(service):
    est = service.estimate("а" * 1000, "openai")
    assert est["chars"] == 1000 and est["cost_usd"] > 0  # Р-2
