"""Cliente de la API del lector de DNI argentino, sin dependencias (urllib de la biblioteca estándar).

    from lector_dni_cliente import Lector

    lector = Lector("https://lector.ejemplo.com", token="…")
    l = lector.leer(frente=open("frente.jpg", "rb").read(), dorso=open("dorso.jpg", "rb").read())
    if l.ok:
        print(l.datos.numero, l.datos.nacimiento)

Para leer sin servidor, instalá el motor: `pip install lector-dni` (trae OpenCV y usa Tesseract).
"""

from __future__ import annotations

import json
import uuid
import urllib.error
import urllib.request
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, Literal, Union

__version__ = "0.6.0"
__all__ = ["Lector", "Lectura", "Datos", "Verificaciones", "Imagen", "Aviso", "ErrorLector", "ORDEN_CONFIANZA"]

Confianza = Literal["alta", "media", "baja", "nula"]
ORDEN_CONFIANZA = {"nula": 0, "baja": 1, "media": 2, "alta": 3}
Foto = Union[bytes, bytearray, str, Path]


def _armar(cls, d: Any):
    d = d if isinstance(d, dict) else {}
    nombres = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in d.items() if k in nombres})


@dataclass(frozen=True)
class Datos:
    """Datos impresos. Fechas AAAA-MM-DD; lo que no se leyó, cadena vacía."""
    numero: str = ""
    apellido: str = ""
    nombres: str = ""
    sexo: str = ""
    nacimiento: str = ""
    emision: str = ""
    vencimiento: str = ""
    tramite: str = ""
    ejemplar: str = ""
    nacionalidad: str = ""
    cuil: str = ""


@dataclass(frozen=True)
class Verificaciones:
    pdf417: bool = False
    mrz: bool = False
    mrz_controles: dict = field(default_factory=dict)
    mrz_corregida: bool = False
    ocr_frente: bool = False
    cuil: bool = False
    coinciden: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Imagen:
    indice: int = 0
    lado: str = "desconocido"
    tarjeta_encontrada: bool = False
    tarjetas: int = 0
    paginas: int = 1
    nitidez: float = 0.0
    reflejo: float = 0.0
    hallazgos: list = field(default_factory=list)


@dataclass(frozen=True)
class Aviso:
    codigo: str = ""
    mensaje: str = ""


@dataclass(frozen=True)
class Lectura:
    """Respuesta de POST /v1/leer. `crudo` es el JSON tal cual vino."""
    ok: bool = False
    confianza: str = "nula"
    datos: Datos = field(default_factory=Datos)
    fuentes: dict = field(default_factory=dict)
    edad: int | None = None
    vencido: bool | None = None
    formato: str = ""
    verificaciones: Verificaciones = field(default_factory=Verificaciones)
    imagenes: list = field(default_factory=list)
    avisos: list = field(default_factory=list)
    ms: int = 0
    recortes: dict | None = None  # frente, dorso y cara como data URL JPEG (si se pidieron)
    comparacion: dict | None = None  # {"coincide": bool, "campos": {campo: si|parcial|no|sin_leer}} (con esperado)
    crudo: dict = field(default_factory=dict, repr=False, compare=False)

    @classmethod
    def desde_dict(cls, d: dict) -> "Lectura":
        return cls(
            ok=bool(d.get("ok")), confianza=d.get("confianza") or "nula",
            datos=_armar(Datos, d.get("datos")), fuentes=d.get("fuentes") or {},
            edad=d.get("edad"), vencido=d.get("vencido"), formato=d.get("formato") or "",
            verificaciones=_armar(Verificaciones, d.get("verificaciones")),
            imagenes=[_armar(Imagen, i) for i in d.get("imagenes") or []],
            avisos=[_armar(Aviso, a) for a in d.get("avisos") or []],
            ms=int(d.get("ms") or 0), recortes=d.get("recortes"),
            comparacion=d.get("comparacion"), crudo=d,
        )

    def tiene(self, codigo: str) -> bool:
        """Si la lectura trae el aviso (p. ej. "fuentes_no_coinciden")."""
        return any(a.codigo == codigo for a in self.avisos)

    def recorte(self, nombre: str) -> bytes | None:
        """Los bytes JPEG de un recorte: "frente", "dorso" o "cara"."""
        import base64
        url = (self.recortes or {}).get(nombre)
        return base64.b64decode(url.split(",", 1)[1]) if url else None

    def al_menos(self, confianza: Confianza) -> bool:
        return ORDEN_CONFIANZA.get(self.confianza, 0) >= ORDEN_CONFIANZA[confianza]


