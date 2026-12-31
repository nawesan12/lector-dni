"""Carga y preparación de las fotos: orientación EXIF, tamaño, recorte de la tarjeta y variantes."""

from __future__ import annotations

import io

import cv2
import numpy as np
from PIL import Image, ImageOps

try:  # HEIC del iPhone, si está pillow-heif.
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:  # pragma: no cover
    pass

# Proporción de una tarjeta ID-1 (85,60 × 53,98 mm).
PROPORCION = 85.60 / 53.98
# Tamaño al que se lleva la tarjeta recortada (alcanza para el OCR del frente y de la MRZ).
ANCHO_TARJETA, ALTO_TARJETA = 1600, round(1600 / PROPORCION)
LADO_MAXIMO = 3000
MEGAPIXELES_MAXIMO = 50


class ImagenInvalida(ValueError):
    pass


def cargar(datos: bytes) -> np.ndarray:
    """Bytes de JPEG/PNG/WebP/HEIC → imagen BGR derecha (según el EXIF) y de tamaño razonable."""
    if not datos:
        raise ImagenInvalida("la imagen está vacía")
    Image.MAX_IMAGE_PIXELS = MEGAPIXELES_MAXIMO * 1_000_000
    try:
        im = Image.open(io.BytesIO(datos))
        im = ImageOps.exif_transpose(im)
        im = im.convert("RGB")
    except Exception as e:  # PIL tira muchos tipos distintos
        raise ImagenInvalida("no es una imagen que se pueda abrir") from e
    im.thumbnail((LADO_MAXIMO, LADO_MAXIMO))
    return cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR)


PAGINAS_MAXIMO = 4


def es_pdf(datos: bytes) -> bool:
    return datos[:1024].lstrip().startswith(b"%PDF")


def cargar_todas(datos: bytes) -> list[np.ndarray]:
    """Una imagen, o cada página de un PDF (escaneos), rasterizada a ~250 dpi."""
    if not es_pdf(datos):
        return [cargar(datos)]
    try:
        import pypdfium2 as pdfium
    except ImportError as e:  # pragma: no cover
        raise ImagenInvalida("es un PDF y falta pypdfium2 para abrirlo") from e
    try:
        doc = pdfium.PdfDocument(datos)
    except Exception as e:
        raise ImagenInvalida("es un PDF que no se pudo abrir") from e
    paginas = []
    try:
        for i in range(min(len(doc), PAGINAS_MAXIMO)):
            pagina = doc[i]
            ancho_pt = pagina.get_width()
            # ~250 dpi, sin pasarse del lado máximo.
            escala = min(250 / 72, LADO_MAXIMO / max(ancho_pt, pagina.get_height(), 1))
            im = pagina.render(scale=escala).to_pil().convert("RGB")
            paginas.append(cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR))
    finally:
        doc.close()
    if not paginas:
        raise ImagenInvalida("es un PDF sin páginas")
    return paginas


def gris(img: np.ndarray) -> np.ndarray:
    return img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def escalar(img: np.ndarray, ancho: int) -> np.ndarray:
    h, w = img.shape[:2]
    if w == ancho:
        return img
    interp = cv2.INTER_AREA if ancho < w else cv2.INTER_CUBIC
    return cv2.resize(img, (ancho, round(h * ancho / w)), interpolation=interp)


def rotar(img: np.ndarray, grados: int) -> np.ndarray:
    return {0: img, 90: cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE), 180: cv2.rotate(img, cv2.ROTATE_180),
            270: cv2.rotate(img, cv2.ROTATE_90_COUNTERCLOCKWISE)}[grados % 360]


def clahe(g: np.ndarray) -> np.ndarray:
    return cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8)).apply(g)


def nitidez(g: np.ndarray) -> float:
    """Varianza del laplaciano: por debajo de ~60 la foto está movida o fuera de foco."""
    return float(cv2.Laplacian(gris(g), cv2.CV_64F).var())


def brillo(img: np.ndarray) -> tuple[float, float]:
    """(brillo medio, fracción de píxeles quemados por un reflejo)."""
    g = gris(img)
    return float(g.mean()), float((g >= 250).mean())


def _ordenar(p: np.ndarray) -> np.ndarray:
    s, d = p.sum(1), np.diff(p, axis=1).ravel()
    return np.array([p[np.argmin(s)], p[np.argmin(d)], p[np.argmax(s)], p[np.argmax(d)]], dtype=np.float32)


