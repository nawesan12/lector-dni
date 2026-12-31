"""Lectura del texto impreso del frente con Tesseract: el último recurso, cuando no hay código ni MRZ
(DNI viejos, código dañado, foto con reflejo justo encima). Lo que sale de acá tiene confianza baja."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date

MESES = {
    "ENE": 1, "JAN": 1, "FEB": 2, "MAR": 3, "ABR": 4, "APR": 4, "MAY": 5, "JUN": 6, "JUL": 7,
    "AGO": 8, "AUG": 8, "SEP": 9, "SET": 9, "OCT": 10, "NOV": 11, "DIC": 12, "DEC": 12,
}
CLAVES = ("REPUBLICA", "ARGENTINA", "MERCOSUR", "DOCUMENTO", "NACIONAL", "IDENTIDAD", "APELLIDO",
          "NOMBRE", "SEXO", "NACIONALIDAD", "FECHA", "NACIMIENTO", "EMISION", "VENCIMIENTO", "TRAMITE")

RE_NUMERO = re.compile(r"(?<![\d.])(\d{1,2})[.,·\s]?(\d{3})[.,·\s]?(\d{3})(?![\d.])")
RE_FECHA = re.compile(r"(?<!\d)(\d{1,2})\s*([A-Z]{3})[A-Z]*\s*[/|]?\s*(?:[A-Z]{3}[A-Z]*)?\s*((?:19|20)\d{2})(?!\d)")
RE_FECHA_NUM = re.compile(r"(?<!\d)(\d{2})[/.-](\d{2})[/.-]((?:19|20)\d{2})(?!\d)")


@dataclass
class TextoFrente:
    numero: str = ""
    apellido: str = ""
    nombres: str = ""
    sexo: str = ""
    nacimiento: date | None = None
    emision: date | None = None
    vencimiento: date | None = None
    tramite: str = ""
    claves: int = 0  # cuántas palabras del DNI se reconocieron (para elegir la orientación)


def _sin_tildes(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _fechas(t: str) -> list[date]:
    out = []
    for d, m, a in RE_FECHA.findall(t):
        mes = MESES.get(m[:3].replace("0", "O"))
        if mes:
            try:
                out.append(date(int(a), mes, int(d)))
            except ValueError:
                pass
    for d, m, a in RE_FECHA_NUM.findall(t):
        try:
            out.append(date(int(a), int(m), int(d)))
        except ValueError:
            pass
    return out


def _despues_de(renglones: list[str], *etiquetas: str) -> str:
    """El primer renglón con letras que viene después de la etiqueta («Apellido / Surname»)."""
    for i, r in enumerate(renglones):
        if any(re.search(e, r) for e in etiquetas):
            # A veces el dato está en el mismo renglón, después de la etiqueta.
            for siguiente in renglones[i + 1:i + 3]:
                s = re.sub(r"[^A-ZÑ' -]", "", siguiente).strip()
                if len(s) >= 2 and not any(k in s for k in CLAVES) and "NAME" not in s:
                    return re.sub(r"\s+", " ", s)
    return ""


def parsear(texto: str, hoy: date | None = None) -> TextoFrente:
    hoy = hoy or date.today()
    t = _sin_tildes(texto.upper())
    renglones = [r.strip() for r in t.splitlines() if r.strip()]
    f = TextoFrente(claves=sum(k in t for k in CLAVES))

    # El número: con puntos (12.345.678) es el impreso; sin puntos puede ser cualquier cosa.
    candidatos = []
    for m in RE_NUMERO.finditer(t):
        n = "".join(m.groups()).lstrip("0")
        con_puntos = "." in m.group(0)
        if 6 <= len(n) <= 8:
            candidatos.append((con_puntos, len(n), n))
    if candidatos:
        f.numero = max(candidatos)[2]

    tramite = re.search(r"(?<!\d)(\d{11})(?!\d)", t.replace(" ", ""))
    f.tramite = tramite.group(1) if tramite else ""

    fechas = sorted(set(_fechas(t)))
    pasadas = [x for x in fechas if x <= hoy]
    if pasadas:
        f.nacimiento = pasadas[0]
        if len(pasadas) > 1:
            f.emision = pasadas[-1]
    futuras = [x for x in fechas if x > hoy]
    if futuras:
        f.vencimiento = futuras[-1]
    elif len(pasadas) > 2:
        f.vencimiento = pasadas[-1]
        f.emision = pasadas[-2]

    f.apellido = _despues_de(renglones, r"APELLIDO", r"SURNAME")
    f.nombres = _despues_de(renglones, r"NOMBRE", r"(?<!SUR)NAME\b")
    if f.nombres == f.apellido:
        f.nombres = ""
    sexo = re.search(r"SEXO[^A-Z]*(?:SEX)?[^A-Z]*\n?\s*([MFX])\b", t)
    f.sexo = sexo.group(1) if sexo else ""
    return f
