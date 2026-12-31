"""CUIL/CUIT: dígito verificador (módulo 11) y lectura del CUIL impreso en el dorso del DNI.

El CUIL es prefijo (20, 23, 24, 27…) + el número de DNI con 8 cifras + un dígito verificador. En el
dorso del DNI tarjeta va impreso arriba de la MRZ («CUIL: 20-12345678-3»). Como ya se conoce el número
(verificado por el código o la MRZ), del OCR sólo hace falta el prefijo y el dígito, y el verificador
confirma la lectura.
"""

from __future__ import annotations

import re

PREFIJOS = ("20", "23", "24", "25", "26", "27", "30", "33", "34")
_PESOS = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
_A_DIGITO = str.maketrans({"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "Z": "2", "S": "5", "B": "8", "G": "6"})


def digito(base: str) -> int | None:
    """Dígito verificador de los primeros 10 dígitos. None si da 10 (esa combinación no existe)."""
    if not re.fullmatch(r"\d{10}", base):
        raise ValueError("el CUIL sin el verificador tiene 10 dígitos")
    resto = sum(int(c) * p for c, p in zip(base, _PESOS)) % 11
    d = 11 - resto
    return 0 if d == 11 else (None if d == 10 else d)


def valido(cuil: str) -> bool:
    c = re.sub(r"\D", "", cuil)
    return len(c) == 11 and c[:2] in PREFIJOS and digito(c[:10]) == int(c[10])


def formatear(cuil: str) -> str:
    c = re.sub(r"\D", "", cuil)
    return f"{c[:2]}-{c[2:10]}-{c[10]}" if len(c) == 11 else cuil


def buscar(textos: list[str], numero: str) -> str:
    """Busca en el texto del OCR un CUIL válido que contenga el número de DNI. Devuelve los 11 dígitos
    o vacío. Tolera guiones leídos como otro carácter y letras por números."""
    if not numero or not numero.isdigit():
        return ""
    n8 = numero.zfill(8)
    for t in textos:
        plano = re.sub(r"[^0-9A-Z]", "", t.upper().translate(_A_DIGITO))
        for m in re.finditer(n8, plano):
            antes, despues = plano[max(0, m.start() - 3):m.start()], plano[m.end():m.end() + 2]
            # El prefijo son los 2 dígitos antes (o antes de un guion mal leído); el verificador, el
            # primero o el segundo después.
            for pre in {antes[-2:], antes[-3:-1]}:
                for d in despues:
                    candidato = pre + n8 + d
                    if candidato.isdigit() and valido(candidato):
                        return candidato
    return ""
