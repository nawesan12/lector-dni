"""De punta a punta con fotos sintéticas: lo que haría una persona con el celular."""

from datetime import date

import cv2
import pytest

from lector_dni import lector, tesseract

from . import sinteticos as s

HOY = date(2026, 12, 31)
P = s.Persona()
OTRA = s.Persona(numero="27654321", apellido="FERNANDEZ", nombres="JUAN PABLO", sexo="M",
                 nacimiento=date(1979, 11, 3), tramite="00598765432")

necesita_ocr = pytest.mark.skipif(not tesseract.disponible(), reason="falta tesseract")


@pytest.fixture(scope="module")
def tarjetas():
    return s.frente(P), s.dorso(P)


def _leer(*fotos, **kw):
    return lector.leer(list(fotos), hoy=HOY, **kw)


@necesita_ocr
def test_frente_y_dorso_dan_confianza_alta(tarjetas):
    f, d = tarjetas
    r = _leer(s.foto(f, giro=5, semilla=1), s.foto(d, giro=-4, semilla=2))
    assert r.ok and r.confianza == "alta"
    assert r.datos["numero"] == "30123456" and r.datos["nacimiento"] == "1985-05-12"
    assert r.datos["vencimiento"] == "2031-08-20" and r.edad == 41 and r.vencido is False
    assert [i.lado for i in r.imagenes] == ["frente", "dorso"]
    assert r.verificaciones["coinciden"]["numero"] is True


@necesita_ocr
def test_en_cualquier_orden_y_girado(tarjetas):
    f, d = tarjetas
    r = _leer(s.foto(d, giro=178, semilla=3), s.foto(f, rotar90=1, giro=3, semilla=4))
    assert r.confianza == "alta"
    assert [i.lado for i in r.imagenes] == ["dorso", "frente"]


@necesita_ocr
@pytest.mark.parametrize("kw", [
    dict(perspectiva=0.06, giro=12),
    dict(desenfoque=1.6, ruido=6, calidad=60),
    dict(escala=0.55, giro=-20),
    dict(rotar90=3, perspectiva=0.04),
])
def test_dorso_en_condiciones_feas(tarjetas, kw):
    _, d = tarjetas
    r = _leer(s.foto(d, semilla=7, **kw))
    assert r.verificaciones["mrz"], r.verificaciones
    assert r.datos["numero"] == "30123456" and r.confianza == "media"


@pytest.mark.parametrize("kw", [
    dict(perspectiva=0.06, giro=12),
    dict(desenfoque=1.4, ruido=6, calidad=60),
    dict(escala=0.6, giro=-25),
    dict(rotar90=2),
])
def test_frente_en_condiciones_feas(tarjetas, kw):
    f, _ = tarjetas
    r = _leer(s.foto(f, semilla=8, **kw))
    assert r.verificaciones["pdf417"]
    assert r.datos["apellido"] == "GOMEZ" and r.confianza == "media" and r.ok


@necesita_ocr
def test_frente_y_dorso_de_dos_personas(tarjetas):
    f, _ = tarjetas
    r = _leer(s.foto(f, semilla=9), s.foto(s.dorso(OTRA), semilla=10))
    assert not r.ok and r.confianza == "baja"
    assert any(a.codigo == "fuentes_no_coinciden" for a in r.avisos)


@necesita_ocr
def test_codigo_tapado_lee_el_texto_impreso(tarjetas):
    f, _ = tarjetas
    tapado = f.copy()
    cv2.rectangle(tapado, (800, 650), (1600, 1009), (236, 232, 222), -1)
    r = _leer(s.foto(tapado, giro=4, semilla=11))
    assert not r.verificaciones["pdf417"] and r.verificaciones["ocr_frente"]
    assert r.datos["numero"] == "30123456" and r.datos["nacimiento"] == "1985-05-12"
    assert r.confianza == "baja" and not r.ok  # sólo OCR: sirve para precargar, no para confiar


@necesita_ocr
def test_codigo_tapado_mas_dorso_confirma(tarjetas):
    f, d = tarjetas
    tapado = f.copy()
    cv2.rectangle(tapado, (800, 650), (1600, 1009), (236, 232, 222), -1)
    r = _leer(s.foto(tapado, semilla=12), s.foto(d, semilla=13), exhaustivo=True)
    assert r.confianza == "alta" and r.fuentes["numero"] == "mrz"


def test_vencido():
    p = s.Persona(vencimiento=date(2025, 1, 1))
    r = _leer(s.foto(s.frente(p), semilla=14), s.foto(s.dorso(p), semilla=15))
    if tesseract.disponible():
        assert r.vencido is True and any(a.codigo == "dni_vencido" for a in r.avisos)


