"""API HTTP del lector.

    POST /v1/leer      multipart: «frente» y/o «dorso», o una o más «fotos» (en cualquier orden)
                       ?exhaustivo=1 además lee el texto del frente para cruzarlo
    GET  /salud        estado y si Tesseract está instalado
    GET  /             mini web para probarlo desde el navegador o el celular

Configuración por entorno:

    LECTOR_DNI_TOKEN          si está, se exige «Authorization: Bearer <token>»
    LECTOR_DNI_CONCURRENCIA   lecturas a la vez (por defecto 2; cada una usa un núcleo un par de segundos)
    LECTOR_DNI_MAX_MB         tamaño máximo por foto (por defecto 10)
    LECTOR_DNI_SIN_WEB        1 para no servir la mini web de prueba en «/»

Privacidad: las fotos se procesan en memoria y no se guardan ni se registran; los logs no llevan datos
del DNI. La respuesta va con «Cache-Control: no-store».
"""

from __future__ import annotations

import hmac
import logging
import os
import threading

from fastapi import Depends, FastAPI, Header, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse
from pathlib import Path

from . import __version__, lector, tesseract

log = logging.getLogger("lector_dni")

TOKEN = os.environ.get("LECTOR_DNI_TOKEN", "")
CONCURRENCIA = int(os.environ.get("LECTOR_DNI_CONCURRENCIA", "2"))
MAX_BYTES = int(float(os.environ.get("LECTOR_DNI_MAX_MB", "10")) * 1024 * 1024)
MAX_FOTOS = 4

_cupos = threading.BoundedSemaphore(CONCURRENCIA)

app = FastAPI(title="Lector de DNI argentino", version=__version__, docs_url="/docs", redoc_url=None)

if not TOKEN:
    log.warning("sin LECTOR_DNI_TOKEN: cualquiera que llegue a este puerto puede usar la API")


def _autorizar(authorization: str = Header(default="")) -> None:
    if not TOKEN:
        return
    dado = authorization.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(dado.encode(), TOKEN.encode()):
        raise HTTPException(401, "Falta el token o no es válido.")


WEB = (Path(__file__).parent / "web" / "index.html").read_text(encoding="utf-8")
SIN_WEB = os.environ.get("LECTOR_DNI_SIN_WEB", "") not in ("", "0")


@app.get("/", include_in_schema=False)
def web():
    """Mini web para probar el lector (se apaga con LECTOR_DNI_SIN_WEB=1)."""
    if SIN_WEB:
        raise HTTPException(404)
    return HTMLResponse(WEB, headers={
        "Content-Security-Policy": "default-src 'self'; img-src 'self' blob:; style-src 'unsafe-inline'; "
                                   "script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'",
        "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"})


@app.get("/salud")
def salud():
    return {"ok": True, "version": __version__, "tesseract": tesseract.disponible(),
            "idiomas": sorted(tesseract.idiomas())}


async def _leer_archivo(f: UploadFile) -> bytes:
    datos = await f.read(MAX_BYTES + 1)
    if len(datos) > MAX_BYTES:
        raise HTTPException(413, f"Cada foto puede pesar hasta {MAX_BYTES // (1024 * 1024)} MB.")
    return datos


def _leer_con_cupo(fotos: list[bytes], exhaustivo: bool) -> lector.Lectura:
    # Espera su turno en el hilo de trabajo, no en el event loop.
    if not _cupos.acquire(timeout=30):
        raise HTTPException(503, "Hay muchas lecturas en curso, probá de nuevo en un rato.")
    try:
        return lector.leer(fotos, exhaustivo=exhaustivo)
    finally:
        _cupos.release()


@app.post("/v1/leer", dependencies=[Depends(_autorizar)])
async def leer(request: Request, exhaustivo: bool = False):
    form = await request.form(max_files=MAX_FOTOS, max_fields=10)
    # «frente», «dorso», «fotos», «foto» y también «fotos[0]», «fotos[]» (PHP, formularios HTML).
    nombres = ("frente", "dorso", "fotos", "foto")
    archivos = [v for k, v in form.multi_items()
                if k.split("[", 1)[0] in nombres and hasattr(v, "read")]
    if not archivos:
        raise HTTPException(400, "Mandá al menos una foto («frente», «dorso» o «fotos»).")
    if len(archivos) > MAX_FOTOS:
        raise HTTPException(400, f"Hasta {MAX_FOTOS} fotos por pedido.")
    fotos = [await _leer_archivo(f) for f in archivos]

    r = await run_in_threadpool(_leer_con_cupo, fotos, exhaustivo)
    log.info("lectura confianza=%s fuentes=%s ms=%d", r.confianza,
             ",".join(k for k, v in r.verificaciones.items() if v is True), r.ms)
    return JSONResponse(r.a_dict(), headers={"Cache-Control": "no-store"})
