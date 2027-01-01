"""API HTTP del lector.

    POST /v1/leer      multipart: «frente» y/o «dorso», o una o más «fotos» (en cualquier orden), o
                       JSON con las fotos en base64. ?exhaustivo=1 además lee el texto del frente;
                       ?recortes=1 devuelve la tarjeta enderezada y la cara. El campo «esperado»
                       (JSON: numero, apellido, nombres, sexo, nacimiento, cuil) compara lo leído con
                       lo que declaró la persona; va en el cuerpo, nunca en la URL.
    GET  /salud        estado y si Tesseract está instalado
    GET  /             mini web para probarlo desde el navegador o el celular
    GET  /docs         documentación interactiva (OpenAPI en /openapi.json)

Configuración por entorno:

    LECTOR_DNI_TOKEN          si está, se exige «Authorization: Bearer <token>»
    LECTOR_DNI_CORS           orígenes que pueden llamarla desde el navegador, separados por coma (o «*»)
    LECTOR_DNI_CONCURRENCIA   lecturas a la vez (por defecto 2; cada una usa un núcleo un par de segundos)
    LECTOR_DNI_MAX_MB         tamaño máximo por foto (por defecto 10)
    LECTOR_DNI_PRESUPUESTO    segundos máximos de OCR por lectura (por defecto 12)
    LECTOR_DNI_SIN_WEB        1 para no servir la mini web de prueba en «/»

Errores: {"codigo", "mensaje", "detail"} con códigos estables (ver CODIGOS).

Privacidad: las fotos se procesan en memoria y no se guardan ni se registran; los logs no llevan datos
del DNI. La respuesta va con «Cache-Control: no-store».
"""

from __future__ import annotations

import base64
import binascii
import hmac
import json
import logging
import os
import threading
from pathlib import Path

from fastapi import Depends, FastAPI, Header, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__, comparar, lector, modelos, tesseract

log = logging.getLogger("lector_dni")

TOKEN = os.environ.get("LECTOR_DNI_TOKEN", "")
CORS = [o.strip() for o in os.environ.get("LECTOR_DNI_CORS", "").split(",") if o.strip()]
CONCURRENCIA = int(os.environ.get("LECTOR_DNI_CONCURRENCIA", "2"))
MAX_BYTES = int(float(os.environ.get("LECTOR_DNI_MAX_MB", "10")) * 1024 * 1024)
MAX_FOTOS = 4
SIN_WEB = os.environ.get("LECTOR_DNI_SIN_WEB", "") not in ("", "0")

# Códigos de error estables (el mensaje puede cambiar; el código no).
CODIGOS = {
    "token_invalido": 401, "sin_fotos": 400, "demasiadas_fotos": 400, "foto_muy_pesada": 413,
    "base64_invalido": 400, "pedido_invalido": 400, "esperado_invalido": 400, "formato_no_soportado": 415, "ocupado": 503,
    "no_encontrado": 404,
}

_cupos = threading.BoundedSemaphore(CONCURRENCIA)

app = FastAPI(
    title="Lector de DNI argentino", version=__version__, docs_url="/docs", redoc_url=None,
    description="Lee el DNI argentino desde fotos del frente y el dorso (o un PDF): código PDF417, MRZ "
                "con Tesseract y texto impreso, cruzados entre sí. https://github.com/nawesan12/lector-dni",
    license_info={"name": "MIT", "identifier": "MIT"},
)

if CORS:
    app.add_middleware(CORSMiddleware, allow_origins=CORS, allow_methods=["GET", "POST"],
                       allow_headers=["Authorization", "Content-Type"], max_age=3600)

if not TOKEN:
    log.warning("sin LECTOR_DNI_TOKEN: cualquiera que llegue a este puerto puede usar la API")


class ErrorApi(Exception):
    def __init__(self, codigo: str, mensaje: str):
        self.codigo, self.mensaje, self.estado = codigo, mensaje, CODIGOS[codigo]


def _error(estado: int, codigo: str, mensaje: str) -> JSONResponse:
    return JSONResponse({"codigo": codigo, "mensaje": mensaje, "detail": mensaje}, status_code=estado,
                        headers={"Cache-Control": "no-store"})


@app.exception_handler(ErrorApi)
async def _manejar_error(_: Request, e: ErrorApi):
    return _error(e.estado, e.codigo, e.mensaje)


