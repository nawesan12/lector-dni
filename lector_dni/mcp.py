"""Servidor MCP por stdio (Model Context Protocol): `lector-dni mcp`.

Le da a un agente (Claude Desktop, Claude Code, Cursor…) la herramienta `leer_dni`, que lee un DNI
desde archivos locales. Las fotos se leen en la máquina: no salen hacia ningún servicio; lo que ve el
modelo es el JSON con los datos leídos.

JSON-RPC 2.0, un mensaje por línea, sin dependencias.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from . import __version__

PROTOCOLO = "2025-06-18"

HERRAMIENTA = {
    "name": "leer_dni",
    "title": "Leer un DNI argentino",
    "description": (
        "Lee los datos de un DNI argentino desde fotos o un PDF locales (frente y dorso en cualquier "
        "orden, o las dos caras en una sola imagen): número, apellido, nombres, sexo, fechas, trámite, "
        "CUIL. Cruza el código PDF417, la MRZ y el texto impreso y devuelve una confianza (alta, media, "
        "baja, nula) y avisos. Usá sólo datos con confianza alta o media."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "rutas": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 4,
                      "description": "Rutas absolutas de las fotos (JPG, PNG, WebP, HEIC) o PDF."},
            "exhaustivo": {"type": "boolean", "default": False,
                           "description": "Leer también el texto impreso del frente para cruzarlo (más lento)."},
            "esperado": {
                "type": "object", "additionalProperties": False,
                "description": "Lo que declaró la persona, para compararlo con lo leído (responde «comparacion»: "
                               "si, parcial, no o sin_leer por campo, y «coincide»).",
                "properties": {k: {"type": "string"} for k in ("numero", "apellido", "nombres", "sexo",
                                                                "nacimiento", "cuil")},
            },
        },
        "required": ["rutas"],
    },
    "annotations": {"readOnlyHint": True, "openWorldHint": False},
}


def _leer(args: dict[str, Any]) -> dict:
    from . import lector

    rutas = args.get("rutas")
    if isinstance(rutas, str):
        rutas = [rutas]
    if not isinstance(rutas, list) or not rutas or not all(isinstance(r, str) for r in rutas):
        return _texto("Falta «rutas»: una lista con las rutas de las fotos.", error=True)
    if len(rutas) > 4:
        return _texto("Hasta 4 fotos por lectura.", error=True)
    fotos = []
    for r in rutas:
        p = Path(r).expanduser()
        try:
            if p.stat().st_size > 25 * 1024 * 1024:
                return _texto(f"{r} pesa más de 25 MB.", error=True)
            fotos.append(p.read_bytes())
        except OSError as e:
            return _texto(f"No se pudo abrir {r}: {e.strerror or e}.", error=True)
    from . import comparar
    esperado = None
    if args.get("esperado") is not None:
        try:
            esperado = comparar.validar(args["esperado"])
        except comparar.EsperadoInvalido as e:
            return _texto(str(e), error=True)
    lectura = lector.leer(fotos, exhaustivo=bool(args.get("exhaustivo")), esperado=esperado)
    d = lectura.a_dict()
    d.pop("recortes", None)
    return {"content": [{"type": "text", "text": json.dumps(d, ensure_ascii=False)}],
            "structuredContent": d, "isError": False}


def _texto(t: str, error: bool = False) -> dict:
    return {"content": [{"type": "text", "text": t}], "isError": error}


def responder(msg: dict) -> dict | None:
    """Respuesta a un mensaje JSON-RPC (None para las notificaciones)."""
    metodo, ident = msg.get("method"), msg.get("id")
    if ident is None:  # notificación (initialized, cancelled…)
        return None
    if metodo == "initialize":
        pedido = (msg.get("params") or {}).get("protocolVersion") or PROTOCOLO
        resultado = {"protocolVersion": pedido if isinstance(pedido, str) else PROTOCOLO,
                     "capabilities": {"tools": {}},
                     "serverInfo": {"name": "lector-dni", "title": "Lector de DNI argentino", "version": __version__}}
    elif metodo == "ping":
        resultado = {}
    elif metodo == "tools/list":
        resultado = {"tools": [HERRAMIENTA]}
    elif metodo == "tools/call":
        p = msg.get("params") or {}
        if p.get("name") != HERRAMIENTA["name"]:
            return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32602, "message": f"No existe la herramienta {p.get('name')!r}."}}
        try:
            resultado = _leer(p.get("arguments") or {})
        except Exception as e:  # que una foto rara no tire abajo el servidor
            resultado = _texto(f"No se pudo leer: {e}", error=True)
    else:
        return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": f"Método desconocido: {metodo}"}}
    return {"jsonrpc": "2.0", "id": ident, "result": resultado}


def servir(entrada=None, salida=None) -> int:
    entrada = entrada or sys.stdin
    salida = salida or sys.stdout
    for linea in entrada:
        linea = linea.strip()
        if not linea:
            continue
        try:
            msg = json.loads(linea)
        except ValueError:
            r = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON inválido"}}
        else:
            r = responder(msg) if isinstance(msg, dict) else {
                "jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Pedido inválido"}}
        if r is not None:
            salida.write(json.dumps(r, ensure_ascii=False) + "\n")
            salida.flush()
    return 0
