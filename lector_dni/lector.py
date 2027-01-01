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

import os
import re
import time
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import date

import cv2
import numpy as np
import zxingcpp

from . import cuil as cuil_mod
from . import comparar as comparar_mod
from . import frente as frente_mod
from . import imagen, mrz as mrz_mod, pdf417 as pdf417_mod, tesseract

CAMPOS = ("numero", "apellido", "nombres", "sexo", "nacimiento", "emision", "vencimiento", "tramite",
          "ejemplar", "nacionalidad", "cuil")


@dataclass
class Aviso:
    codigo: str
    mensaje: str


@dataclass
class InfoImagen:
    indice: int
    lado: str = "desconocido"  # frente | dorso | ambos | desconocido
    tarjeta_encontrada: bool = False
    tarjetas: int = 0  # cuántas tarjetas se encontraron (2: frente y dorso en la misma foto o página)
    paginas: int = 1  # páginas, si era un PDF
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
    recortes: dict[str, str] | None = None  # frente, dorso y cara como data URL JPEG (si se piden)
    comparacion: dict | None = None  # contra lo declarado (si se pasa `esperado`)

    def a_dict(self) -> dict:
        return asdict(self)

    def avisar(self, codigo: str, mensaje: str) -> None:
        if all(a.codigo != codigo for a in self.avisos):
            self.avisos.append(Aviso(codigo, mensaje))


# ---------------------------------------------------------------- unidades


@dataclass
class _Unidad:
    """Una tarjeta a leer: la imagen donde buscar el código, la tarjeta enderezada y de qué foto viene."""
    info: InfoImagen
    img: np.ndarray
    tarjeta: np.ndarray
    encontrada: bool
    lado: str = "desconocido"

    def hallar(self, fuente: str, lado: str) -> None:
        if fuente not in self.info.hallazgos:
            self.info.hallazgos.append(fuente)
        if self.lado == "desconocido":
            self.lado = lado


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


# Tope de tiempo de una lectura (segundos). Con fotos malas, Tesseract puede tardar varios segundos
# por pasada: pasado el tope se devuelve lo que haya, con el aviso «tiempo_agotado».
PRESUPUESTO = float(os.environ.get("LECTOR_DNI_PRESUPUESTO", "12"))


class _Reloj:
    def __init__(self, segundos: float):
        self.hasta = time.monotonic() + segundos
        self.agotado = False

    def queda(self) -> bool:
        if time.monotonic() >= self.hasta:
            self.agotado = True
        return not self.agotado


_SIN_RELOJ = _Reloj(float("inf"))


def _parece_mrz(texto: str) -> bool:
    t = texto.upper().replace(" ", "")
    return "ARG" in t or "<<<" in t or "IDAR" in t


def _ocr_mrz(recorte: np.ndarray, hoy: date, reloj: _Reloj = _SIN_RELOJ) -> mrz_mod.MRZ | None:
    hay = tesseract.idiomas()
    binarias = {}
    lecturas = []
    primera = True
    for ancho, lang, psm in CONFIG_MRZ:
        if lang not in hay:
            continue
        if not reloj.queda():
            break
        if ancho not in binarias:
            g = imagen.escalar(imagen.gris(recorte), ancho)
            binarias[ancho], _ = imagen.enderezar_renglones(imagen.binarizar_texto(g))
        texto = tesseract.leer(binarias[ancho], lang=lang, psm=psm, letras=tesseract.LETRAS_MRZ,
                               sin_diccionario=True)
        # Si la primera pasada no ve nada parecido a una MRZ, este recorte no la tiene: no se insiste.
        if primera and not _parece_mrz(texto):
            return None
        primera = False
        m = mrz_mod.buscar(texto, hoy)
        if m:
            lecturas.append(m)
            fusion = mrz_mod.fusionar(lecturas, hoy)
            if fusion and fusion.valido:
                return fusion
    return mrz_mod.fusionar(lecturas, hoy)


def leer_mrz(img: np.ndarray, tarjeta: np.ndarray | None, encontrada: bool, hoy: date,
             reloj: _Reloj = _SIN_RELOJ) -> mrz_mod.MRZ | None:
    mejor = None

    def probar(recorte, giro=None):
        nonlocal mejor
        if recorte is None or recorte.size == 0 or not reloj.queda():
            return False
        m = _ocr_mrz(recorte, hoy, reloj)
        if m and (mejor is None or m.puntaje > mejor.puntaje):
            m.giro = giro
            mejor = m
        return bool(mejor and mejor.valido)

    base = tarjeta if tarjeta is not None else img
    for grados in (0, 180):
        t = imagen.rotar(base, grados)
        h = t.shape[0]
        if probar(t[round(h * 0.58):, :], grados):  # la MRZ ocupa el 40 % de abajo de la tarjeta
            return mejor
    # Sin tarjeta recortada (mucho fondo, foto torcida): buscar la franja en la foto entera.
    for banda in _bandas_mrz(imagen.gris(img)):
        for grados in (0, 180):
            if probar(imagen.rotar(banda, grados)):
                return mejor
    return mejor