@app.exception_handler(StarletteHTTPException)
async def _manejar_http(_: Request, e: StarletteHTTPException):
    codigo = {404: "no_encontrado", 405: "pedido_invalido"}.get(e.status_code, "pedido_invalido")
    return _error(e.status_code, codigo, str(e.detail))


@app.exception_handler(RequestValidationError)
async def _manejar_validacion(_: Request, e: RequestValidationError):
    return _error(400, "pedido_invalido", "El pedido no tiene la forma esperada.")


def _autorizar(authorization: str = Header(default="")) -> None:
    if not TOKEN:
        return
    dado = authorization.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(dado.encode(), TOKEN.encode()):
        raise ErrorApi("token_invalido", "Falta el token o no es válido.")


WEB = (Path(__file__).parent / "web" / "index.html").read_text(encoding="utf-8")


@app.get("/", include_in_schema=False)
def web():
    """Mini web para probar el lector (se apaga con LECTOR_DNI_SIN_WEB=1)."""
    if SIN_WEB:
        raise ErrorApi("no_encontrado", "No hay nada acá.")
    return HTMLResponse(WEB, headers={
        "Content-Security-Policy": "default-src 'self'; img-src 'self' blob: data:; style-src 'unsafe-inline'; "
                                   "script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'",
        "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"})


@app.get("/salud", response_model=modelos.Salud, tags=["estado"])
def salud():
    """Estado del servidor y modelos de Tesseract instalados."""
    return {"ok": True, "version": __version__, "tesseract": tesseract.disponible(),
            "idiomas": sorted(tesseract.idiomas())}


def _tope(datos: bytes) -> bytes:
    if len(datos) > MAX_BYTES:
        raise ErrorApi("foto_muy_pesada", f"Cada foto puede pesar hasta {MAX_BYTES // (1024 * 1024)} MB.")
    return datos


def _de_base64(valor: str) -> bytes:
    v = valor.strip()
    if v.startswith("data:"):
        v = v.split(",", 1)[-1]
    if len(v) > MAX_BYTES * 4 // 3 + 8:
        raise ErrorApi("foto_muy_pesada", f"Cada foto puede pesar hasta {MAX_BYTES // (1024 * 1024)} MB.")
    try:
        return _tope(base64.b64decode(v + "=" * (-len(v) % 4), altchars=b"-_" if ("-" in v or "_" in v) else None,
                                      validate=False))
    except (binascii.Error, ValueError) as e:
        raise ErrorApi("base64_invalido", "Una de las fotos no es base64 válido.") from e


def _esperado(valor) -> dict | None:
    if valor is None or valor == "":
        return None
    if isinstance(valor, str):
        try:
            valor = json.loads(valor)
        except ValueError as e:
            raise ErrorApi("esperado_invalido", "«esperado» tiene que ser JSON, por ejemplo {\"numero\": \"30123456\"}.") from e
    try:
        return comparar.validar(valor)
    except comparar.EsperadoInvalido as e:
        raise ErrorApi("esperado_invalido", str(e)) from e


async def _fotos_del_pedido(request: Request) -> tuple[list[bytes], modelos.PedidoBase64 | None, dict | None]:
    tipo = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if tipo == "application/json":
        cuerpo = await request.body()
        try:
            p = modelos.PedidoBase64.model_validate_json(cuerpo)
        except ValidationError as e:
            if any(err["loc"][:1] == ("esperado",) for err in e.errors()):
                raise ErrorApi("esperado_invalido", "«esperado» sólo admite numero, apellido, nombres, sexo, "
                                                    "nacimiento y cuil, como texto.") from e
            raise ErrorApi("pedido_invalido", "El JSON tiene que traer «frente», «dorso» o «fotos» en base64.") from e
        valores = [x for x in (p.frente, p.dorso) if x] + p.fotos
        if len(valores) > MAX_FOTOS:
            raise ErrorApi("demasiadas_fotos", f"Hasta {MAX_FOTOS} fotos por pedido.")
        esperado = _esperado(p.esperado.model_dump(exclude_none=True)) if p.esperado else None
        return [_de_base64(x) for x in valores], p, esperado
    if tipo in ("multipart/form-data", "application/x-www-form-urlencoded"):
        form = await request.form(max_files=MAX_FOTOS + 1, max_fields=10)
        # «frente», «dorso», «fotos», «foto» y también «fotos[0]», «fotos[]» (PHP, formularios HTML).
        nombres = ("frente", "dorso", "fotos", "foto")
        archivos = [v for k, v in form.multi_items() if k.split("[", 1)[0] in nombres and hasattr(v, "read")]
        if len(archivos) > MAX_FOTOS:
            raise ErrorApi("demasiadas_fotos", f"Hasta {MAX_FOTOS} fotos por pedido.")
        esperado = _esperado(form.get("esperado") if isinstance(form.get("esperado"), str) else None)
        return [_tope(await f.read(MAX_BYTES + 1)) for f in archivos], None, esperado
    raise ErrorApi("formato_no_soportado", "Mandá las fotos como multipart/form-data o JSON con base64.")


