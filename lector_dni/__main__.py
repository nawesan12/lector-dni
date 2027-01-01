"""Uso:

    lector-dni frente.jpg dorso.jpg [--exhaustivo] [--recortes CARPETA] [--esperado JSON]
                                                       imprime la lectura en JSON; con --recortes guarda
                                                       frente.jpg, dorso.jpg y cara.jpg enderezados; con
                                                       --esperado la compara con lo declarado
    lector-dni servir [--puerto 8080] [--host 127.0.0.1] [--abrir]
                                                       API + mini web para probarlo en el navegador
    lector-dni mcp                                     servidor MCP por stdio (herramienta leer_dni)

Al leer, sale con 0 si la lectura es confiable (alta o media), 1 si no y 2 si hubo un error. Con
--esperado, 0 sólo si además coincide con lo declarado."""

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
    p.add_argument("--recortes", metavar="CARPETA",
                   help="guardar ahí la tarjeta enderezada (frente.jpg, dorso.jpg) y la cara (cara.jpg)")
    p.add_argument("--esperado", metavar="JSON",
                   help='lo que declaró la persona, para compararlo: \'{"numero": "30123456", "apellido": "..."}\' '
                        '(numero, apellido, nombres, sexo, nacimiento, cuil); con --esperado, sale con 0 sólo si coincide')
    a = p.parse_args(argv)
    esperado = None
    if a.esperado is not None:
        from . import comparar
        try:
            esperado = comparar.validar(json.loads(a.esperado))
        except ValueError as e:  # JSON mal formado o EsperadoInvalido
            print(f"--esperado: {e if isinstance(e, comparar.EsperadoInvalido) else 'no es JSON válido'}", file=sys.stderr)
            return 2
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
    r = lector.leer(fotos, exhaustivo=a.exhaustivo, recortes=bool(a.recortes), esperado=esperado)
    salida = r.a_dict()
    if a.recortes:
        import base64
        from pathlib import Path

        carpeta = Path(a.recortes)
        try:
            carpeta.mkdir(parents=True, exist_ok=True)
            for nombre, url in (r.recortes or {}).items():
                ruta = carpeta / f"{nombre}.jpg"
                ruta.write_bytes(base64.b64decode(url.split(",", 1)[1]))
                salida["recortes"][nombre] = str(ruta)  # en el JSON, la ruta en vez de la imagen
        except OSError as e:
            print(f"no se pudieron guardar los recortes: {e}", file=sys.stderr)
            return 2
    json.dump(salida, sys.stdout, ensure_ascii=False, indent=2)
    print()
    if esperado is not None:
        return 0 if r.comparacion and r.comparacion["coincide"] else 1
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
    if argv and argv[0] == "mcp":
        from .mcp import servir as servir_mcp
        return servir_mcp()
    if argv and argv[0] == "leer":
        argv = argv[1:]
    return leer(argv)


if __name__ == "__main__":
    sys.exit(main())