# ---------------------------------------------------------------- CUIL


def leer_franja_cuil(tarjeta: np.ndarray, encontrada: bool) -> list[str]:
    """El CUIL (y en el DNI nuevo, el trámite) van impresos arriba de la MRZ: en el DNI de 2012, entre el
    50 y el 72 % de la altura del dorso; en otros diseños, más arriba. La búsqueda exige el número de DNI y
    el dígito verificador, así que el resto del texto de la franja no confunde."""
    textos = []
    for grados in ((0, 180) if encontrada else (0,)):
        t = imagen.rotar(tarjeta, grados)
        h = t.shape[0]
        ancha = imagen.escalar(imagen.gris(t[round(h * 0.28):round(h * 0.72)]), 1800)
        angosta = imagen.escalar(imagen.gris(t[round(h * 0.40):round(h * 0.63)]), 1800)
        # Binarizada para el DNI de 2012; en gris para el nuevo, con fondo de colores, en una franja más
        # angosta (CUIL y trámite) y con dos segmentaciones distintas para votar el trámite.
        for franja, psm in ((imagen.binarizar_texto(ancha), 6), (angosta, 6), (angosta, 11)):
            textos.append(tesseract.leer(franja, psm=psm))
        if any("CU" in x.upper() for x in textos[-3:]):
            break
    return textos


def buscar_tramite(textos: list[str], numero: str = "") -> str:
    """El número de trámite impreso en el dorso del DNI nuevo: 11 dígitos seguidos, sin guiones (el CUIL
    va con guiones; y si el OCR se los come, se descarta porque contiene el número de DNI). Se vota entre
    las lecturas."""
    if not any(re.search(r"TR\w?MITE", t.upper()) for t in textos):
        return ""
    n8 = numero.zfill(8) if numero else ""
    votos = []
    for t in textos:
        for m in re.finditer(r"(?<![\d-])(\d{11})(?![\d-])", t):
            v = m.group(1)
            if not (n8 and v[2:10] == n8):
                votos.append(v)
    return max(votos, key=lambda v: (votos.count(v), -votos.index(v))) if votos else ""


def tiene_qr(tarjeta: np.ndarray) -> bool:
    try:
        return bool(zxingcpp.read_barcodes(tarjeta, formats=zxingcpp.BarcodeFormat.QRCode, try_rotate=True))
    except Exception:  # pragma: no cover
        return False


# ---------------------------------------------------------------- texto del frente


# Pasadas del texto del frente: en gris (el DNI nuevo, con fondo de colores) y binarizada (el de 2012, con
# guilloches que el gris no limpia). Cada una se equivoca en lugares distintos: se vota campo por campo.
PASADAS_FRENTE = (("gris", 11), ("gris", 6), ("bin", 11))
CAMPOS_FRENTE = ("numero", "apellido", "nombres", "sexo", "nacimiento", "emision", "vencimiento", "tramite", "ejemplar")


def _votar(lecturas: list[frente_mod.TextoFrente]) -> frente_mod.TextoFrente:
    out = frente_mod.TextoFrente(claves=max(x.claves for x in lecturas), nuevo=any(x.nuevo for x in lecturas))
    for campo in CAMPOS_FRENTE:
        valores = [getattr(x, campo) for x in lecturas if getattr(x, campo)]
        if valores:
            setattr(out, campo, max(valores, key=lambda v: (valores.count(v), -valores.index(v))))
    return out


def leer_frente(tarjeta: np.ndarray, encontrada: bool, hoy: date,
                reloj: _Reloj = _SIN_RELOJ) -> frente_mod.TextoFrente | None:
    lang = tesseract.idioma("spa+eng", "spa", "eng")

    def pasada(t, modo, psm):
        base = imagen.escalar(t, 2000)
        prep = imagen.gris(base) if modo == "gris" else imagen.binarizar_texto(base)
        return frente_mod.parsear(tesseract.leer(prep, lang=lang, psm=psm), hoy)

    mejor = None
    for grados in ((0, 180) if encontrada else (0, 180, 90, 270)):
        if not reloj.queda():
            break
        t = imagen.rotar(tarjeta, grados)
        lecturas = [pasada(t, *PASADAS_FRENTE[0])]
        if lecturas[0].claves < 2:  # no es el frente, o está dado vuelta
            lecturas.append(pasada(t, *PASADAS_FRENTE[2]))
            if max(x.claves for x in lecturas) < 2:
                continue
        for modo, psm in PASADAS_FRENTE[1:]:
            if (modo, psm) == PASADAS_FRENTE[2] and len(lecturas) > 1 or not reloj.queda():
                continue
            lecturas.append(pasada(t, modo, psm))
        f = _votar(lecturas)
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


