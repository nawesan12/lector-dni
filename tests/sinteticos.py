"""DNI sintéticos para las pruebas: datos inventados, con la disposición del DNI tarjeta 2012
(frente con PDF417, dorso con MRZ) y fotos «de celular» (fondo, giro, perspectiva, desenfoque, JPEG).
Nunca se usan DNI reales en las pruebas."""

from __future__ import annotations

import io
import os
import random
from dataclasses import dataclass
from datetime import date

import cv2
import numpy as np
import zxingcpp
from PIL import Image, ImageDraw, ImageFont

from lector_dni.cuil import digito as digito_cuil
from lector_dni.mrz import digito_control

W, H = 1600, 1009

FUENTES_MONO = ["/System/Library/Fonts/Menlo.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
                "/System/Library/Fonts/Courier.ttc"]
FUENTES = ["/System/Library/Fonts/Helvetica.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
           "/System/Library/Fonts/Supplemental/Arial.ttf"]
FUENTES_NEGRITA = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/System/Library/Fonts/Helvetica.ttc"]

MESES = ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC"]
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def _fuente(lista, tam, indice=0):
    for f in lista:
        if os.path.exists(f):
            try:
                return ImageFont.truetype(f, tam, index=indice)
            except OSError:
                return ImageFont.truetype(f, tam)
    raise RuntimeError("no hay ninguna fuente para generar los DNI de prueba")


@dataclass
class Persona:
    numero: str = "30123456"
    apellido: str = "GOMEZ"
    nombres: str = "MARIA LAURA"
    sexo: str = "F"
    nacimiento: date = date(1985, 5, 12)
    emision: date = date(2016, 8, 20)
    vencimiento: date = date(2031, 8, 20)
    tramite: str = "00412345678"
    ejemplar: str = "A"


def cuil(p: Persona) -> str:
    pre = "27" if p.sexo == "F" else "20"
    d = digito_cuil(pre + p.numero.zfill(8))
    if d is None:  # en la realidad pasa a 23-…-9/4; para las pruebas alcanza con otro prefijo
        pre, d = "23", digito_cuil("23" + p.numero.zfill(8))
    return f"{pre}-{p.numero.zfill(8)}-{d}"


def juntas(frente_img: np.ndarray, dorso_img: np.ndarray) -> np.ndarray:
    """Las dos caras en una hoja (como un escaneo o una foto de las dos tarjetas juntas)."""
    h, w = frente_img.shape[:2]
    hoja = np.full((int(h * 2.6), int(w * 1.3), 3), 250, np.uint8)
    x = (hoja.shape[1] - w) // 2
    hoja[int(h * 0.2):int(h * 0.2) + h, x:x + w] = frente_img
    hoja[int(h * 1.4):int(h * 1.4) + h, x:x + w] = dorso_img
    # Un borde fino, como el de la tarjeta sobre el vidrio del escáner.
    for y0 in (int(h * 0.2), int(h * 1.4)):
        cv2.rectangle(hoja, (x - 2, y0 - 2), (x + w + 1, y0 + h + 1), (120, 120, 120), 2)
    return hoja


def pdf(img: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).save(buf, "PDF", resolution=200)
    return buf.getvalue()


def texto_pdf417(p: Persona) -> str:
    return "@".join([p.tramite, p.apellido, p.nombres, p.sexo, p.numero, p.ejemplar,
                     p.nacimiento.strftime("%d/%m/%Y"), p.emision.strftime("%d/%m/%Y"), "277"])


def renglones_mrz(p: Persona) -> list[str]:
    doc = (p.numero + "<" * 9)[:9]
    r1 = f"IDARG{doc}{digito_control(doc)}" + "<" * 15
    nac = p.nacimiento.strftime("%y%m%d")
    ven = p.vencimiento.strftime("%y%m%d")
    r2 = f"{nac}{digito_control(nac)}{p.sexo}{ven}{digito_control(ven)}ARG" + "<" * 11
    comp = r1[5:30] + r2[0:7] + r2[8:15] + r2[18:29]
    r2 += str(digito_control(comp))
    r3 = (p.apellido.replace(" ", "<") + "<<" + p.nombres.replace(" ", "<") + "<" * 30)[:30]
    return [r1, r2, r3]


