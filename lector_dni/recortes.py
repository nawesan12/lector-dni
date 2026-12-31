"""Recortes opcionales: la tarjeta enderezada (frente y dorso) y la cara del frente, para guardarlas
limpias o compararlas con una selfie. Sólo se arman si se piden (`recortes=True`).

La cara se busca con YuNet (OpenCV Zoo, MIT, lector_dni/modelos_cv/yunet.onnx). Con la cara se decide
también si el frente está derecho o dado vuelta."""

from __future__ import annotations

import base64
import threading
from pathlib import Path

import cv2
import numpy as np
import zxingcpp

from . import imagen

MODELO = Path(__file__).parent / "modelos_cv" / "yunet.onnx"
UMBRAL = 0.6
_local = threading.local()  # el detector no se puede compartir entre hilos


def _detector():
    det = getattr(_local, "det", None)
    if det is None:
        try:
            try:  # OpenCV avisa por stderr que el modelo corre en CPU: no hace falta
                cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
            except AttributeError:  # pragma: no cover
                pass
            det = cv2.FaceDetectorYN.create(str(MODELO), "", (320, 320), UMBRAL, 0.3, 20)
        except (cv2.error, AttributeError):  # OpenCV sin el módulo dnn
            det = False
        _local.det = det
    return det or None


def _caras(img: np.ndarray) -> list[tuple[float, tuple[int, int, int, int]]]:
    det = _detector()
    if det is None:
        return []
    # Más chica para que sea rápido; la cara del DNI ocupa ~1/5 del ancho.
    escala = min(1.0, 640 / max(img.shape[:2]))
    chica = cv2.resize(img, None, fx=escala, fy=escala, interpolation=cv2.INTER_AREA) if escala < 1 else img
    det.setInputSize((chica.shape[1], chica.shape[0]))
    _, caras = det.detect(chica)
    if caras is None:
        return []
    return [(float(c[14]), tuple(int(v / escala) for v in c[:4])) for c in caras]


def cara(tarjeta: np.ndarray) -> tuple[int, np.ndarray | None]:
    """(giro, recorte): busca la cara con la tarjeta derecha y dada vuelta y se queda con la más
    clara. El recorte va con aire alrededor, en proporción de foto carnet (3:4)."""
    mejor: tuple[float, int, tuple] | None = None
    for giro in (0, 180):
        for puntaje, caja in _caras(imagen.rotar(tarjeta, giro)):
            # La foto principal es la más grande; la «fantasma» del holograma es chica y pálida.
            valor = puntaje * caja[2] * caja[3]
            if mejor is None or valor > mejor[0]:
                mejor = (valor, giro, caja)
    if mejor is None:
        return _giro_por_codigo(tarjeta), None
    _, giro, (x, y, w, h) = mejor
    t = imagen.rotar(tarjeta, giro)
    cx, cy = x + w / 2, y + h / 2
    alto = h * 1.7
    ancho = alto * 3 / 4
    x0, y0 = int(max(0, cx - ancho / 2)), int(max(0, cy - alto * 0.52))
    x1, y1 = int(min(t.shape[1], cx + ancho / 2)), int(min(t.shape[0], cy + alto * 0.48))
    recorte = t[y0:y1, x0:x1]
    return giro, (recorte if recorte.size else None)


def _giro_por_codigo(tarjeta: np.ndarray) -> int:
    """Sin cara: en el frente 2012 el PDF417 va en la mitad de abajo."""
    try:
        b = zxingcpp.read_barcodes(tarjeta, formats=zxingcpp.BarcodeFormat.PDF417, try_rotate=True)
    except Exception:  # pragma: no cover
        return 0
    if not b:
        return 0
    p = b[0].position
    cy = (p.top_left.y + p.top_right.y + p.bottom_left.y + p.bottom_right.y) / 4
    return 180 if cy < tarjeta.shape[0] / 2 else 0


def data_url(img: np.ndarray, calidad: int = 85) -> str:
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, calidad])
    if not ok:  # pragma: no cover
        return ""
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()