def leer(fotos: list[bytes], *, exhaustivo: bool = False, hoy: date | None = None,
         presupuesto: float | None = None, recortes: bool = False, esperado: dict | None = None) -> Lectura:
    """Lee el DNI de las fotos (frente y dorso en cualquier orden; también sirve una sola). Acepta
    JPG, PNG, WebP, HEIC y PDF; una foto o página puede traer las dos caras. `presupuesto`: segundos
    máximos para el OCR (por defecto LECTOR_DNI_PRESUPUESTO, 12). `recortes`: devolver también la
    tarjeta enderezada de cada lado y la cara del frente (JPEG en data URL). `esperado`: lo que declaró
    la persona (numero, apellido, nombres, sexo, nacimiento, cuil) para compararlo con lo leído; ver
    `comparar`. Con datos mal formados levanta `comparar.EsperadoInvalido` antes de leer."""
    esperado = comparar_mod.validar(esperado) if esperado is not None else None
    inicio = time.monotonic()
    reloj = _Reloj(PRESUPUESTO if presupuesto is None else presupuesto)
    hoy = hoy or date.today()
    out = Lectura()
    # Cada foto puede ser un PDF de varias páginas, y cada página puede tener las dos caras: cada
    # tarjeta encontrada es una «unidad» que se lee por separado.
    unidades: list[_Unidad] = []
    for i, b in enumerate(fotos):
        info = InfoImagen(indice=i)
        out.imagenes.append(info)
        try:
            paginas = imagen.cargar_todas(b)
        except imagen.ImagenInvalida as e:
            out.avisar("imagen_invalida", f"La imagen {i + 1} {e}.")
            continue
        info.paginas = len(paginas)
        for img in paginas:
            tarjetas = imagen.recortar_tarjetas(img)
            info.tarjetas += len(tarjetas)
            if len(tarjetas) > 1:
                # Cada tarjeta sola: así el código de una no se mezcla con la MRZ de la otra.
                unidades += [_Unidad(info, t, t, True) for t in tarjetas]
            elif tarjetas:
                unidades.append(_Unidad(info, img, tarjetas[0], True))
            else:
                unidades.append(_Unidad(info, img, imagen._sin_recortar(img), False))
        info.tarjeta_encontrada = info.tarjetas > 0
        propias = [u for u in unidades if u.info is info]
        info.nitidez = round(min(imagen.nitidez(u.tarjeta) for u in propias), 1)
        info.reflejo = round(max(imagen.brillo(u.tarjeta)[1] for u in propias), 4)

    # 1. PDF417 en todas (es rápido). Donde no hay, un QR delata el dorso del DNI nuevo.
    codigo = None
    qr = False
    for u in unidades:
        c = leer_pdf417(u.img, u.tarjeta)
        if c:
            u.hallar("pdf417", "frente" if c.formato == "2012" else "dorso")
            codigo = codigo or c
        elif tiene_qr(u.tarjeta):
            qr = True
            if u.lado == "desconocido":
                u.lado = "dorso"

    hay_ocr = tesseract.disponible()
    if not hay_ocr:
        out.avisar("sin_tesseract", "Tesseract no está instalado: sólo se leyó el código PDF417.")

    # 2. MRZ: primero en las que no son frente.
    lectura_mrz = None
    dorso: _Unidad | None = None
    if hay_ocr:
        for u in sorted(unidades, key=lambda u: u.lado == "frente"):
            if u.lado == "frente" and not exhaustivo:  # el frente 2012 no tiene MRZ
                continue
            m = leer_mrz(u.img, u.tarjeta, u.encontrada, hoy, reloj)
            if m and m.puntaje >= 2:
                u.hallar("mrz", "dorso")
                if lectura_mrz is None or m.puntaje > lectura_mrz.puntaje:
                    lectura_mrz = m
                    dorso = u
            if lectura_mrz and lectura_mrz.valido:
                break

    # 3. Texto del frente: cuando no hay PDF417 (el DNI nuevo no tiene: es la segunda fuente que confirma
    # la MRZ), o si se pide todo.
    texto = None
    falta = codigo is None
    if hay_ocr and (falta or exhaustivo):
        for u in unidades:
            if u.lado == "dorso" and not exhaustivo:
                continue
            t = leer_frente(u.tarjeta, u.encontrada, hoy, reloj)
            if t:
                u.hallar("ocr", "frente")
                if texto is None or t.claves > texto.claves:
                    texto = t

    for info in out.imagenes:
        lados = {u.lado for u in unidades if u.info is info} - {"desconocido"}
        info.lado = "ambos" if len(lados) > 1 else (lados.pop() if lados else "desconocido")

    # 4. CUIL: si la MRZ no lo trajo de paso, una pasada sólo de la franja de arriba de la MRZ.
    numero = (codigo.numero if codigo else "") or (lectura_mrz.numero if lectura_mrz and lectura_mrz.controles.get("numero") else "")
    sin_cuil = numero and not cuil_mod.buscar(lectura_mrz.textos, numero) if lectura_mrz else False
    # El trámite va en el dorso sólo en el DNI nuevo (el del QR); en el de 2012 está en el frente.
    sin_tramite = codigo is None and qr and not buscar_tramite(lectura_mrz.textos if lectura_mrz else [], numero)
    if hay_ocr and dorso is not None and (sin_cuil or sin_tramite) and reloj.queda():
        lectura_mrz.textos += leer_franja_cuil(dorso.tarjeta, dorso.encontrada)

    _combinar(out, codigo, lectura_mrz, texto, hoy)
    if codigo is None and (qr or (texto is not None and texto.nuevo)):
        # DNI nuevo: no tiene PDF417, así que no se avisa que falta.
        out.formato = "nuevo"
        out.avisos = [a for a in out.avisos if a.codigo != "sin_pdf417"]
    if recortes:
        out.recortes = _recortes(unidades, dorso, lectura_mrz)
    if codigo is None and unidades and all(u.lado == "dorso" for u in unidades):
        for a in out.avisos:
            if a.codigo == "sin_pdf417":
                a.mensaje = "Falta el frente: ahí está el código de barras, que confirma los datos."
    for info in out.imagenes:
        if not info.tarjetas and not info.hallazgos and info.nitidez == 0:
            continue  # imagen inválida: ya tiene su aviso
        if info.nitidez < 60:
            out.avisar("foto_movida", "Una de las fotos está movida o fuera de foco.")
        if info.reflejo > 0.04:
            out.avisar("reflejo", "Una de las fotos tiene un reflejo fuerte.")
    if reloj.agotado:
        out.avisar("tiempo_agotado", "La lectura llegó al tope de tiempo: probá con fotos más nítidas.")
    if esperado is not None:
        out.comparacion = comparar_mod.comparar(out.datos, out.ok, esperado)
    out.ms = round((time.monotonic() - inicio) * 1000)
    return out


