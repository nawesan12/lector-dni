"""Lector de DNI argentino: recibe una o más fotos (frente y dorso, en cualquier orden) y devuelve los
datos con la fuente de cada uno y cuánto confiar en la lectura.

Fuentes, de la más a la menos confiable:

1. El PDF417 (frente desde 2012, dorso en los de 2009-2012): tiene corrección de errores propia.
2. La MRZ del dorso, leída con Tesseract y confirmada con sus dígitos de control.
3. El texto impreso del frente, con Tesseract (sólo si faltan datos o se pide `exhaustivo`).

Cuando dos fuentes independientes dicen lo mismo (número y nacimiento), la confianza es alta. Si se
contradicen, es baja y va un aviso: puede ser una foto de otra persona o un DNI adulterado.

Nada se guarda: las fotos se procesan en memoria.
"""

from __future__ import annotations

import time
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import date

import cv2
import numpy as np
import zxingcpp

from . import frente as frente_mod
from . import imagen, mrz as mrz_mod, pdf417 as pdf417_mod, tesseract

CAMPOS = ("numero", "apellido", "nombres", "sexo", "nacimiento", "emision", "vencimiento", "tramite",
          "ejemplar", "nacionalidad")


@dataclass
class Aviso:
    codigo: str
    mensaje: str


@dataclass
class InfoImagen:
    indice: int
    lado: str = "desconocido"  # frente | dorso | desconocido
    tarjeta_encontrada: bool = False
    nitidez: float = 0.0
    reflejo: float = 0.0
    hallazgos: list[str] = field(default_factory=list)


@dataclass
class Lectura:
    ok: bool = False
    confianza: str = "nula"  # alta | media | baja | nula
    datos: dict[str, str] = field(default_factory=dict)
    fuentes: dict[str, str] = field(default_factory=dict)
    edad: int | None = None
    vencido: bool | None = None
    formato: str = ""
    verificaciones: dict = field(default_factory=dict)
    imagenes: list[InfoImagen] = field(default_factory=list)
    avisos: list[Aviso] = field(default_factory=list)
    ms: int = 0

    def a_dict(self) -> dict:
        return asdict(self)

    def avisar(self, codigo: str, mensaje: str) -> None:
        if all(a.codigo != codigo for a in self.avisos):
            self.avisos.append(Aviso(codigo, mensaje))


# ---------------------------------------------------------------- PDF417


def _texto_codigo(b: zxingcpp.Barcode) -> str:
    crudo = bytes(b.bytes)
    for cod in ("utf-8", "latin-1"):
        try:
            return crudo.decode(cod)
        except UnicodeDecodeError:
            continue
    return b.text


def _variantes_pdf417(img: np.ndarray, tarjeta: np.ndarray | None):
    yield img
    if tarjeta is not None:
        yield tarjeta
    g = imagen.gris(img)
    yield imagen.clahe(g)
    h, w = g.shape
    if max(h, w) < 1800:
        yield imagen.escalar(g, round(w * 1.8))
    # Un poco de nitidez para las fotos apenas movidas.
    yield cv2.addWeighted(g, 1.6, cv2.GaussianBlur(g, (0, 0), 2), -0.6, 0)


def leer_pdf417(img: np.ndarray, tarjeta: np.ndarray | None = None) -> pdf417_mod.CodigoDNI | None:
    for i, v in enumerate(_variantes_pdf417(img, tarjeta)):
        for b in zxingcpp.read_barcodes(v, formats=zxingcpp.BarcodeFormat.PDF417, try_rotate=True,
                                        try_downscale=True, try_denoise=i >= 2):
            c = pdf417_mod.parsear(_texto_codigo(b))
            if c:
                return c
    return None


# ---------------------------------------------------------------- MRZ