def _fondo_tarjeta(semilla: int) -> Image.Image:
    rnd = np.random.default_rng(semilla)
    base = np.full((H, W, 3), (236, 232, 222), np.uint8)
    # Guilloches: ondas finas de color, como el fondo de seguridad del DNI.
    yy, xx = np.mgrid[0:H, 0:W]
    for k in range(3):
        fase = rnd.uniform(0, 6.28)
        onda = np.sin(xx / (18 + 7 * k) + np.sin(yy / (40 + 11 * k)) * 3 + fase)
        mascara = np.abs(onda) < 0.06
        base[mascara] = (base[mascara] * 0.82 + np.array((150, 175, 205)) * 0.18).astype(np.uint8)
    return Image.fromarray(base)


def frente(p: Persona, semilla: int = 1) -> np.ndarray:
    im = _fondo_tarjeta(semilla)
    d = ImageDraw.Draw(im)
    chica, media, grande = _fuente(FUENTES, 24), _fuente(FUENTES, 30), _fuente(FUENTES_NEGRITA, 40)
    d.text((60, 40), "REPUBLICA ARGENTINA - MERCOSUR", font=grande, fill=(30, 50, 90))
    d.text((60, 95), "REGISTRO NACIONAL DE LAS PERSONAS", font=media, fill=(30, 50, 90))
    d.text((60, 135), "DOCUMENTO NACIONAL DE IDENTIDAD", font=media, fill=(30, 50, 90))
    d.rectangle((60, 200, 420, 660), fill=(205, 205, 200), outline=(150, 150, 150), width=2)  # la foto
    x = 470
    filas = [
        ("Apellido / Surname", p.apellido),
        ("Nombre / Name", p.nombres),
        ("Sexo / Sex", p.sexo),
        ("Nacionalidad / Nationality", "ARGENTINA"),
        ("Fecha de nacimiento / Date of birth", _fecha_impresa(p.nacimiento)),
        ("Fecha de emision / Date of issue", _fecha_impresa(p.emision)),
        ("Fecha de vencimiento / Date of expiry", _fecha_impresa(p.vencimiento)),
    ]
    y = 200
    for etiqueta, valor in filas:
        d.text((x, y), etiqueta, font=chica, fill=(90, 90, 90))
        d.text((x, y + 28), valor, font=media, fill=(15, 15, 15))
        y += 72
    d.text((60, 690), "Documento / Document", font=chica, fill=(90, 90, 90))
    numero = f"{int(p.numero):,}".replace(",", ".")
    d.text((60, 720), numero, font=_fuente(FUENTES_NEGRITA, 56), fill=(10, 10, 10))
    d.text((60, 800), f"Tramite N° / Of. ident. {p.tramite}", font=chica, fill=(60, 60, 60))
    # PDF417 abajo a la derecha, como en el frente real.
    b = zxingcpp.create_barcode(texto_pdf417(p), zxingcpp.BarcodeFormat.PDF417)
    cod = Image.fromarray(np.asarray(zxingcpp.write_barcode_to_image(b, scale=3)))
    cod = cod.convert("RGB")
    cod.thumbnail((720, 260))
    im.paste(cod, (W - cod.width - 50, H - cod.height - 50))
    return cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR)


def dorso(p: Persona, semilla: int = 2) -> np.ndarray:
    im = _fondo_tarjeta(semilla)
    d = ImageDraw.Draw(im)
    chica = _fuente(FUENTES, 26)
    d.text((60, 50), "DOMICILIO: AV. SIEMPRE VIVA 742 - MAR DEL PLATA - BUENOS AIRES", font=chica, fill=(40, 40, 40))
    d.text((60, 90), "LUGAR DE NACIMIENTO: BUENOS AIRES", font=chica, fill=(40, 40, 40))
    d.rectangle((60, 190, 700, 520), outline=(140, 140, 140), width=2)  # huella y firma
    # El CUIL va justo arriba de la MRZ, como en el DNI real.
    d.text((60, 600), "CUIL: " + cuil(p), font=_fuente(FUENTES, 30), fill=(30, 30, 30))
    # MRZ: blanca de fondo, monoespaciada, en el 38 % de abajo.
    d.rectangle((0, 640, W, H), fill=(246, 244, 238))
    mono = _fuente(FUENTES_MONO, 70)
    for i, r in enumerate(renglones_mrz(p)):
        d.text((55, 665 + i * 105), r, font=mono, fill=(10, 10, 10))
    return cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR)


