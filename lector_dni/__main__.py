"""Uso: python -m lector_dni frente.jpg dorso.jpg [--exhaustivo]

Imprime la lectura en JSON. Sale con 0 si la lectura es confiable (alta o media), 1 si no, 2 si hay un error."""

from __future__ import annotations

import argparse
import json
import sys

from . import lector


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="lector_dni", description="Lee los datos de un DNI argentino desde fotos.")
    p.add_argument("fotos", nargs="+", help="fotos del frente y/o el dorso, en cualquier orden")
    p.add_argument("--exhaustivo", action="store_true", help="leer también el texto del frente para cruzarlo")
    a = p.parse_args(argv)
    try:
        fotos = []
        for ruta in a.fotos:
            with open(ruta, "rb") as f:
                fotos.append(f.read())
    except OSError as e:
        print(f"no se pudo abrir {e.filename}: {e.strerror}", file=sys.stderr)
        return 2
    r = lector.leer(fotos, exhaustivo=a.exhaustivo)
    json.dump(r.a_dict(), sys.stdout, ensure_ascii=False, indent=2)
    print()
    return 0 if r.ok else 1


if __name__ == "__main__":
    sys.exit(main())