def _bandas_mrz(g: np.ndarray) -> list[np.ndarray]:
    """Franjas candidatas a MRZ en cualquier parte de la foto (texto denso en renglones largos),
    enderezadas con su rectángulo mínimo: sirve aunque la tarjeta esté torcida o no se haya encontrado."""
    h, w = g.shape
    escala = 1000 / max(h, w)
    chica = cv2.resize(g, (round(w * escala), round(h * escala)), interpolation=cv2.INTER_AREA)
    chica = cv2.GaussianBlur(chica, (3, 3), 0)
    blackhat = cv2.morphologyEx(chica, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_RECT, (13, 13)))
    _, t = cv2.threshold(blackhat, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    t = cv2.morphologyEx(t, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17)))
    t = cv2.erode(t, None, iterations=2)
    cs, _ = cv2.findContours(t, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    lado = max(chica.shape)
    candidatos = []
    for c in cs:
        (cx, cy), (rw, rh), ang = cv2.minAreaRect(c)
        largo, ancho = max(rw, rh), min(rw, rh)
        if largo < 0.25 * lado or ancho < 8 or not 2.5 < largo / ancho < 12:
            continue
        candidatos.append((largo * ancho, ((cx, cy), (rw * 1.08, rh * 1.35), ang)))
    out = []
    for _, rect in sorted(candidatos, key=lambda x: -x[0])[:3]:
        caja = imagen._ordenar(cv2.boxPoints(rect).astype(np.float32)) / escala
        a = np.linalg.norm(caja[1] - caja[0])
        b = np.linalg.norm(caja[3] - caja[0])
        if b > a:
            caja = np.roll(caja, -1, axis=0)
            a, b = b, a
        destino = np.array([[0, 0], [a - 1, 0], [a - 1, b - 1], [0, b - 1]], dtype=np.float32)
        m = cv2.getPerspectiveTransform(caja.astype(np.float32), destino)
        out.append(cv2.warpPerspective(g, m, (round(a), round(b)), flags=cv2.INTER_CUBIC,
                                       borderMode=cv2.BORDER_REPLICATE))
    return out


# Combinaciones de escala, modelo y segmentación que se prueban, en orden. OCR-B (el modelo que viene
# con el paquete) es la tipografía de la MRZ; eng queda de respaldo. Cada escala acierta distintos
# caracteres: como cada campo trae su control, las lecturas se unen campo por campo.
CONFIG_MRZ = ((1800, "ocrb", 4), (1400, "ocrb", 6), (1800, "ocrb", 6), (1400, "ocrb", 4),
              (1800, "eng", 6), (1800, "eng", 4))


def _ocr_mrz(recorte: np.ndarray, hoy: date) -> mrz_mod.MRZ | None:
    hay = tesseract.idiomas()
    binarias = {}
    lecturas = []
    for ancho, lang, psm in CONFIG_MRZ:
        if lang not in hay:
            continue
        if ancho not in binarias:
            g = imagen.escalar(imagen.gris(recorte), ancho)
            binarias[ancho], _ = imagen.enderezar_renglones(imagen.binarizar_texto(g))
        texto = tesseract.leer(binarias[ancho], lang=lang, psm=psm, letras=tesseract.LETRAS_MRZ,
                               sin_diccionario=True)
        m = mrz_mod.buscar(texto, hoy)
        if m:
            lecturas.append(m)
            fusion = mrz_mod.fusionar(lecturas, hoy)
            if fusion and fusion.valido:
                return fusion
    return mrz_mod.fusionar(lecturas, hoy)


def leer_mrz(img: np.ndarray, tarjeta: np.ndarray | None, encontrada: bool, hoy: date) -> mrz_mod.MRZ | None:
    mejor = None

    def probar(recorte):
        nonlocal mejor
        if recorte is None or recorte.size == 0:
            return False
        m = _ocr_mrz(recorte, hoy)
        if m and (mejor is None or m.puntaje > mejor.puntaje):
            mejor = m
        return bool(mejor and mejor.valido)

    base = tarjeta if tarjeta is not None else img
    for grados in (0, 180):
        t = imagen.rotar(base, grados)
        h = t.shape[0]
        if probar(t[round(h * 0.58):, :]):  # la MRZ ocupa el 40 % de abajo de la tarjeta
            return mejor
    # Sin tarjeta recortada (mucho fondo, foto torcida): buscar la franja en la foto entera.
    for banda in _bandas_mrz(imagen.gris(img)):
        for grados in (0, 180):
            if probar(imagen.rotar(banda, grados)):
                return mejor
    return mejor


# ---------------------------------------------------------------- texto del frente


def leer_frente(tarjeta: np.ndarray, encontrada: bool, hoy: date) -> frente_mod.TextoFrente | None:
    lang = tesseract.idioma("spa+eng", "spa", "eng")
    mejor = None
    for grados in ((0, 180) if encontrada else (0, 180, 90, 270)):
        t = imagen.rotar(tarjeta, grados)
        texto = tesseract.leer(imagen.binarizar_texto(imagen.escalar(t, 2000)), lang=lang, psm=11)
        f = frente_mod.parsear(texto, hoy)
        if mejor is None or f.claves > mejor.claves:
            mejor = f
        if mejor.claves >= 5:
            break
    return mejor if mejor and mejor.claves >= 2 else None


# ---------------------------------------------------------------- combinación


def _norm(s: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFD", s.upper()) if unicodedata.category(c) != "Mn")
    return " ".join(s.replace("-", " ").replace("'", " ").split())


def _edad(nac: date, hoy: date) -> int:
    return hoy.year - nac.year - ((hoy.month, hoy.day) < (nac.month, nac.day))


def _fmt(v) -> str:
    return v.isoformat() if isinstance(v, date) else (v or "")


def leer(fotos: list[bytes], *, exhaustivo: bool = False, hoy: date | None = None) -> Lectura:
    """Lee el DNI de las fotos (frente y dorso en cualquier orden; también sirve una sola)."""
    inicio = time.monotonic()
    hoy = hoy or date.today()
    out = Lectura()
    cargadas = []
    for i, b in enumerate(fotos):
        info = InfoImagen(indice=i)
        out.imagenes.append(info)
        try:
            img = imagen.cargar(b)
        except imagen.ImagenInvalida as e:
            out.avisar("imagen_invalida", f"La imagen {i + 1} {e}.")
            continue
        tarjeta, encontrada = imagen.recortar_tarjeta(img)
        info.tarjeta_encontrada = encontrada
        info.nitidez = round(imagen.nitidez(tarjeta), 1)
        _, info.reflejo = imagen.brillo(tarjeta)
        info.reflejo = round(info.reflejo, 4)
        cargadas.append((info, img, tarjeta, encontrada))

    # 1. PDF417 en todas (es rápido).
    codigo = None
    for info, img, tarjeta, _ in cargadas:
        c = leer_pdf417(img, tarjeta)
        if c:
            info.hallazgos.append("pdf417")
            info.lado = "frente" if c.formato == "2012" else "dorso"
            codigo = codigo or c

    hay_ocr = tesseract.disponible()
    if not hay_ocr:
        out.avisar("sin_tesseract", "Tesseract no está instalado: sólo se leyó el código PDF417.")

    # 2. MRZ: primero en las que no son frente.
    lectura_mrz = None
    if hay_ocr:
        orden = sorted(cargadas, key=lambda c: c[0].lado == "frente")
        for info, img, tarjeta, encontrada in orden:
            if info.lado == "frente" and not exhaustivo:  # el frente 2012 no tiene MRZ
                continue
            m = leer_mrz(img, tarjeta, encontrada, hoy)
            if m and m.puntaje >= 2:
                info.hallazgos.append("mrz")
                if info.lado == "desconocido":
                    info.lado = "dorso"
                if lectura_mrz is None or m.puntaje > lectura_mrz.puntaje:
                    lectura_mrz = m
            if lectura_mrz and lectura_mrz.valido:
                break

    # 3. Texto del frente: sólo si faltan datos (o se pide todo).
    texto = None
    falta = codigo is None and not (lectura_mrz and lectura_mrz.valido)
    if hay_ocr and (falta or exhaustivo):
        for info, img, tarjeta, encontrada in cargadas:
            if info.lado == "dorso" and not exhaustivo:
                continue
            t = leer_frente(tarjeta, encontrada, hoy)
            if t:
                info.hallazgos.append("ocr")
                if info.lado == "desconocido":
                    info.lado = "frente"
                if texto is None or t.claves > texto.claves:
                    texto = t

    _combinar(out, codigo, lectura_mrz, texto, hoy)
    if codigo is None and cargadas and all(i.lado == "dorso" for i, *_ in cargadas):
        for a in out.avisos:
            if a.codigo == "sin_pdf417":
                a.mensaje = "Falta el frente: ahí está el código de barras, que confirma los datos."
    for info, *_ in cargadas:
        if info.nitidez < 60:
            out.avisar("foto_movida", "Una de las fotos está movida o fuera de foco.")
        if info.reflejo > 0.04:
            out.avisar("reflejo", "Una de las fotos tiene un reflejo fuerte.")
    out.ms = round((time.monotonic() - inicio) * 1000)
    return out


def _combinar(out: Lectura, codigo, m, texto, hoy: date) -> None:
    mrz_ok = m is not None and m.valido
    out.verificaciones = {
        "pdf417": codigo is not None,
        "mrz": mrz_ok,
        "mrz_controles": m.controles if m else {},
        "mrz_corregida": bool(m and m.corregido),
        "ocr_frente": texto is not None,
        "coinciden": {},
    }
    if codigo:
        out.formato = codigo.formato

    # Valores por fuente. La MRZ cuenta campo por campo según su control.
    fuentes = {"pdf417": {}, "mrz": {}, "ocr": {}}
    if codigo:
        fuentes["pdf417"] = {k: _fmt(getattr(codigo, k)) for k in CAMPOS}
    if m:
        c = m.controles
        # Un campo que no cierra vale sólo si uno de sus candidatos coincide con otra fuente.
        def confirmado(nombre: str, propio: str) -> str:
            if c.get(nombre):
                return propio
            otros = {_fmt(getattr(x, nombre, "")) for x in (codigo, texto) if x} - {""}
            coincide = [v for v in m.candidatos.get(nombre, []) if v in otros]
            if len(coincide) == 1:
                m.corregido = True
                return coincide[0]
            return ""

        numero_mrz = confirmado("numero", m.numero)
        nac_mrz = confirmado("nacimiento", _fmt(m.nacimiento))
        ven_mrz = confirmado("vencimiento", _fmt(m.vencimiento))
        fuentes["mrz"] = {
            "numero": numero_mrz,
            "nacimiento": nac_mrz,
            "vencimiento": ven_mrz,
            # Sexo, nombres y nacionalidad no los cubre ningún control (ni el compuesto): se dan sólo si
            # la MRZ es válida, y con aviso cuando no los confirma otra fuente.
            "sexo": m.sexo if m.valido else "",
            "apellido": m.apellido if m.valido else "",
            "nombres": m.nombres if m.valido else "",
            "nacionalidad": m.nacionalidad if m.valido else "",
        }
    if texto:
        fuentes["ocr"] = {k: _fmt(getattr(texto, k, "")) for k in CAMPOS}

    for campo in CAMPOS:
        for f in ("pdf417", "mrz", "ocr"):
            v = fuentes[f].get(campo, "")
            if v:
                out.datos[campo] = v
                out.fuentes[campo] = f
                break
        else:
            out.datos[campo] = ""

    out.verificaciones["mrz_corregida"] = bool(m and m.corregido)

    # Cruces entre fuentes.
    conflicto = False
    coinciden = out.verificaciones["coinciden"]
    for campo in ("numero", "nacimiento", "sexo", "apellido", "vencimiento"):
        valores = {f: _norm(fuentes[f].get(campo, "")) for f in fuentes if fuentes[f].get(campo)}
        if len(valores) < 2:
            continue
        fuertes = {f: v for f, v in valores.items() if f != "ocr"}
        iguales = len(set(valores.values())) == 1
        if campo == "apellido":  # la MRZ corta los apellidos largos a lo que entra en 30
            vs = list(valores.values())
            iguales = all(a.startswith(b) or b.startswith(a) for a in vs for b in vs)
        coinciden[campo] = iguales
        if not iguales and len(fuertes) >= 2 and len(set(fuertes.values())) > 1 and campo in ("numero", "nacimiento"):
            conflicto = True
            out.avisar("fuentes_no_coinciden",
                       f"El {'número' if campo == 'numero' else 'nacimiento'} del código y el de la MRZ no coinciden: "
                       "pueden ser dos DNI distintos o uno adulterado.")

    # Confianza de la lectura.
    numero, nac = out.datos.get("numero"), out.datos.get("nacimiento")
    confirmados = sum(1 for f in ("pdf417", "mrz", "ocr")
                      if fuentes[f].get("numero") == numero and fuentes[f].get("nacimiento") == nac and numero)
    if not numero or not nac:
        out.confianza = "nula" if not (numero or nac) else "baja"
    elif conflicto:
        out.confianza = "baja"
    elif confirmados >= 2 and (codigo or mrz_ok):
        out.confianza = "alta"
    elif codigo or mrz_ok:
        out.confianza = "media"
    else:
        out.confianza = "baja"
    out.ok = bool(numero and nac) and out.confianza in ("alta", "media")

    if nac:
        out.edad = _edad(date.fromisoformat(nac), hoy)
    if out.datos.get("vencimiento"):
        out.vencido = date.fromisoformat(out.datos["vencimiento"]) < hoy
        if out.vencido:
            out.avisar("dni_vencido", "El DNI está vencido.")
    if out.datos.get("apellido") and out.fuentes.get("apellido") != "pdf417" and not coinciden.get("apellido"):
        out.avisar("nombres_sin_verificar", "El apellido y el nombre no tienen dígito de control: revisalos a ojo.")
    if codigo is None:
        out.avisar("sin_pdf417", "No se pudo leer el código de barras del frente.")
    if m is None or not mrz_ok:
        out.avisar("sin_mrz", "No se pudo leer (o no cierra) la zona de abajo del dorso.")