def _fondo_nuevo(semilla: int) -> Image.Image:
    """Fondo del DNI nuevo: celeste con un sol amarillo y ondas, mucho color detrás del texto."""
    rnd = np.random.default_rng(semilla)
    yy, xx = np.mgrid[0:H, 0:W]
    base = np.zeros((H, W, 3), np.float32)
    base[..., 0] = 196 + 20 * np.sin(xx / 140.0)          # R
    base[..., 1] = 226 + 12 * np.sin(yy / 90.0)           # G
    base[..., 2] = 242                                    # B
    sol = np.hypot(xx - 900, yy - 520) < 210
    base[sol] = base[sol] * 0.5 + np.array((250, 214, 140)) * 0.5
    for k in range(4):
        onda = np.abs(np.sin(xx / (30 + 9 * k) + np.cos(yy / (55 + 7 * k)) * 2 + rnd.uniform(0, 6))) < 0.05
        base[onda] = base[onda] * 0.8 + np.array((90, 170, 210)) * 0.2
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))


def _fecha_num(f: date) -> str:
    return f"{f.day:02d}.{f.month:02d}.{f.year}"


def frente_nuevo(p: Persona, semilla: int = 5) -> np.ndarray:
    """El frente del DNI nuevo: sin PDF417, fechas numéricas, campos en columnas."""
    im = _fondo_nuevo(semilla)
    d = ImageDraw.Draw(im)
    chica, media, grande = _fuente(FUENTES, 24), _fuente(FUENTES, 34), _fuente(FUENTES_NEGRITA, 44)
    azul, tinta = (30, 60, 130), (20, 20, 25)
    d.text((60, 30), "REPUBLICA ARGENTINA - MERCOSUR", font=chica, fill=tinta)
    d.text((60, 58), "REGISTRO NACIONAL DE LAS PERSONAS", font=_fuente(FUENTES, 20), fill=tinta)
    d.text((620, 40), "DOCUMENTO NACIONAL DE IDENTIDAD", font=grande, fill=azul)
    d.rectangle((60, 220, 470, 760), fill=(190, 205, 220))  # la foto
    x = 560
    d.text((x, 150), "Apellido/Surname", font=chica, fill=azul)
    d.text((x, 178), p.apellido, font=media, fill=tinta)
    d.text((x, 245), "Nombre/Name", font=chica, fill=azul)
    d.text((x, 273), p.nombres, font=media, fill=tinta)
    d.text((x, 345), "Sexo/", font=chica, fill=azul); d.text((x + 110, 345), "Nacionalidad/", font=chica, fill=azul)
    d.text((x + 520, 345), "Fecha de nacimiento/", font=chica, fill=azul)
    d.text((x, 373), "Sex", font=chica, fill=azul); d.text((x + 110, 373), "Nationality", font=chica, fill=azul)
    d.text((x + 520, 373), "Date of birth", font=chica, fill=azul)
    d.text((x, 410), p.sexo, font=media, fill=tinta); d.text((x + 110, 410), "ARGENTINA", font=media, fill=tinta)
    d.text((x + 520, 410), _fecha_num(p.nacimiento), font=media, fill=tinta)
    d.text((x, 470), "Documento/Document", font=chica, fill=azul)
    d.text((x, 498), f"{int(p.numero):,}".replace(",", "."), font=_fuente(FUENTES_NEGRITA, 54), fill=tinta)
    d.text((x + 520, 510), f"Ejemplar {p.ejemplar}", font=media, fill=tinta)
    d.text((x, 590), "Fecha de emision/", font=chica, fill=azul); d.text((x + 360, 590), "Fecha de vencimiento/", font=chica, fill=azul)
    d.text((x, 618), "Date of issue", font=chica, fill=azul); d.text((x + 360, 618), "Date of expiry", font=chica, fill=azul)
    d.text((x, 652), _fecha_num(p.emision), font=media, fill=tinta); d.text((x + 360, 652), _fecha_num(p.vencimiento), font=media, fill=tinta)
    return cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR)


