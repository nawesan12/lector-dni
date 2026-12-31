import importlib

import pytest
from fastapi.testclient import TestClient

from . import sinteticos as s


@pytest.fixture
def cliente(monkeypatch):
    monkeypatch.setenv("LECTOR_DNI_TOKEN", "secreto")
    from lector_dni import servidor
    importlib.reload(servidor)
    return TestClient(servidor.app)


def test_salud(cliente):
    assert cliente.get("/salud").json()["ok"] is True


def test_pide_token(cliente):
    r = cliente.post("/v1/leer", files={"frente": ("f.jpg", b"x", "image/jpeg")})
    assert r.status_code == 401


def test_lee_el_frente(cliente):
    foto = s.foto(s.frente(s.Persona()), giro=6, semilla=1)
    r = cliente.post("/v1/leer", files={"frente": ("f.jpg", foto, "image/jpeg")},
                     headers={"Authorization": "Bearer secreto"})
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    j = r.json()
    assert j["datos"]["numero"] == "30123456" and j["confianza"] == "media"


def test_sin_fotos(cliente):
    r = cliente.post("/v1/leer", data={"x": "1"}, headers={"Authorization": "Bearer secreto"})
    assert r.status_code == 400


def test_campos_con_indice_como_php(cliente):
    foto = s.foto(s.frente(s.Persona()), semilla=2)
    r = cliente.post("/v1/leer", files=[("fotos[0]", ("a.jpg", foto, "image/jpeg"))],
                     headers={"Authorization": "Bearer secreto"})
    assert r.status_code == 200 and r.json()["datos"]["numero"] == "30123456"


def test_mini_web(cliente):
    r = cliente.get("/")
    assert r.status_code == 200 and "Lector de DNI" in r.text
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