def test_imagen_rota_no_explota():
    r = _leer(b"esto no es una foto", b"")
    assert not r.ok and r.confianza == "nula"
    assert any(a.codigo == "imagen_invalida" for a in r.avisos)


def test_foto_sin_dni():
    import numpy as np
    vacia = np.full((900, 1200, 3), 120, np.uint8)
    ok, buf = cv2.imencode(".jpg", vacia)
    r = _leer(buf.tobytes())
    assert not r.ok and r.confianza == "nula"


@necesita_ocr
def test_lee_el_cuil_del_dorso(tarjetas):
    f, d = tarjetas
    r = _leer(s.foto(f, semilla=21), s.foto(d, semilla=22))
    assert r.verificaciones["cuil"] and r.datos["cuil"] == s.cuil(P).replace("-", "")


@necesita_ocr
def test_las_dos_caras_en_una_foto(tarjetas):
    f, d = tarjetas
    r = _leer(s.foto(s.juntas(f, d), giro=3, escala=0.8, semilla=23))
    assert r.confianza == "alta", (r.verificaciones, [a.codigo for a in r.avisos])
    assert r.imagenes[0].tarjetas == 2 and r.imagenes[0].lado == "ambos"


@necesita_ocr
def test_pdf_escaneado(tarjetas):
    f, d = tarjetas
    r = _leer(s.pdf(s.juntas(f, d)))
    assert r.confianza == "alta" and r.datos["numero"] == "30123456"
    assert r.imagenes[0].paginas == 1


def test_pdf_roto():
    r = _leer(b"%PDF-1.4 esto no es un pdf")
    assert not r.ok and any(a.codigo == "imagen_invalida" for a in r.avisos)


def _desde_data_url(url):
    import base64

    import numpy as np
    assert url.startswith("data:image/jpeg;base64,")
    return cv2.imdecode(np.frombuffer(base64.b64decode(url.split(",", 1)[1]), np.uint8), cv2.IMREAD_COLOR)


@necesita_ocr
def test_recortes_derechos(tarjetas):
    f, d = tarjetas
    r = _leer(s.foto(f, giro=181, semilla=31), s.foto(d, giro=178, semilla=32), recortes=True)
    assert r.confianza == "alta" and set(r.recortes) == {"frente", "dorso"}  # el sintético no tiene cara
    frente, dorso = _desde_data_url(r.recortes["frente"]), _desde_data_url(r.recortes["dorso"])
    assert frente.shape[:2] == (1009, 1600) and dorso.shape[:2] == (1009, 1600)
    # Derechos: se parecen más a la tarjeta original que a la tarjeta dada vuelta.
    for recorte, original in ((frente, f), (dorso, d)):
        chico = lambda x: cv2.resize(cv2.cvtColor(x, cv2.COLOR_BGR2GRAY), (160, 101)).astype(float)
        a, o = chico(recorte), chico(original)
        assert abs(a - o).mean() < abs(a - o[::-1, ::-1]).mean()


def test_sin_recortes_por_defecto(tarjetas):
    f, _ = tarjetas
    assert _leer(s.foto(f, semilla=33)).recortes is None


@necesita_ocr
def test_dni_nuevo_frente_y_dorso():
    """El DNI nuevo no tiene PDF417: la MRZ del dorso y el texto del frente se confirman entre sí."""
    r = _leer(s.foto(s.frente_nuevo(P), giro=3, semilla=51), s.foto(s.dorso_nuevo(P), giro=-2, semilla=52))
    assert r.formato == "nuevo" and r.confianza == "alta", (r.verificaciones, [a.codigo for a in r.avisos])
    assert r.datos["numero"] == "30123456" and r.datos["nacimiento"] == "1985-05-12"
    assert r.datos["emision"] == "2016-08-20" and r.datos["ejemplar"] == "A"
    assert r.datos["cuil"] == s.cuil(P).replace("-", "") and r.datos["tramite"] == P.tramite
    assert not any(a.codigo == "sin_pdf417" for a in r.avisos)
    assert [i.lado for i in r.imagenes] == ["frente", "dorso"]


@necesita_ocr
def test_dni_nuevo_solo_frente_no_confunde_las_fechas():
    r = _leer(s.foto(s.frente_nuevo(P), semilla=53))
    assert r.formato == "nuevo" and r.confianza == "baja"  # sólo texto impreso
    assert r.datos["nacimiento"] == "1985-05-12" and r.datos["vencimiento"] == "2031-08-20"
    assert r.datos["emision"] == "2016-08-20"