def dorso_nuevo(p: Persona, semilla: int = 6) -> np.ndarray:
    """El dorso del DNI nuevo: domicilio, CUIL y trámite arriba, un QR a la derecha y la MRZ abajo."""
    im = _fondo_nuevo(semilla)
    d = ImageDraw.Draw(im)
    chica, media = _fuente(FUENTES, 24), _fuente(FUENTES, 30)
    tinta = (25, 25, 30)
    d.text((560, 40), "Domicilio", font=_fuente(FUENTES, 20), fill=tinta)
    d.text((560, 64), "AV. SIEMPRE VIVA 742", font=chica, fill=tinta)
    d.text((560, 96), "MAR DEL PLATA - BUENOS AIRES", font=chica, fill=tinta)
    d.rectangle((0, 470, 1180, 560), fill=(214, 236, 246))
    d.text((520, 480), "CUIL:", font=chica, fill=tinta)
    d.text((520, 510), cuil(p), font=media, fill=tinta)
    d.text((860, 480), "Tramite N°", font=chica, fill=tinta)
    d.text((860, 510), p.tramite, font=media, fill=tinta)
    q = zxingcpp.create_barcode("https://ejemplo.invalid/dni-de-prueba", zxingcpp.BarcodeFormat.QRCode)
    qr = Image.fromarray(np.asarray(zxingcpp.write_barcode_to_image(q, scale=8))).convert("RGB")
    qr = qr.resize((300, 300), Image.NEAREST)
    im.paste(qr, (1230, 250))
    d.rectangle((0, 640, W, H), fill=(226, 240, 250))
    mono = _fuente(FUENTES_MONO, 70)
    for i, r in enumerate(renglones_mrz(p)):
        d.text((55, 665 + i * 105), r, font=mono, fill=(10, 10, 10))
    return cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR)


def _fecha_impresa(f: date) -> str:
    return f"{f.day:02d} {MESES[f.month - 1]}/ {MONTHS[f.month - 1]} {f.year}"


def foto(tarjeta: np.ndarray, *, giro: float = 0, perspectiva: float = 0.0, desenfoque: float = 0,
         ruido: float = 0, calidad: int = 88, escala: float = 1.0, semilla: int = 0, rotar90: int = 0) -> bytes:
    """Pone la tarjeta sobre una mesa, la gira y la deforma como una foto de celular."""
    rnd = random.Random(semilla)
    h, w = tarjeta.shape[:2]
    lienzo_w, lienzo_h = int(w * 1.6), int(h * 1.8)
    mesa = np.full((lienzo_h, lienzo_w, 3), (70, 95, 120), np.uint8)
    mesa = cv2.add(mesa, np.random.default_rng(semilla).integers(0, 25, mesa.shape, dtype=np.uint8))
    ox, oy = (lienzo_w - w) / 2, (lienzo_h - h) / 2
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = src + np.float32([ox, oy])
    if perspectiva:
        dst += np.float32([[rnd.uniform(-1, 1) * perspectiva * w for _ in range(2)] for _ in range(4)])
    centro = (lienzo_w / 2, lienzo_h / 2)
    rot = cv2.getRotationMatrix2D(centro, giro, escala)
    dst = cv2.transform(dst[None], rot)[0].astype(np.float32)
    m = cv2.getPerspectiveTransform(src, dst)
    out = cv2.warpPerspective(tarjeta, m, (lienzo_w, lienzo_h), dst=mesa, borderMode=cv2.BORDER_TRANSPARENT)
    if desenfoque:
        out = cv2.GaussianBlur(out, (0, 0), desenfoque)
    if ruido:
        n = np.random.default_rng(semilla + 1).normal(0, ruido, out.shape)
        out = np.clip(out.astype(np.float32) + n, 0, 255).astype(np.uint8)
    for _ in range(rotar90 % 4):
        out = cv2.rotate(out, cv2.ROTATE_90_CLOCKWISE)
    buf = io.BytesIO()
    Image.fromarray(cv2.cvtColor(out, cv2.COLOR_BGR2RGB)).save(buf, "JPEG", quality=calidad)
    return buf.getvalue()
