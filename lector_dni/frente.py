"""Lectura del texto impreso del frente con Tesseract. Sola tiene confianza baja (no hay dígitos de
control), pero en el DNI nuevo (sin PDF417 en el frente) es la segunda fuente que confirma la MRZ.

Formatos: DNI tarjeta 2012 (fechas «12 MAY/ MAY 1985») y DNI nuevo (fechas «12.05.1985», «Ejemplar A»)."""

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
    ejemplar: str = ""
    nuevo: bool = False  # fechas numéricas con puntos: el diseño nuevo, sin PDF417 en el frente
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


def _fecha_etiquetada(renglones: list[str], etiquetas: tuple[str, ...], hasta: tuple[str, ...]) -> date | None:
    """La primera fecha que aparece después de la etiqueta (p. ej. «Fecha de nacimiento»), sin pasar a la
    etiqueta siguiente. En el DNI nuevo la etiqueta y el dato están en columnas: el OCR los separa unos
    renglones."""
    for i, r in enumerate(renglones):
        if any(e in r for e in etiquetas):
            for j, sig in enumerate(renglones[i:i + 9]):
                if j > 0 and any(h in sig for h in hasta):
                    break
                f = _fechas(sig)
                if f:
                    return f[0]
    return None


def _despues_de(renglones: list[str], *etiquetas: str) -> str:
    """El primer renglón con letras que viene después de la etiqueta («Apellido / Surname»)."""
    for i, r in enumerate(renglones):
        if any(re.search(e, r) for e in etiquetas):
            # A veces el dato está en el mismo renglón, después de la etiqueta.
            for siguiente in renglones[i + 1:i + 3]:
                s = re.sub(r"[^A-ZÑ' -]", "", siguiente).strip()
                if len(s.replace(" ", "")) >= 3 and not any(k in s for k in CLAVES) and "NAME" not in s:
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

    f.nuevo = bool(re.search(r"(?<!\d)\d{2}\.\d{2}\.(?:19|20)\d{2}(?!\d)", t))
    fechas = sorted(set(_fechas(t)))
    pasadas = [x for x in fechas if x <= hoy]
    futuras = [x for x in fechas if x > hoy]
    if futuras:
        f.vencimiento = futuras[-1]
    elif len(pasadas) > 2:
        f.vencimiento = pasadas[-1]
    # Emisión y vencimiento comparten día y mes (el DNI vence a los 5, 10 o 15 años): esa fecha pasada
    # es la emisión, nunca el nacimiento.
    if f.vencimiento:
        par = [x for x in pasadas if x != f.vencimiento and (x.day, x.month) == (f.vencimiento.day, f.vencimiento.month)
               and f.vencimiento.year - x.year in (5, 10, 15)]
        if par:
            f.emision = par[-1]
    resto = [x for x in pasadas if x not in (f.emision, f.vencimiento)]
    nac = _fecha_etiquetada(renglones, ("NACIMIENTO", "BIRTH"), ("EMISION", "ISSUE", "VENCIMIENTO", "EXPIRY", "DOCUMENTO"))
    if nac and nac <= hoy and nac not in (f.emision, f.vencimiento):
        f.nacimiento = nac
    elif resto:
        f.nacimiento = resto[0]
    if not f.emision:
        posteriores = [x for x in resto if f.nacimiento and x > f.nacimiento]
        f.emision = posteriores[-1] if posteriores else None

    f.apellido = _despues_de(renglones, r"APELLIDO", r"SURNAME")
    f.nombres = _despues_de(renglones, r"NOMBRE", r"(?<!SUR)NAME\b")
    if f.nombres == f.apellido:
        f.nombres = ""
    sexo = re.search(r"SEXO[^A-Z]*(?:SEX)?[^A-Z]*\n?\s*([MFX])\b", t)
    if not sexo:  # DNI nuevo: «Sexo/ Nacionalidad/ … F ARGENTINA»
        sexo = re.search(r"(?m)^\W*([MFX])\s+(?:ARGENTIN|[A-Z]{4,})", t)
    f.sexo = sexo.group(1) if sexo else ""
    ejemplar = re.search(r"EJEMPLAR\W{0,3}([A-H])\b", t)
    f.ejemplar = ejemplar.group(1) if ejemplar else ""
    return f
