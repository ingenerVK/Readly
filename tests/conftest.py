import os

import pytest


@pytest.fixture()
def service(tmp_path, monkeypatch):
    monkeypatch.setenv("READLY_DEMO", "1")
    monkeypatch.setenv("READLY_DATA_DIR", str(tmp_path))
    from readly.service import Service

    s = Service(tmp_path)
    s.retry_delay = 0
    return s


@pytest.fixture()
def client(service, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from readly.main import create_app

    return TestClient(create_app(service))
