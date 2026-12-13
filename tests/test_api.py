import io
import time

import docx


def test_engines_and_voices(client):
    engines = client.get("/api/engines").json()
    demo = next(e for e in engines if e["id"] == "demo")
    assert demo["available"]
    voices = client.get("/api/voices", params={"engine": "demo", "gender": "male"}).json()
    assert voices and all(v["gender"] == "male" for v in voices)


def test_sample_and_preview(client):
    r = client.get("/api/voices/demo/demo-f1/sample")
    assert r.status_code == 200 and r.content[:4] == b"RIFF"
    r = client.post("/api/preview", json={"text": "Короткий фрагмент.", "engine": "demo", "settings": {"voice_id": "demo-f1"}})
    assert r.status_code == 200 and r.content[:4] == b"RIFF"


def test_job_flow_and_downloads(client):
    r = client.post("/api/jobs", json={"text": "Перше речення. Друге речення. Третє.", "engine": "demo",
                                       "settings": {"gender": "male", "voice_id": "demo-m1", "speed": 1.2}})
    job = r.json()
    for _ in range(100):
        job = client.get(f"/api/jobs/{job['id']}").json()
        if job["status"] not in ("queued", "running"):
            break
        time.sleep(0.1)
    assert job["status"] == "done", job
    assert job["settings"]["gender"] == "male"
    mp3 = client.get(f"/api/jobs/{job['id']}/audio.mp3")
    wav = client.get(f"/api/jobs/{job['id']}/audio.wav")
    assert mp3.status_code == 200 and len(mp3.content) > 1000
    assert wav.content[:4] == b"RIFF"
    # Чужий користувач не бачить завдання
    assert client.get(f"/api/jobs/{job['id']}", headers={"X-User-Id": "other"}).status_code == 404


def test_unavailable_engine_fails_with_fallbacks(client):
    r = client.post("/api/jobs", json={"text": "Текст.", "engine": "openai", "settings": {"gender": "female"}})
    job = r.json()
    for _ in range(50):
        job = client.get(f"/api/jobs/{job['id']}").json()
        if job["status"] not in ("queued", "running"):
            break
        time.sleep(0.1)
    assert job["status"] == "failed"
    assert any(f["engine"] == "demo" and f["voice"]["gender"] == "female" for f in job["fallbacks"])


def test_presets(client):
    names = [p["name"] for p in client.get("/api/presets").json()]
    assert {"Новини", "Казка", "Реклама", "Аудіокнига"} <= set(names)
    s = {"gender": "male", "voice_id": "demo-m2", "speed": 1.3, "timbre": 70, "softness": 10, "artistry": 90}
    client.post("/api/presets", json={"name": "Мій", "engine": "demo", "settings": s})
    mine = next(p for p in client.get("/api/presets").json() if p["name"] == "Мій")
    assert {k: mine["settings"][k] for k in s} == s  # Н-6
    client.delete("/api/presets/Мій")
    assert "Мій" not in [p["name"] for p in client.get("/api/presets").json()]


def test_upload_txt_and_docx(client):
    r = client.post("/api/upload", files={"file": ("a.txt", "Привіт, світе!".encode("cp1251"))})
    assert r.json()["text"] == "Привіт, світе!"
    d = docx.Document()
    d.add_paragraph("Перший абзац.")
    d.add_paragraph("Другий абзац.")
    buf = io.BytesIO()
    d.save(buf)
    r = client.post("/api/upload", files={"file": ("b.docx", buf.getvalue())})
    assert r.json()["text"] == "Перший абзац.\n\nДругий абзац."
    assert client.post("/api/upload", files={"file": ("c.pdf", b"x")}).status_code == 400


def test_dictionary_api(client):
    assert client.post("/api/dictionary", json={"word": "зам+ок"}).json() == {"замок": "зам+ок"}
    assert client.delete("/api/dictionary/замок").json() == {}
    assert client.post("/api/dictionary", json={"word": "без наголосу"}).status_code == 400


def test_validation(client):
    r = client.post("/api/jobs", json={"text": "x", "engine": "demo", "settings": {"speed": 3}})
    assert r.status_code == 422
    assert client.get("/").status_code == 200
