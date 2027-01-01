"""Modelos de la API (pydantic): la única fuente del esquema de la respuesta. De acá salen
`esquema/lectura.schema.json` y `esquema/openapi.json` (empaquetar/exportar_esquemas.py), que usan
los clientes y cualquiera que quiera generar el suyo."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Fuente = Literal["pdf417", "mrz", "ocr"]
CodigoAviso = Literal[
    "imagen_invalida", "sin_tesseract", "sin_pdf417", "sin_mrz", "fuentes_no_coinciden",
    "nombres_sin_verificar", "dni_vencido", "foto_movida", "reflejo", "tiempo_agotado",
]


class Datos(BaseModel):
    """Datos impresos del DNI. Lo que no se leyó va como cadena vacía."""
    numero: str = Field("", description="Sin puntos ni ceros adelante.", examples=["30123456"])
    apellido: str = ""
    nombres: str = ""
    sexo: Literal["M", "F", "X", ""] = ""
    nacimiento: str = Field("", description="AAAA-MM-DD", examples=["1985-05-12"])
    emision: str = Field("", description="AAAA-MM-DD")
    vencimiento: str = Field("", description="AAAA-MM-DD")
    tramite: str = Field("", description="Número de trámite (11 dígitos).")
    ejemplar: str = Field("", description="Letra del ejemplar (A, B, C…).")
    nacionalidad: str = ""
    cuil: str = Field("", description="CUIL impreso en el dorso (11 dígitos), validado con su verificador.")


class Verificaciones(BaseModel):
    pdf417: bool = Field(description="Se leyó el código PDF417.")
    mrz: bool = Field(description="Se leyó la MRZ y cierran sus cuatro dígitos de control.")
    mrz_controles: dict[str, bool] = Field(default_factory=dict,
                                           description="numero, nacimiento, vencimiento y compuesto.")
    mrz_corregida: bool = Field(False, description="Un campo de la MRZ se tomó de un candidato confirmado por otra fuente.")
    ocr_frente: bool = Field(False, description="Se leyó el texto impreso del frente.")
    cuil: bool = Field(False, description="Se leyó el CUIL y cierra su dígito verificador.")
    coinciden: dict[str, bool] = Field(default_factory=dict,
                                       description="Por campo: si las fuentes que lo leyeron dicen lo mismo.")


class Imagen(BaseModel):
    indice: int
    lado: Literal["frente", "dorso", "ambos", "desconocido"]
    tarjeta_encontrada: bool
    tarjetas: int = Field(0, description="Tarjetas encontradas (2: frente y dorso en la misma foto o página).")
    paginas: int = Field(1, description="Páginas, si era un PDF.")
    nitidez: float = Field(description="Varianza del laplaciano; menos de 60 es una foto movida.")
    reflejo: float = Field(description="Fracción de píxeles quemados.")
    hallazgos: list[Fuente]


class Aviso(BaseModel):
    codigo: CodigoAviso
    mensaje: str


class Recortes(BaseModel):
    """Sólo si se piden (?recortes=1). JPEG en data URL («data:image/jpeg;base64,…»)."""
    frente: str | None = Field(None, description="El frente enderezado y derecho (1600 × 1009).")
    dorso: str | None = Field(None, description="El dorso enderezado y derecho.")
    cara: str | None = Field(None, description="La foto de la persona, recortada del frente (3:4).")


Coincidencia = Literal["si", "parcial", "no", "sin_leer"]


class Esperado(BaseModel):
    """Lo que declaró la persona (por ejemplo, en un formulario), para compararlo con lo leído."""
    model_config = ConfigDict(extra="forbid", coerce_numbers_to_str=True)
    numero: str | None = Field(None, examples=["30123456"])
    apellido: str | None = None
    nombres: str | None = None
    sexo: str | None = Field(None, description="M, F o X.")
    nacimiento: str | None = Field(None, description="AAAA-MM-DD o DD/MM/AAAA.")
    cuil: str | None = Field(None, description="Con o sin guiones.")


class Comparacion(BaseModel):
    """Sólo si se pasa «esperado». Los nombres se comparan sin tildes, mayúsculas ni orden."""
    coincide: bool = Field(description="La lectura es confiable (alta o media) y todos los campos declarados dan «si».")
    campos: dict[str, Coincidencia] = Field(
        description="Por campo declarado: si (igual), parcial (uno contenido en el otro, o una letra de "
                    "diferencia en un nombre largo), no, o sin_leer (el lector no lo leyó).")


class Lectura(BaseModel):
    """Respuesta de POST /v1/leer y salida de la CLI `lector-dni`."""
    model_config = ConfigDict(title="Lectura de un DNI argentino")

    ok: bool = Field(description="Hay número y nacimiento con confianza alta o media.")
    confianza: Literal["alta", "media", "baja", "nula"] = Field(
        description="alta: dos fuentes independientes coinciden. media: una fuente con verificación propia "
                    "(PDF417 o MRZ con controles). baja: sólo OCR o fuentes que se contradicen. nula: nada.")
    datos: Datos
    fuentes: dict[str, Fuente] = Field(description="De dónde salió cada dato.")
    edad: int | None
    vencido: bool | None
    formato: str = Field(description="2012 (código en el frente), 2009 (código en el dorso), nuevo (sin PDF417: QR en el dorso), desconocido o vacío.")
    verificaciones: Verificaciones
    imagenes: list[Imagen]
    avisos: list[Aviso]
    ms: int = Field(description="Milisegundos que tardó la lectura.")
    recortes: Recortes | None = Field(None, description="La tarjeta enderezada y la cara, si se pidieron.")
    comparacion: Comparacion | None = Field(None, description="Lo leído contra lo declarado, si se pasó «esperado».")


class PedidoBase64(BaseModel):
    """Alternativa a multipart: las fotos en base64 (o data URL), cómodo desde mobile o serverless."""
    frente: str | None = Field(None, description="Foto o PDF en base64 o «data:image/jpeg;base64,…».")
    dorso: str | None = None
    fotos: list[str] = Field(default_factory=list, description="Fotos en cualquier orden.")
    exhaustivo: bool = Field(False, description="Leer también el texto impreso del frente para cruzarlo.")
    recortes: bool = Field(False, description="Devolver la tarjeta enderezada y la cara del frente.")
    esperado: Esperado | None = Field(None, description="Lo que declaró la persona, para compararlo con lo leído.")


class Error(BaseModel):
    codigo: str = Field(description="Código estable para programar contra él.", examples=["token_invalido"])
    mensaje: str = Field(description="Explicación en castellano, para mostrar.")
    detail: str = Field(description="Igual a mensaje (compatibilidad con clientes HTTP genéricos).")


class Salud(BaseModel):
    ok: bool
    version: str
    tesseract: bool
    idiomas: list[str]
