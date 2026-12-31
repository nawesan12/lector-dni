"""Uso:

    lector-dni frente.jpg dorso.jpg [--exhaustivo]     imprime la lectura en JSON
    lector-dni servir [--puerto 8080] [--host 127.0.0.1] [--abrir]
                                                       API + mini web para probarlo en el navegador

Al leer, sale con 0 si la lectura es confiable (alta o media), 1 si no y 2 si hubo un error."""

from __future__ import annotations

import argparse
import json
import sys


def leer(argv: list[str]) -> int:
    from . import lector

    p = argparse.ArgumentParser(prog="lector-dni", description="Lee los datos de un DNI argentino desde fotos.",
                                epilog="También: «lector-dni servir [--puerto 8080] [--abrir]» levanta la API y "
                                       "una mini web para probarlo en el navegador.")
    p.add_argument("fotos", nargs="+", help="fotos del frente y/o el dorso, en cualquier orden")
    p.add_argument("--exhaustivo", action="store_true", help="leer también el texto del frente para cruzarlo")
    a = p.parse_args(argv)
    try:
        fotos = []
        for ruta in a.fotos:
            if ruta == "-":
                fotos.append(sys.stdin.buffer.read())
                continue
            with open(ruta, "rb") as f:
                fotos.append(f.read())
    except OSError as e:
        print(f"no se pudo abrir {e.filename}: {e.strerror}", file=sys.stderr)
        return 2
    r = lector.leer(fotos, exhaustivo=a.exhaustivo)
    json.dump(r.a_dict(), sys.stdout, ensure_ascii=False, indent=2)
    print()
    return 0 if r.ok else 1


def servir(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="lector-dni servir", description="API del lector y mini web de prueba.")
    p.add_argument("--host", default="127.0.0.1", help="0.0.0.0 para probarlo desde el celular en la misma red")
    p.add_argument("--puerto", type=int, default=8080)
    p.add_argument("--abrir", action="store_true", help="abrir el navegador")
    a = p.parse_args(argv)
    try:
        import uvicorn
    except ImportError:
        print("falta el servidor: pip install 'lector-dni[servidor]'", file=sys.stderr)
        return 2
    url = f"http://{'127.0.0.1' if a.host in ('0.0.0.0', '::') else a.host}:{a.puerto}/"
    print(f"Lector de DNI en {url}  (Ctrl+C para cortar)", file=sys.stderr)
    if a.abrir:
        import threading
        import webbrowser
        threading.Timer(1.2, webbrowser.open, (url,)).start()
    from .servidor import app
    uvicorn.run(app, host=a.host, port=a.puerto, log_level="warning")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "servir":
        return servir(argv[1:])
    if argv and argv[0] == "leer":
        argv = argv[1:]
    return leer(argv)


if __name__ == "__main__":
    sys.exit(main())
