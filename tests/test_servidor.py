import base64
import importlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lector_dni import modelos

from . import sinteticos as s

AUT = {"Authorization": "Bearer secreto"}


@pytest.fixture
def cliente(monkeypatch):
    monkeypatch.setenv("LECTOR_DNI_TOKEN", "secreto")
    monkeypatch.setenv("LECTOR_DNI_CORS", "https://miapp.com")
    from lector_dni import servidor
    importlib.reload(servidor)
    return TestClient(servidor.app)


@pytest.fixture(scope="module")
def frente_jpg():
    return s.foto(s.frente(s.Persona()), giro=6, semilla=1)


def test_salud(cliente):
    assert cliente.get("/salud").json()["ok"] is True


def test_pide_token_con_codigo(cliente):
    r = cliente.post("/v1/leer", files={"frente": ("f.jpg", b"x", "image/jpeg")})
    assert r.status_code == 401
    assert r.json()["codigo"] == "token_invalido" and r.json()["detail"] == r.json()["mensaje"]


def test_lee_el_frente_y_cumple_el_modelo(cliente, frente_jpg):
    r = cliente.post("/v1/leer", files={"frente": ("f.jpg", frente_jpg, "image/jpeg")}, headers=AUT)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    j = r.json()
    modelos.Lectura.model_validate(j)  # la respuesta real cumple el esquema publicado
    assert j["datos"]["numero"] == "30123456" and j["confianza"] == "media"


def test_json_con_base64_y_data_url(cliente, frente_jpg):
    b64 = base64.b64encode(frente_jpg).decode()
    for valor in (b64, "data:image/jpeg;base64," + b64, base64.urlsafe_b64encode(frente_jpg).decode().rstrip("=")):
        r = cliente.post("/v1/leer", json={"fotos": [valor]}, headers=AUT)
        assert r.status_code == 200 and r.json()["datos"]["numero"] == "30123456"


def test_recortes_por_query_y_por_json(cliente, frente_jpg):
    r = cliente.post("/v1/leer?recortes=1", files={"frente": ("f.jpg", frente_jpg, "image/jpeg")}, headers=AUT)
    j = r.json()
    modelos.Lectura.model_validate(j)
    assert j["recortes"]["frente"].startswith("data:image/jpeg;base64,") and j["recortes"].get("dorso") is None
    r = cliente.post("/v1/leer", json={"frente": base64.b64encode(frente_jpg).decode(), "recortes": True}, headers=AUT)
    assert r.json()["recortes"]["frente"]
    r = cliente.post("/v1/leer", files={"frente": ("f.jpg", frente_jpg, "image/jpeg")}, headers=AUT)
    assert r.json()["recortes"] is None


def test_errores_con_codigo(cliente):
    casos = [
        (dict(json={"fotos": ["@@no es base64@@"]}), 400, "base64_invalido"),
        (dict(json={"otra": 1}), 400, "sin_fotos"),
        (dict(json={"fotos": "x"}), 400, "pedido_invalido"),
        (dict(content=b"hola", headers={**AUT, "content-type": "text/plain"}), 415, "formato_no_soportado"),
        (dict(data={"x": "1"}), 400, "sin_fotos"),
        (dict(files=[("fotos", (f"{i}.jpg", b"x", "image/jpeg")) for i in range(5)]), 400, "demasiadas_fotos"),
    ]
    for kw, estado, codigo in casos:
        kw.setdefault("headers", AUT)
        r = cliente.post("/v1/leer", **kw)
        assert (r.status_code, r.json()["codigo"]) == (estado, codigo), (kw.keys(), r.json())


def test_campos_con_indice_como_php(cliente, frente_jpg):
    r = cliente.post("/v1/leer", files=[("fotos[0]", ("a.jpg", frente_jpg, "image/jpeg"))], headers=AUT)
    assert r.status_code == 200 and r.json()["datos"]["numero"] == "30123456"


def test_cors(cliente):
    r = cliente.options("/v1/leer", headers={"Origin": "https://miapp.com", "Access-Control-Request-Method": "POST",
                                             "Access-Control-Request-Headers": "authorization"})
    assert r.headers.get("access-control-allow-origin") == "https://miapp.com"
    r = cliente.options("/v1/leer", headers={"Origin": "https://otra.com", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in r.headers


def test_mini_web(cliente):
    r = cliente.get("/")
    assert r.status_code == 200 and "Lector de DNI" in r.text
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]


def test_openapi_documenta_los_dos_formatos(cliente):
    o = cliente.get("/openapi.json").json()
    cuerpo = o["paths"]["/v1/leer"]["post"]["requestBody"]["content"]
    assert {"multipart/form-data", "application/json"} <= set(cuerpo)
    assert "Lectura" in o["components"]["schemas"] and "PedidoBase64" in o["components"]["schemas"]


def test_esquemas_al_dia():
    import importlib.util
    raiz = Path(__file__).resolve().parent.parent
    if not (raiz / "empaquetar/exportar_esquemas.py").exists():
        pytest.skip("sin el repo completo (p. ej. dentro de la imagen Docker)")
    spec = importlib.util.spec_from_file_location("exportar", raiz / "empaquetar/exportar_esquemas.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for ruta, texto in mod.esquemas().items():
        actual = (raiz / ruta).read_text(encoding="utf-8") if (raiz / ruta).exists() else ""
        assert json.loads(actual or "{}") == json.loads(texto), \
            f"{ruta} está desactualizado: corré python empaquetar/exportar_esquemas.py"