class ErrorLector(Exception):
    """Error de la API. `codigo` es estable (token_invalido, sin_fotos, foto_muy_pesada, ocupado…)."""

    def __init__(self, estado: int, codigo: str, mensaje: str):
        super().__init__(f"{estado} {mensaje}" if estado else mensaje)
        self.estado, self.codigo, self.mensaje = estado, codigo, mensaje


def _bytes(f: Foto) -> bytes:
    if isinstance(f, (bytes, bytearray)):
        return bytes(f)
    return Path(f).read_bytes()


def _tipo(datos: bytes) -> tuple[str, str]:
    if datos[:4] == b"%PDF":
        return "application/pdf", "pdf"
    if datos[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png", "png"
    if datos[8:12] in (b"heic", b"heix", b"mif1"):
        return "image/heic", "heic"
    if datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
        return "image/webp", "webp"
    return "image/jpeg", "jpg"


class Lector:
    """Cliente de la API (la imagen Docker o `lector-dni servir`)."""

    def __init__(self, url: str, token: str | None = None, espera: float = 60):
        self.url, self.token, self.espera = url.rstrip("/"), token or None, espera

    def leer(self, *fotos: Foto, frente: Foto | None = None, dorso: Foto | None = None,
             exhaustivo: bool = False, recortes: bool = False, esperado: dict | None = None) -> Lectura:
        """Fotos (bytes o rutas) en cualquier orden, o `frente=`/`dorso=`. JPG, PNG, WebP, HEIC o PDF.
        `recortes=True` devuelve también la tarjeta enderezada y la cara (ver `recorte()`).
        `esperado`: lo que declaró la persona ({"numero": ..., "apellido": ..., "nombres": ..., "sexo": ...,
        "nacimiento": ..., "cuil": ...}) para compararlo; la respuesta trae `comparacion`."""
        partes = [("frente", frente), ("dorso", dorso)] + [("fotos", f) for f in fotos]
        partes = [(c, _bytes(f)) for c, f in partes if f is not None]
        if not partes:
            raise ErrorLector(0, "sin_fotos", "Mandá al menos una foto.")
        limite = f"lector-dni-{uuid.uuid4().hex}"
        cuerpo = bytearray()
        for i, (campo, datos) in enumerate(partes):
            tipo, ext = _tipo(datos)
            cuerpo += (f'--{limite}\r\nContent-Disposition: form-data; name="{campo}"; filename="foto{i}.{ext}"\r\n'
                       f"Content-Type: {tipo}\r\n\r\n").encode()
            cuerpo += datos + b"\r\n"
        if esperado is not None:
            cuerpo += (f'--{limite}\r\nContent-Disposition: form-data; name="esperado"\r\n'
                       f"Content-Type: application/json; charset=utf-8\r\n\r\n").encode()
            cuerpo += json.dumps(esperado, ensure_ascii=False).encode() + b"\r\n"
        cuerpo += f"--{limite}--\r\n".encode()
        cabeceras = {"Content-Type": f"multipart/form-data; boundary={limite}", "Accept": "application/json",
                     "User-Agent": f"lector-dni-cliente-python/{__version__}"}
        if self.token:
            cabeceras["Authorization"] = f"Bearer {self.token}"
        q = "&".join(p for si, p in ((exhaustivo, "exhaustivo=1"), (recortes, "recortes=1")) if si)
        url = self.url + "/v1/leer" + ("?" + q if q else "")
        pedido = urllib.request.Request(url, data=bytes(cuerpo), headers=cabeceras, method="POST")
        try:
            with urllib.request.urlopen(pedido, timeout=self.espera) as r:
                return Lectura.desde_dict(json.loads(r.read()))
        except urllib.error.HTTPError as e:
            try:
                p = json.loads(e.read() or b"{}")
            except ValueError:
                p = {}
            raise ErrorLector(e.code, p.get("codigo", ""), p.get("mensaje") or p.get("detail") or str(e)) from None

    def salud(self) -> dict:
        with urllib.request.urlopen(self.url + "/salud", timeout=self.espera) as r:
            return json.loads(r.read())
