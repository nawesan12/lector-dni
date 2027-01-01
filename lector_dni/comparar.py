"""Compara lo leído del DNI con lo que declaró la persona (por ejemplo, lo que cargó en un formulario).

Por campo devuelve:

    si        dice lo mismo (sin importar mayúsculas, tildes, puntos ni el orden de los nombres)
    parcial   uno está contenido en el otro: «JUAN» declarado y «JUAN PABLO» leído, un nombre largo
              que la MRZ cortó, o una letra de diferencia en un nombre de 6 letras o más
    no        dicen otra cosa
    sin_leer  el lector no pudo leer ese campo

`coincide` es verdadero sólo si la lectura es confiable (confianza alta o media) y todos los campos
declarados dan «si». Un «parcial» lo decide quien integra: no se da por bueno solo.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date

CAMPOS = ("numero", "apellido", "nombres", "sexo", "nacimiento", "cuil")


class EsperadoInvalido(ValueError):
    pass


def _letras(s: str) -> list[str]:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z]+", " ", s).split()


def _digitos(s: str) -> str:
    return re.sub(r"\D", "", str(s))


def _fecha(s: str) -> date | None:
    s = str(s).strip()
    m = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", s)
    if m:
        a, me, d = m.groups()
    else:
        m = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", s)
        if not m:
            return None
        d, me, a = m.groups()
    try:
        return date(int(a), int(me), int(d))
    except ValueError:
        return None


def _distancia_uno(a: str, b: str) -> bool:
    """A lo sumo una letra de diferencia (cambiada, de más o de menos)."""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    corto, largo = sorted((a, b), key=len)
    return any(largo[:i] + largo[i + 1:] == corto for i in range(len(largo)))


def _nombres(declarado: str, leido: str) -> str:
    d, l = _letras(declarado), _letras(leido)
    if not l:
        return "sin_leer"
    if sorted(d) == sorted(l):
        return "si"
    # La MRZ corta los nombres largos: el último token leído puede ser el comienzo del declarado.
    resto, ultimo = list(l), l[-1]
    for t in d:
        hallado = next((x for x in resto if x == t or (len(t) >= 6 and _distancia_uno(t, x))
                        or (x == ultimo and len(x) >= 2 and t.startswith(x))), None)
        if hallado is None:
            break
        resto.remove(hallado)
    else:
        return "parcial"  # todo lo declarado está en lo leído
    if all(x in d for x in l):
        return "parcial"  # todo lo leído está en lo declarado (declaró de más)
    return "no"


def validar(esperado) -> dict[str, str]:
    """Deja sólo los campos conocidos y no vacíos, como texto. Error si no es un objeto o no trae nada."""
    if not isinstance(esperado, dict):
        raise EsperadoInvalido("«esperado» tiene que ser un objeto, por ejemplo {\"numero\": \"30123456\"}.")
    desconocidos = sorted(set(esperado) - set(CAMPOS))
    if desconocidos:
        raise EsperadoInvalido(f"«esperado» no admite {', '.join(desconocidos)}: sólo {', '.join(CAMPOS)}.")
    limpio = {k: str(v).strip() for k, v in esperado.items() if v is not None and str(v).strip()}
    if not limpio:
        raise EsperadoInvalido("«esperado» no trae ningún dato para comparar.")
    if "nacimiento" in limpio and _fecha(limpio["nacimiento"]) is None:
        raise EsperadoInvalido("«esperado.nacimiento» tiene que ser AAAA-MM-DD o DD/MM/AAAA.")
    return limpio


def comparar(datos: dict[str, str], ok: bool, esperado: dict[str, str]) -> dict:
    campos: dict[str, str] = {}
    for k, v in esperado.items():
        leido = datos.get(k, "")
        if not leido:
            campos[k] = "sin_leer"
        elif k in ("numero", "cuil"):
            a, b = _digitos(v).lstrip("0"), _digitos(leido).lstrip("0")
            campos[k] = "si" if a and a == b else "no"
        elif k == "sexo":
            campos[k] = "si" if v[:1].upper() == leido[:1].upper() else "no"
        elif k == "nacimiento":
            campos[k] = "si" if _fecha(v) == _fecha(leido) else "no"
        else:
            campos[k] = _nombres(v, leido)
    return {"coincide": bool(ok and campos and all(x == "si" for x in campos.values())), "campos": campos}
