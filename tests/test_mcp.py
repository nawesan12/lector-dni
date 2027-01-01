import io
import json

from lector_dni import mcp

from . import sinteticos as s


def _hablar(mensajes):
    entrada = io.StringIO("".join(json.dumps(m) + "\n" for m in mensajes) + "esto no es json\n")
    salida = io.StringIO()
    mcp.servir(entrada, salida)
    return [json.loads(x) for x in salida.getvalue().splitlines()]


def test_mcp_lee_un_dni(tmp_path):
    foto = tmp_path / "frente.jpg"
    foto.write_bytes(s.foto(s.frente(s.Persona()), semilla=41))
    r = _hablar([
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "leer_dni", "arguments": {"rutas": [str(foto)]}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "leer_dni", "arguments": {"rutas": ["/no/existe.jpg"]}}},
        {"jsonrpc": "2.0", "id": 5, "method": "otra/cosa"},
        {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "leer_dni", "arguments": {
            "rutas": [str(foto)], "esperado": {"numero": "30123456", "apellido": "Gómez"}}}},
        {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "leer_dni", "arguments": {
            "rutas": [str(foto)], "esperado": {"dni": "1"}}}},
    ])
    assert [x.get("id") for x in r] == [1, 2, 3, 4, 5, 6, 7, None]  # la notificación no tiene respuesta
    assert r[0]["result"]["serverInfo"]["name"] == "lector-dni"
    assert r[1]["result"]["tools"][0]["name"] == "leer_dni"
    lectura = r[2]["result"]["structuredContent"]
    assert lectura["datos"]["numero"] == "30123456" and lectura["confianza"] == "media"
    assert json.loads(r[2]["result"]["content"][0]["text"])["datos"]["apellido"] == "GOMEZ"
    assert r[3]["result"]["isError"] is True
    assert r[4]["error"]["code"] == -32601 and r[7]["error"]["code"] == -32700
    assert r[5]["result"]["structuredContent"]["comparacion"] == {"coincide": True,
                                                                  "campos": {"numero": "si", "apellido": "si"}}
    assert r[6]["result"]["isError"] is True
