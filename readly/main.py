"""Веб-сервер Readly."""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import audio
from .config import data_dir
from .engines import EngineError
from .jobs import JobManager
from .models import VoiceSettings
from .service import LimitExceeded, Service
from .text.files import read_text_file

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

PREVIEW_MAX_CHARS = 1000
STATIC = Path(__file__).parent / "static"


class SettingsIn(BaseModel):
    gender: str = "female"
    voice_id: str = ""
    speed: float = Field(1.0, ge=0.5, le=2.0)
    timbre: int = Field(50, ge=0, le=100)
    softness: int = Field(30, ge=0, le=100)
    artistry: int = Field(30, ge=0, le=100)

    def model(self) -> VoiceSettings:
        try:
            return VoiceSettings(**self.model_dump()).clamp()
        except ValueError as e:
            raise HTTPException(400, str(e)) from e


class TextIn(BaseModel):
    text: str
    engine: str
    settings: SettingsIn = SettingsIn()


class PresetIn(BaseModel):
    name: str
    engine: str
    settings: SettingsIn


class WordIn(BaseModel):
    word: str


def create_app(service: Service | None = None) -> FastAPI:
    svc = service or Service()
    jobs = JobManager(svc, data_dir() / "output")
    app = FastAPI(title="Readly", docs_url="/api/docs")
    app.state.service = svc
    app.state.jobs = jobs

    def user_of(x_user_id: str | None) -> str:
        # Автентифікація поза межами першої версії; ідентифікатор передає фронтенд або проксі.
        return (x_user_id or "default")[:64]

    def bad(e: Exception, code: int = 400):
        raise HTTPException(code, str(e)) from e

    @app.get("/api/engines")
    def engines():
        return [e.info() for e in svc.engines.values()]

    @app.get("/api/voices")
    def voices(engine: str, gender: str | None = None):
        try:
            return [v.to_dict() for v in svc.voices(engine, gender)]
        except ValueError as e:
            bad(e, 404)

    @app.get("/api/voices/similar")
    def similar(target: str, gender: str, engine: str | None = None, voice: str | None = None):
        like = svc.find_voice(engine, voice) if engine and voice and engine in svc.engines else None
        try:
            v = svc.similar_voice(target, gender, like)
        except ValueError as e:
            bad(e, 404)
        if v is None:
            raise HTTPException(404, "У цій системі немає голосів обраної статі.")
        return v.to_dict()

    @app.get("/api/voices/{engine}/{voice_id}/sample")
    def sample(engine: str, voice_id: str):
        try:
            return Response(svc.sample(engine, voice_id), media_type="audio/wav")
        except (ValueError, EngineError) as e:
            bad(e)

    @app.post("/api/estimate")
    def estimate(body: TextIn):
        try:
            return svc.estimate(body.text, body.engine, body.settings.voice_id)
        except ValueError as e:
            bad(e)

    @app.post("/api/preview")
    def preview(body: TextIn, x_user_id: str | None = Header(None)):
        """Т-5: прослухати виділений фрагмент."""
        if len(body.text) > PREVIEW_MAX_CHARS:
            raise HTTPException(400, f"Для прослуховування виділіть до {PREVIEW_MAX_CHARS} знаків.")
        try:
            samples, warnings = svc.render(body.text, body.engine, body.settings.model(), user=user_of(x_user_id))
        except (ValueError, EngineError, LimitExceeded) as e:
            bad(e)
        return Response(audio.to_wav(samples), media_type="audio/wav",
                        headers={"X-Warnings-Count": str(len(warnings))})

    @app.post("/api/jobs")
    def create_job(body: TextIn, x_user_id: str | None = Header(None)):
        if not body.text.strip():
            raise HTTPException(400, "Текст порожній.")
        try:
            job = jobs.submit(user_of(x_user_id), body.text, body.engine, body.settings.model())
        except (ValueError, LimitExceeded) as e:
            bad(e)
        return job.to_dict()

    def _job(job_id: str, x_user_id: str | None):
        job = jobs.get(job_id, user_of(x_user_id))
        if not job:
            raise HTTPException(404, "Завдання не знайдено.")
        return job

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str, x_user_id: str | None = Header(None)):
        return _job(job_id, x_user_id).to_dict()

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str, x_user_id: str | None = Header(None)):
        job = _job(job_id, x_user_id)
        job.cancel.set()
        return job.to_dict()

    @app.get("/api/jobs/{job_id}/audio.{fmt}")
    def job_audio(job_id: str, fmt: str, user: str | None = None, x_user_id: str | None = Header(None)):
        job = _job(job_id, x_user_id or user)
        if fmt not in ("wav", "mp3") or job.status != "done":
            raise HTTPException(404, "Файл ще не готовий.")
        return FileResponse(jobs.path(job, fmt), media_type="audio/mpeg" if fmt == "mp3" else "audio/wav",
                            filename=f"readly-{job.id[:8]}.{fmt}")

    @app.post("/api/upload")
    async def upload(file: UploadFile = File(...)):
        data = await file.read()
        try:
            text = read_text_file(file.filename or "", data)
        except ValueError as e:
            bad(e)
        except Exception as e:  # noqa: BLE001 — пошкоджений DOCX тощо
            bad(ValueError("Не вдалося прочитати файл."))
        return {"text": text, "chars": len(text)}

    @app.get("/api/presets")
    def presets(x_user_id: str | None = Header(None)):
        return svc.presets.all(user_of(x_user_id))

    @app.post("/api/presets")
    def save_preset(body: PresetIn, x_user_id: str | None = Header(None)):
        try:
            svc.presets.put(user_of(x_user_id), body.name, body.settings.model(), body.engine)
        except ValueError as e:
            bad(e)
        return svc.presets.all(user_of(x_user_id))

    @app.delete("/api/presets/{name}")
    def delete_preset(name: str, x_user_id: str | None = Header(None)):
        svc.presets.delete(user_of(x_user_id), name)
        return svc.presets.all(user_of(x_user_id))

    @app.get("/api/dictionary")
    def dictionary():
        return svc.dictionary.items()

    @app.post("/api/dictionary")
    def add_word(body: WordIn):
        try:
            svc.dictionary.add(body.word)
        except ValueError as e:
            bad(e)
        return svc.dictionary.items()

    @app.delete("/api/dictionary/{word}")
    def delete_word(word: str):
        svc.dictionary.remove(word)
        return svc.dictionary.items()

    @app.get("/api/usage")
    def usage(x_user_id: str | None = Header(None)):
        u = user_of(x_user_id)
        return {"by_engine": svc.usage.report(u), "chars_used": svc.usage.chars_used(u), "limit": svc.char_limit}

    app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
    return app


app = create_app()