def _recortes(unidades: list[_Unidad], dorso: _Unidad | None, m) -> dict[str, str]:
    from . import recortes as rec  # carga el modelo de caras sólo si se usa

    out: dict[str, str] = {}
    frente = next((u for u in unidades if u.lado == "frente" and u.encontrada), None)
    frente = frente or next((u for u in unidades if u.lado == "frente"), None)
    if frente is not None:
        giro, c = rec.cara(frente.tarjeta)
        if frente.encontrada:
            out["frente"] = rec.data_url(imagen.rotar(frente.tarjeta, giro))
        if c is not None:
            out["cara"] = rec.data_url(c, 90)
    if dorso is not None and dorso.encontrada:
        out["dorso"] = rec.data_url(imagen.rotar(dorso.tarjeta, (m.giro or 0) if m else 0))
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
        fuentes["pdf417"] = {k: _fmt(getattr(codigo, k, "")) for k in CAMPOS}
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

    # CUIL impreso en el dorso: se busca en lo que leyó el OCR de la MRZ, con el número ya verificado
    # (código o MRZ). Si el verificador cierra y contiene el número, es el impreso.
    numero_fuerte = fuentes["pdf417"].get("numero") or fuentes["mrz"].get("numero")
    cuil = cuil_mod.buscar(m.textos if m else [], numero_fuerte) if numero_fuerte else ""
    out.verificaciones["cuil"] = bool(cuil)
    if cuil:
        out.datos["cuil"] = cuil
        out.fuentes["cuil"] = "ocr"
    if not out.datos.get("tramite") and m:
        tramite = buscar_tramite(m.textos, numero_fuerte or "")
        if tramite:
            out.datos["tramite"] = tramite
            out.fuentes["tramite"] = "ocr"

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