def _cuadrilateros(img: np.ndarray, maximo: int = 2) -> list[np.ndarray]:
    """Busca los contornos de las tarjetas: cuadriláteros con proporción de ID-1, del más grande al
    más chico, que no se pisen. Una segunda tarjeta tiene que ser de un tamaño parecido a la primera
    (el frente y el dorso escaneados juntos, o fotografiados uno al lado del otro)."""
    h, w = img.shape[:2]
    escala = 900 / max(h, w)
    chica = cv2.resize(img, (round(w * escala), round(h * escala)), interpolation=cv2.INTER_AREA)
    g = cv2.GaussianBlur(gris(chica), (5, 5), 0)
    area_img = chica.shape[0] * chica.shape[1]
    candidatos = []
    for bordes in (cv2.Canny(g, 30, 110), cv2.Canny(clahe(g), 50, 160)):
        bordes = cv2.dilate(bordes, np.ones((3, 3), np.uint8), iterations=2)
        # Todos los contornos, no sólo los externos: las tarjetas pueden estar dentro de una hoja.
        cs, _ = cv2.findContours(bordes, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for c in sorted(cs, key=cv2.contourArea, reverse=True)[:25]:
            area = cv2.contourArea(c)
            if area < 0.03 * area_img:
                break
            peri = cv2.arcLength(c, True)
            aprox = cv2.approxPolyDP(c, 0.02 * peri, True)
            if len(aprox) == 4:
                quad = aprox.reshape(4, 2).astype(np.float32)
            else:  # esquinas redondeadas o un dedo encima: el rectángulo mínimo
                quad = cv2.boxPoints(cv2.minAreaRect(c)).astype(np.float32)
                if area < 0.85 * cv2.contourArea(quad):
                    continue
            q = _ordenar(quad)
            lado_a = np.linalg.norm(q[1] - q[0])
            lado_b = np.linalg.norm(q[3] - q[0])
            prop = max(lado_a, lado_b) / max(1.0, min(lado_a, lado_b))
            # Si ocupa casi toda la foto, el contorno suele ser el borde de la imagen: no sirve.
            if abs(prop - PROPORCION) < 0.28 and cv2.contourArea(q) <= 0.97 * area_img:
                candidatos.append((cv2.contourArea(q), q))
    elegidos: list[tuple[float, np.ndarray]] = []
    for area, q in sorted(candidatos, key=lambda c: -c[0]):
        if elegidos and area < 0.5 * elegidos[0][0]:
            break
        centro = q.mean(axis=0)
        pisa = any(cv2.pointPolygonTest(otro.reshape(-1, 1, 2), (float(centro[0]), float(centro[1])), False) >= 0
                   or cv2.pointPolygonTest(q.reshape(-1, 1, 2), tuple(map(float, otro.mean(axis=0))), False) >= 0
                   for _, otro in elegidos)
        if not pisa:
            elegidos.append((area, q))
        if len(elegidos) == maximo:
            break
    return [q / escala for _, q in elegidos]


def _enderezar(img: np.ndarray, q: np.ndarray) -> np.ndarray:
    lado_a = np.linalg.norm(q[1] - q[0])
    lado_b = np.linalg.norm(q[3] - q[0])
    if lado_b > lado_a:  # la tarjeta está parada: se rota el orden de las esquinas
        q = np.roll(q, -1, axis=0)
    destino = np.array([[0, 0], [ANCHO_TARJETA - 1, 0], [ANCHO_TARJETA - 1, ALTO_TARJETA - 1],
                        [0, ALTO_TARJETA - 1]], dtype=np.float32)
    m = cv2.getPerspectiveTransform(q.astype(np.float32), destino)
    return cv2.warpPerspective(img, m, (ANCHO_TARJETA, ALTO_TARJETA), flags=cv2.INTER_CUBIC)


def _sin_recortar(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    return escalar(rotar(img, 90) if h > w else img, ANCHO_TARJETA)


def recortar_tarjeta(img: np.ndarray) -> tuple[np.ndarray, bool]:
    """Endereza la tarjeta más grande (perspectiva) a ANCHO_TARJETA × ALTO_TARJETA, apaisada.
    Devuelve (imagen, se_encontró). Si no la encuentra, devuelve la foto entera apaisada."""
    qs = _cuadrilateros(img, 1)
    return (_enderezar(img, qs[0]), True) if qs else (_sin_recortar(img), False)


def recortar_tarjetas(img: np.ndarray, maximo: int = 2) -> list[np.ndarray]:
    """Todas las tarjetas de la imagen (hasta `maximo`), enderezadas. Vacío si no encuentra ninguna."""
    return [_enderezar(img, q) for q in _cuadrilateros(img, maximo)]


def binarizar_texto(g: np.ndarray) -> np.ndarray:
    """Para Tesseract: texto negro sobre blanco, sin el fondo con guilloches del DNI."""
    g = cv2.bilateralFilter(gris(g), 7, 40, 40)
    g = clahe(g)
    # Otsu sobre la imagen con el fondo aplanado (divide por un desenfoque grande).
    fondo = cv2.GaussianBlur(g, (0, 0), 25)
    plano = cv2.divide(g, fondo, scale=255)
    _, b = cv2.threshold(plano, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return cv2.copyMakeBorder(b, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)


def enderezar_renglones(b: np.ndarray) -> tuple[np.ndarray, float]:
    """Endereza una imagen de texto binarizada (negro sobre blanco) según sus renglones largos.
    Tesseract tolera poco la inclinación: con 3 o 4 grados ya confunde caracteres."""
    inv = 255 - b
    m = cv2.morphologyEx(inv, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (41, 5)))
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    angulos = []
    for c in cs:
        _, (w, h), a = cv2.minAreaRect(c)
        if w < h:
            w, h, a = h, w, a - 90
        if w > 0.35 * b.shape[1] and w / max(h, 1) > 8:
            a = (a + 45) % 90 - 45
            angulos.append((w, a))
    if not angulos:
        return b, 0.0
    a = float(np.average([x[1] for x in angulos], weights=[x[0] for x in angulos]))
    if abs(a) < 0.3:
        return b, a
    rot = cv2.getRotationMatrix2D((b.shape[1] / 2, b.shape[0] / 2), a, 1)
    return cv2.warpAffine(b, rot, (b.shape[1], b.shape[0]), borderValue=255, flags=cv2.INTER_CUBIC), a


def png(img: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", img)
    if not ok:  # pragma: no cover
        raise ImagenInvalida("no se pudo preparar la imagen")
    return buf.tobytes()
