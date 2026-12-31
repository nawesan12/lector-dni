"""Zona de lectura mecánica (MRZ) del dorso del DNI argentino: formato TD1 de la OACI (Doc 9303).

Son tres renglones de 30 caracteres:

    IDARG12345678<0<<<<<<<<<<<<<<<      tipo, país, número (9) + control, opcional (15)
    9003151M3505206ARG<<<<<<<<<<<4      nacimiento + control, sexo, vencimiento + control, nacionalidad, opcional, control compuesto
    PEREZ<<JUAN<CARLOS<<<<<<<<<<<<      apellido<<nombres

Cada campo numérico trae su dígito de control (pesos 7-3-1), así que una lectura de Tesseract se puede
corregir y, sobre todo, confirmar: si los controles cierran, el dato es el impreso.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

LARGO = 30

# Confusiones típicas del OCR en la MRZ. En un lugar numérico, las letras que parecen números; en uno
# alfabético, al revés.
A_NUMERO = str.maketrans({"O": "0", "Q": "0", "D": "0", "U": "0", "I": "1", "L": "1", "T": "1", "Z": "2",
                          "S": "5", "B": "8", "G": "6", "A": "4", "E": "8", "C": "0", "K": "<"})
A_LETRA = str.maketrans({"0": "O", "1": "I", "2": "Z", "4": "A", "5": "S", "6": "G", "8": "B"})

# Para corregir un campo que no cierra: con qué se suele confundir cada dígito.
PARECIDOS = {
    "0": "86", "1": "74", "2": "7", "3": "8", "4": "1", "5": "6", "6": "58", "7": "12", "8": "306", "9": "8",
}


def digito_control(s: str) -> int:
    pesos = (7, 3, 1)
    total = 0
    for i, c in enumerate(s):
        if c.isdigit():
            v = int(c)
        elif "A" <= c <= "Z":
            v = ord(c) - 55
        else:  # "<"
            v = 0
        total += v * pesos[i % 3]
    return total % 10


def cierra(campo: str, control: str) -> bool:
    return control.isdigit() and digito_control(campo) == int(control)


@dataclass
class MRZ:
    renglones: list[str]
    numero: str = ""
    nacimiento: date | None = None
    vencimiento: date | None = None
    sexo: str = ""
    nacionalidad: str = ""
    apellido: str = ""
    nombres: str = ""
    opcional: str = ""
    controles: dict[str, bool] = field(default_factory=dict)
    corregido: bool = False  # se usó un candidato confirmado por otra fuente
    # Valores que cerrarían un campo que no cierra (cambiando un carácter): sólo para cruzar.
    candidatos: dict[str, list[str]] = field(default_factory=dict)
    # Los campos crudos (ya corregidos), para fusionar varias lecturas.
    campos: dict[str, str] = field(default_factory=dict)
    campos_sust: dict[str, int] = field(default_factory=dict)
    textos: list[str] = field(default_factory=list)  # lo que devolvió el OCR (para buscar el CUIL)
    giro: int | None = None  # 0 o 180 si se leyó sobre la tarjeta recortada (para enderezar el recorte)

    @property
    def valido(self) -> bool:
        """Los cuatro controles cierran: número, nacimiento, vencimiento y el compuesto."""
        return bool(self.controles) and all(self.controles.values())

    @property
    def puntaje(self) -> int:
        return sum(self.controles.values())


def _limpiar(renglon: str) -> str:
    r = renglon.upper().replace(" ", "")
    # Lo que Tesseract suele poner en lugar de «<».
    r = re.sub(r"[«‹(\[{|]", "<", r)
    return re.sub(r"[^A-Z0-9<]", "", r)


def _a_largo(r: str) -> str:
    return (r + "<" * LARGO)[:LARGO]


RE_DOC = re.compile(r"^\d{7,8}<{1,2}$")


def _sustituciones(s: str) -> int:
    # La «O» por cero es tan común (y tan segura) que no cuenta.
    return sum(1 for c in s if c.isalpha() and c not in "OQ")


def _numerico(s: str) -> str:
    return s.translate(A_NUMERO)


def _fecha(aammdd: str, futura: bool, hoy: date) -> date | None:
    if not re.fullmatch(r"\d{6}", aammdd):
        return None
    aa, mm, dd = int(aammdd[:2]), int(aammdd[2:4]), int(aammdd[4:])
    if futura:  # vencimiento: siempre del siglo XXI
        anio = 2000 + aa
    else:  # nacimiento: no puede ser futura
        anio = 2000 + aa if 2000 + aa <= hoy.year else 1900 + aa
    try:
        f = date(anio, mm, dd)
    except ValueError:
        return None
    if not futura and f > hoy:
        try:
            f = date(anio - 100, mm, dd)
        except ValueError:
            return None
    return f


def _nombres(r3: str) -> tuple[str, str]:
    r3 = r3.rstrip("<")
    # Relleno leído como «K» al final (KKKK) o pegado a los «<».
    r3 = re.sub(r"(?:<K|K<|KK)[<K]*$", "", r3)
    partes = r3.split("<<", 1)
    apellido = partes[0].replace("<", " ").strip().translate(A_LETRA)
    nombres = partes[1].replace("<", " ").strip().translate(A_LETRA) if len(partes) > 1 else ""
    return re.sub(r"\s+", " ", apellido), re.sub(r"\s+", " ", nombres)


def _opciones(campo: str, control: str) -> list[tuple[str, str]]:
    """Si el campo cierra, él mismo. Si no, las variantes con un carácter cambiado por uno parecido
    (del campo o del control) que sí cierran. Vacío si no hay ninguna."""
    if cierra(campo, control):
        return [(campo, control)]
    opciones = set()
    for i, c in enumerate(campo):
        for alt in PARECIDOS.get(c, ""):
            nuevo = campo[:i] + alt + campo[i + 1:]
            if cierra(nuevo, control):
                opciones.add((nuevo, control))
    for alt in PARECIDOS.get(control, ""):
        if cierra(campo, alt):
            opciones.add((campo, alt))
    return sorted(opciones)


def parsear_td1(r1: str, r2: str, r3: str, hoy: date | None = None) -> MRZ | None:
    """Arma la MRZ de tres renglones ya limpios. Devuelve None si no tiene forma de DNI argentino."""
    hoy = hoy or date.today()
    r1, r2, r3 = (_a_largo(_limpiar(r)) for r in (r1, r2, r3))
    tipo = r1[:2].replace("1", "I").replace("0", "D")
    pais = r1[2:5].translate(A_LETRA)
    if tipo[0] != "I" or pais != "ARG":
        return None
    m = MRZ(renglones=[r1, r2, r3])

    doc, c_doc = _numerico(r1[5:14]), _numerico(r1[14])
    opcional = r1[15:30]
    nac, c_nac = _numerico(r2[0:6]), _numerico(r2[6])
    sexo = r2[7].translate(A_LETRA).replace("H", "M")
    ven, c_ven = _numerico(r2[8:14]), _numerico(r2[14])
    nacionalidad = r2[15:18].translate(A_LETRA)
    opc2, c_comp = r2[18:29], _numerico(r2[29])

    # Corrección: NO se aplica. Un carácter cambiado puede cerrar el control y el compuesto con un
    # valor equivocado, así que las variantes que cierran quedan como candidatos y sólo valen si
    # coinciden con otra fuente (el PDF417 o el texto del frente). Ver lector._combinar.
    candidatos = {}
    for nombre, (valor, control) in (("numero", (doc, c_doc)), ("nacimiento", (nac, c_nac)),
                                     ("vencimiento", (ven, c_ven))):
        if not cierra(valor, control):
            vs = [v for v, _ in _opciones(valor, control)]
            if nombre == "numero":
                candidatos[nombre] = [v.replace("<", "").lstrip("0") for v in vs if RE_DOC.match(v)]
            else:
                fechas = [_fecha(v, futura=nombre == "vencimiento", hoy=hoy) for v in vs]
                candidatos[nombre] = [f.isoformat() for f in fechas if f]
    corregido = False

    # Letras que hubo que convertir a número en cada campo: con más de 2, la lectura es basura aunque
    # el control cierre (un control de módulo 10 cierra de casualidad una de cada diez veces).
    sust = {"numero": _sustituciones(r1[5:15]), "nacimiento": _sustituciones(r2[0:7]),
            "vencimiento": _sustituciones(r2[8:15])}
    compuesto = doc + c_doc + opcional + nac + c_nac + ven + c_ven + opc2
    m.controles = {
        # El DNI argentino: 7 u 8 dígitos y el resto relleno.
        "numero": cierra(doc, c_doc) and bool(RE_DOC.match(doc)) and sust["numero"] <= 2,
        "nacimiento": cierra(nac, c_nac) and sust["nacimiento"] <= 2,
        "vencimiento": cierra(ven, c_ven) and sust["vencimiento"] <= 2,
        "compuesto": cierra(compuesto, c_comp),
    }
    m.campos_sust = sust
    m.corregido = corregido
    m.campos = {"doc": doc, "c_doc": c_doc, "nac": nac, "c_nac": c_nac, "ven": ven, "c_ven": c_ven,
                "opcional": opcional, "sexo": r2[7], "nacionalidad": r2[15:18], "opc2": opc2, "c_comp": c_comp,
                "r3": r3}
    m.candidatos = candidatos
    m.numero = doc.replace("<", "").lstrip("0")
    m.nacimiento = _fecha(nac, futura=False, hoy=hoy)
    m.vencimiento = _fecha(ven, futura=True, hoy=hoy)
    m.sexo = sexo if sexo in "MFX" else ""
    if sexo == "<":
        m.sexo = "X"
    m.nacionalidad = nacionalidad
    m.opcional = opcional.strip("<")
    m.apellido, m.nombres = _nombres(r3)
    return m


def buscar(texto: str, hoy: date | None = None) -> MRZ | None:
    """Busca la MRZ en el texto que devolvió el OCR (con basura alrededor) y devuelve la mejor lectura.
    Alcanza con los dos primeros renglones (número y fechas): si el de los nombres no se leyó, queda vacío."""
    renglones = [_limpiar(r) for r in texto.splitlines()]
    renglones = [r for r in renglones if len(r) >= 20]
    mejor: MRZ | None = None
    for i in range(len(renglones) - 1):
        r1 = renglones[i]
        # El primero empieza con «I» (ID, I<) y tiene ARG cerca del principio.
        if not re.match(r"^[I1][D0O<]?.?A?R?G", r1[:6]) and "ARG" not in r1[:7]:
            continue
        # Tesseract a veces se come o agrega un carácter al principio: se alinea con «ARG».
        pos = r1.find("ARG", 0, 7)
        if pos > 2:
            r1 = r1[pos - 2:]
        elif pos == 1:
            r1 = "I" + r1
        r2 = renglones[i + 1]
        r3 = renglones[i + 2] if i + 2 < len(renglones) else ""
        # Si el «tercero» es otro primer renglón (otra lectura repetida), no son los nombres.
        if r3.startswith("IDARG"):
            r3 = ""
        m = parsear_td1(r1, r2, r3, hoy)
        if m and (mejor is None or m.puntaje > mejor.puntaje):
            mejor = m
    if mejor:
        mejor.textos = [texto]
    return mejor


def _mas_comun(valores: list[str]) -> str:
    return Counter(valores).most_common(1)[0][0] if valores else ""


def fusionar(lecturas: list[MRZ], hoy: date | None = None) -> MRZ | None:
    """Une varias lecturas de la misma MRZ (distintos modelos o preprocesados) campo por campo: de cada
    campo se toma el valor que cierra su control (el más repetido si hay varios). Como cada campo se
    verifica solo, mezclar lecturas no inventa nada; el control compuesto se recalcula sobre la unión."""
    lecturas = [m for m in lecturas if m and m.campos]
    if not lecturas:
        return None
    mejor = max(lecturas, key=lambda m: m.puntaje)
    elegido = {}
    for campo, control, nombre in (("doc", "c_doc", "numero"), ("nac", "c_nac", "nacimiento"),
                                   ("ven", "c_ven", "vencimiento")):
        buenos = [(m.campos[campo], m.campos[control]) for m in lecturas if m.controles.get(nombre)]
        if buenos:
            elegido[campo], elegido[control] = Counter(buenos).most_common(1)[0][0]
        else:
            elegido[campo], elegido[control] = mejor.campos[campo], mejor.campos[control]
    for campo in ("opcional", "opc2", "c_comp", "sexo", "nacionalidad"):
        elegido[campo] = _mas_comun([m.campos[campo] for m in lecturas])
    # El renglón de los nombres: el más repetido entre los que no tienen basura del relleno.
    limpios = [m.campos["r3"] for m in lecturas if "<<" in m.campos["r3"].strip("<")
               and not re.search(r"[KC]{2}|<[KC]|[KC]<", m.campos["r3"].rstrip("<"))]
    r3 = _mas_comun(limpios) or mejor.campos["r3"]
    r1 = "IDARG" + elegido["doc"] + elegido["c_doc"] + elegido["opcional"]
    r2 = (elegido["nac"] + elegido["c_nac"] + elegido["sexo"] + elegido["ven"] + elegido["c_ven"] +
          elegido["nacionalidad"] + elegido["opc2"] + elegido["c_comp"])
    m = parsear_td1(r1, r2, r3, hoy)
    textos = [t for x in lecturas for t in x.textos]
    if m is None:
        mejor.textos = textos
        return mejor
    m.textos = textos
    # Si una lectura sola cerraba el compuesto y la unión no, se queda la mejor (no empeorar).
    if mejor.puntaje > m.puntaje:
        mejor.textos = textos
        return mejor
    for nombre in ("numero", "nacimiento", "vencimiento"):
        if not m.controles[nombre]:
            m.candidatos[nombre] = sorted({c for x in lecturas for c in x.candidatos.get(nombre, [])})
    return m
