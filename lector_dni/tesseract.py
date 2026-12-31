"""Tesseract por línea de comandos (sin pytesseract): la imagen entra por stdin y el texto sale por stdout."""

from __future__ import annotations

import functools
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np

from . import imagen

BINARIO = os.environ.get("LECTOR_DNI_TESSERACT", "tesseract")
ESPERA = float(os.environ.get("LECTOR_DNI_TESSERACT_ESPERA", "20"))
LETRAS_MRZ = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<"
# Modelos que vienen con el paquete (ocrb: OCR-B de la MRZ, Apache-2.0, ver tessdata/LICENSE-ocrb).
PROPIOS = Path(__file__).parent / "tessdata"


class SinTesseract(RuntimeError):
    pass


@functools.cache
def disponible() -> bool:
    return shutil.which(BINARIO) is not None


def _propio(lang: str) -> bool:
    return (PROPIOS / f"{lang}.traineddata").exists()


@functools.cache
def idiomas() -> frozenset[str]:
    if not disponible():
        return frozenset()
    r = subprocess.run([BINARIO, "--list-langs"], capture_output=True, text=True, timeout=ESPERA)
    sistema = {x.strip() for x in r.stdout.splitlines()[1:] if x.strip()}
    return frozenset(sistema | {p.stem for p in PROPIOS.glob("*.traineddata")})


def idioma(*preferidos: str) -> str:
    """El primero instalado de los preferidos (p. ej. «ocrb» para la MRZ, si alguien lo agregó)."""
    hay = idiomas()
    for p in preferidos:
        if all(x in hay for x in p.split("+")):
            return p
    return "eng"


def leer(img: np.ndarray, *, lang: str = "eng", psm: int = 6, letras: str | None = None,
         sin_diccionario: bool = False) -> str:
    if not disponible():
        raise SinTesseract(f"no se encontró «{BINARIO}»: instalá tesseract-ocr")
    args = [BINARIO, "stdin", "stdout"]
    if _propio(lang):
        args += ["--tessdata-dir", str(PROPIOS)]
    args += ["-l", lang, "--psm", str(psm), "--oem", "1",
            "-c", "preserve_interword_spaces=1"]
    if letras:
        args += ["-c", f"tessedit_char_whitelist={letras}"]
    if sin_diccionario:
        args += ["-c", "load_system_dawg=0", "-c", "load_freq_dawg=0"]
    env = {**os.environ, "OMP_THREAD_LIMIT": "1"}  # en un VPS chico, un hilo por lectura rinde más
    r = subprocess.run(args, input=imagen.png(img), capture_output=True, timeout=ESPERA, env=env)
    if r.returncode != 0:
        raise RuntimeError(f"tesseract terminó con {r.returncode}: {r.stderr.decode(errors='replace')[:200]}")
    return r.stdout.decode("utf-8", errors="replace")