def _leer_con_cupo(fotos: list[bytes], exhaustivo: bool, recortes: bool, esperado: dict | None) -> lector.Lectura:
    # Espera su turno en el hilo de trabajo, no en el event loop.
    if not _cupos.acquire(timeout=30):
        raise ErrorApi("ocupado", "Hay muchas lecturas en curso, probá de nuevo en un rato.")
    try:
        return lector.leer(fotos, exhaustivo=exhaustivo, recortes=recortes, esperado=esperado)
    finally:
        _cupos.release()


_CUERPO = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {"schema": {
                "type": "object",
                "properties": {
                    "frente": {"type": "string", "format": "binary", "description": "Foto del frente."},
                    "dorso": {"type": "string", "format": "binary", "description": "Foto del dorso."},
                    "fotos": {"type": "array", "items": {"type": "string", "format": "binary"},
                              "description": "Fotos o PDF en cualquier orden (el lector detecta el lado)."},
                    "esperado": {"type": "string", "description": "JSON con lo que declaró la persona "
                                 "(numero, apellido, nombres, sexo, nacimiento, cuil) para compararlo."},
                },
            }},
            "application/json": {"schema": {"$ref": "#/components/schemas/PedidoBase64"}},
        },
    },
}
_ERRORES = {c: {"model": modelos.Error} for c in sorted(set(CODIGOS.values()) - {404})}


@app.post("/v1/leer", dependencies=[Depends(_autorizar)], response_model=modelos.Lectura, tags=["lectura"],
          openapi_extra=_CUERPO, responses=_ERRORES, summary="Leer un DNI")
async def leer(request: Request, exhaustivo: bool = False, recortes: bool = False):
    """Lee el DNI de una o más fotos (JPG, PNG, WebP, HEIC) o un PDF escaneado. Frente y dorso pueden
    ir en cualquier orden, o juntos en la misma foto o página. Hasta 4 archivos. Con `recortes=1`
    también devuelve la tarjeta enderezada de cada lado y la cara del frente. Con el campo `esperado`
    compara lo leído con lo que declaró la persona y responde `comparacion`."""
    fotos, json_, esperado = await _fotos_del_pedido(request)
    if not fotos:
        raise ErrorApi("sin_fotos", "Mandá al menos una foto («frente», «dorso» o «fotos»).")
    r = await run_in_threadpool(_leer_con_cupo, fotos, exhaustivo or bool(json_ and json_.exhaustivo),
                                recortes or bool(json_ and json_.recortes), esperado)
    log.info("lectura confianza=%s fuentes=%s ms=%d", r.confianza,
             ",".join(k for k, v in r.verificaciones.items() if v is True), r.ms)
    return JSONResponse(r.a_dict(), headers={"Cache-Control": "no-store"})


# El modelo del cuerpo JSON no aparece en un parámetro: se suma a mano a los componentes.
_openapi_original = app.openapi


def _openapi():
    if app.openapi_schema:
        return app.openapi_schema
    esquema = _openapi_original()
    componentes = esquema.setdefault("components", {}).setdefault("schemas", {})
    componentes["PedidoBase64"] = modelos.PedidoBase64.model_json_schema(ref_template="#/components/schemas/{model}")
    seguridad = esquema["components"].setdefault("securitySchemes", {})
    seguridad["token"] = {"type": "http", "scheme": "bearer",
                          "description": "Sólo si el servidor tiene LECTOR_DNI_TOKEN."}
    esquema["paths"]["/v1/leer"]["post"]["security"] = [{"token": []}, {}]
    app.openapi_schema = esquema
    return esquema


app.openapi = _openapi
