"""Código PDF417 del DNI argentino.

Hay dos formatos en la calle:

- DNI tarjeta desde 2012 (código en el frente), 8 o 9 campos separados por «@»:
      00412345678@GOMEZ@MARIA LAURA@F@30123456@A@12/05/1985@20/08/2016@277
      trámite     apellido nombres sexo número ejemplar nacimiento emisión (código interno)

- DNI tarjeta 2009-2012 (código en el dorso), empieza con «@»:
      @30123456    @A@1@GOMEZ@MARIA LAURA@ARGENTINA@12/05/1985@F@20/08/2011@00012345678@7051 @20/08/2026@...
      número ejemplar ? apellido nombres nacionalidad nacimiento sexo emisión trámite oficina vencimiento

Primero se lee por posición; si un campo no tiene la forma esperada (hay variantes con campos de más),
se busca por forma: fecha, sexo, número de 7 u 8 cifras, trámite de 11.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime

RE_FECHA = re.compile(r"^\d{2}/\d{2}/\d{4}$")
RE_NUMERO = re.compile(r"^[A-Z]?\d{7,9}$")  # algunos DNI de extranjeros llevan una letra adelante
RE_TRAMITE = re.compile(r"^\d{10,12}$")


@dataclass
class CodigoDNI:
    formato: str  # "2012" (frente) o "2009" (dorso)
    numero: str
    apellido: str
    nombres: str
    sexo: str
    nacimiento: date | None
    emision: date | None
    vencimiento: date | None
    tramite: str
    ejemplar: str
    nacionalidad: str
    crudo: str


def _fecha(s: str) -> date | None:
    s = s.strip()
    if not RE_FECHA.match(s):
        return None
    try:
        return datetime.strptime(s, "%d/%m/%Y").date()
    except ValueError:
        return None


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().upper()


def _numero(s: str) -> str:
    s = s.strip().replace(".", "").replace(" ", "").upper()
    return s if RE_NUMERO.match(s) else ""


def parsear(crudo: str) -> CodigoDNI | None:
    """Interpreta el texto del PDF417. None si no es el de un DNI argentino."""
    t = crudo.replace("\r", "").replace("\n", "").strip()
    # Hay lectores que devuelven «"» en lugar de «@» (teclados con distribución inglesa).
    if t.count("@") < 5 and t.count('"') >= 5:
        t = t.replace('"', "@")
    if t.count("@") < 5:
        return None
    f = [c.strip() for c in t.split("@")]

    if t.startswith("@"):
        c = _parsear_2009(f, crudo)
    else:
        c = _parsear_2012(f, crudo)
    if c is None:
        c = _parsear_por_forma(f, crudo)
    if c is None or not c.numero or c.nacimiento is None:
        return None
    return c


def _parsear_2012(f: list[str], crudo: str) -> CodigoDNI | None:
    if len(f) < 8:
        return None
    numero, nac, emi = _numero(f[4]), _fecha(f[6]), _fecha(f[7])
    sexo = f[3].upper()
    if not numero or nac is None or sexo not in ("M", "F", "X"):
        return None
    return CodigoDNI("2012", numero.lstrip("0"), _texto(f[1]), _texto(f[2]), sexo, nac, emi, None,
                     f[0] if RE_TRAMITE.match(f[0]) else "", f[5][:2].upper(), "", crudo)


def _parsear_2009(f: list[str], crudo: str) -> CodigoDNI | None:
    if len(f) < 13:
        return None
    numero, nac, emi, ven = _numero(f[1]), _fecha(f[7]), _fecha(f[9]), _fecha(f[12])
    sexo = f[8].upper()
    if not numero or nac is None or sexo not in ("M", "F", "X"):
        return None
    return CodigoDNI("2009", numero.lstrip("0"), _texto(f[4]), _texto(f[5]), sexo, nac, emi, ven,
                     f[10] if RE_TRAMITE.match(f[10]) else "", f[2][:2].upper(), _texto(f[6]), crudo)


def _parsear_por_forma(f: list[str], crudo: str) -> CodigoDNI | None:
    """Último recurso: los campos están, pero no en el orden conocido."""
    fechas = [(i, _fecha(x)) for i, x in enumerate(f) if _fecha(x)]
    numeros = [(i, _numero(x)) for i, x in enumerate(f) if _numero(x) and not RE_TRAMITE.match(x)]
    sexos = [i for i, x in enumerate(f) if x.upper() in ("M", "F", "X")]
    if not fechas or not numeros:
        return None
    fechas.sort(key=lambda p: p[1])
    nac = fechas[0][1]
    emi = fechas[1][1] if len(fechas) > 1 else None
    ven = fechas[-1][1] if len(fechas) > 2 else None
    # Apellido y nombres: los dos primeros campos de sólo letras.
    letras = [x for x in f if re.fullmatch(r"[A-ZÑÁÉÍÓÚÜ' .-]{2,}", x.upper()) and x.upper() not in ("ARGENTINA",)]
    tramite = next((x for x in f if RE_TRAMITE.match(x)), "")
    return CodigoDNI("desconocido", numeros[0][1].lstrip("0"),
                     _texto(letras[0]) if letras else "", _texto(letras[1]) if len(letras) > 1 else "",
                     f[sexos[0]].upper() if sexos else "", nac, emi, ven, tramite, "", "", crudo)
