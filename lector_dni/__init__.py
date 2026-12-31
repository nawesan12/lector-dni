"""Lector de DNI argentino: PDF417 + MRZ (Tesseract) + texto del frente."""

__version__ = "0.4.0"

from .lector import Lectura, leer  # noqa: E402

__all__ = ["Lectura", "leer", "__version__"]
